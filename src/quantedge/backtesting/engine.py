
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from json import dumps
from uuid import NAMESPACE_URL, uuid5

from quantedge.market_data.models import MarketCandle
from quantedge.paper_trading.models import (
    SignalDirection,
    TradeSignal,
)

from quantedge.backtesting.ledger import ExecutionLedger, SignalDisposition, SignalReason
from quantedge.backtesting.models import (
    BAR_DURATION,
    IST,
    BacktestConfig,
    BacktestResult,
    BacktestTrade,
    ExitReason,
    SignalTiming,
)


class BacktestEngine:

    def run(
        self,
        config: BacktestConfig,
        candles: list[MarketCandle],
        signals: list[TradeSignal],
        *,
        invalidations: Mapping[str, datetime] | None = None,
    ) -> BacktestResult:

        if not candles:
            raise ValueError("No candles supplied")

        if not signals:
            signals = []

        for candle in candles:
            if candle.instrument_id != config.instrument_id:
                raise ValueError("Candle instrument does not match config")

        for signal in signals:
            if signal.instrument_id != config.instrument_id:
                raise ValueError("Signal instrument does not match config")

        candles = sorted(candles, key=lambda item: item.timestamp)

        timestamps = [candle.timestamp for candle in candles]
        if len(timestamps) != len(set(timestamps)):
            raise ValueError("Duplicate candle timestamps detected")

        candles = [
            candle
            for candle in candles
            if config.start_time <= candle.timestamp <= config.end_time
        ]

        if not candles:
            raise ValueError("No candles available in requested date range")

        sessions = {
            session.start.astimezone(IST).date(): session
            for session in config.sessions or ()
        }
        # Fail the run on incomplete scheduled data. Never simulate through
        # an unobserved minute or substitute an earlier bar for square-off.
        if sessions:
            available = {bar.timestamp for bar in candles}
            for session in sessions.values():
                if session.square_off - BAR_DURATION not in available:
                    raise ValueError(f"Missing square-off candle for {session.square_off}")

                expected = session.start
                while expected < session.square_off:
                    if expected not in available:
                        raise ValueError(f"Missing session candle at {expected}")
                    expected += BAR_DURATION

        # Keep input priority for simultaneous signals in legacy runs.
        # Scheduled runs break ties by ID so input order cannot change fills.
        signals = sorted(
            signals,
            key=lambda item: (item.generated_at, item.signal_id if sessions else ""),
        )
        allow_equal = config.signal_timing == SignalTiming.AVAILABLE_AT

        signal_ids = [signal.signal_id for signal in signals]
        if len(signal_ids) != len(set(signal_ids)):
            raise ValueError("Duplicate signal IDs detected")

        ledger = ExecutionLedger(signals, config, sessions, invalidations or {})
        previous = None
        zero_volume_exposure_closes = []
        zero_volume_closes = []
        trades: list[BacktestTrade] = []

        position = None
        entries_by_date = {}

        for index, candle in enumerate(candles):

            day = candle.open_time.astimezone(IST).date()
            session = sessions.get(day)
            if sessions:
                if not session or not session.start <= candle.timestamp < session.square_off:
                    continue
                if candle.timestamp.second or candle.timestamp.microsecond:
                    raise ValueError("Expected minute-aligned candle")

            # Decide entry eligibility using only information available at open.
            blocker = None
            if (
                session and session.max_entries is not None
                and entries_by_date.get(day, 0) >= session.max_entries
            ):
                blocker = SignalReason.SESSION_LIMIT
            elif position is not None:
                blocker = SignalReason.POSITION_OPEN
            elif index == len(candles) - 1:
                blocker = SignalReason.FINAL_BAR
            elif (
                config.guard_previous_zero_volume
                and previous is not None
                and previous.close_time == candle.open_time
                and previous.open_time.astimezone(IST).date() == day
                and previous.volume == 0
            ):
                blocker = SignalReason.PREVIOUS_ZERO_VOLUME
            previous = candle
            eligible_signal = ledger.select(candle.open_time, allow_equal, blocker)

            # Post-bar diagnostic only. Never gate this open on its eventual volume.
            if candle.volume == 0:
                zero_volume_closes.append(candle.close_time)
                if position is not None:
                    zero_volume_exposure_closes.append(candle.close_time)

            # Manage an existing position first.
            if position is not None:
                exit_data = self._check_exit(position, candle, config)

                exit_time = candle.close_time if session else candle.timestamp
                if (
                    session and exit_data is None
                    and candle.close_time == session.square_off
                ):
                    exit_data = (
                        self._apply_slippage(
                            candle.close,
                            position["signal"].direction,
                            is_entry=False,
                            slippage_bps=config.slippage_bps,
                        ),
                        ExitReason.SESSION_END,
                    )

                if exit_data is not None:
                    trade = self._close_trade(
                        position=position,
                        exit_price=exit_data[0],
                        exit_time=exit_time,
                        exit_reason=exit_data[1],
                        config=config,
                    )
                    trades.append(trade)
                    position = None

                # Never re-enter on an exit candle.
                continue

            if eligible_signal is None:
                continue

            entry_price = self._apply_slippage(
                candle.open,
                eligible_signal.direction,
                is_entry=True,
                slippage_bps=config.slippage_bps,
            )

            # Reject entries where a gap makes the original
            # stop/target geometry invalid.
            lower, upper = sorted((
                eligible_signal.suggested_stop_loss, eligible_signal.suggested_target,
            ))
            if not lower < entry_price < upper:
                ledger.record(
                    eligible_signal, candle.open_time, SignalDisposition.REJECTED,
                    SignalReason.INVALID_GAP, attempted_price=entry_price,
                )
                continue

            trade_id = str(uuid5(NAMESPACE_URL, dumps([
                "quantedge.backtest", eligible_signal.instrument_id, eligible_signal.signal_id,
                candle.open_time.isoformat(),
            ])))
            ledger.record(
                eligible_signal, candle.open_time, SignalDisposition.FILLED,
                SignalReason.ENTRY_FILLED, attempted_price=entry_price, trade_id=trade_id,
            )
            if candle.volume == 0:
                zero_volume_exposure_closes.append(candle.close_time)
            entries_by_date[day] = entries_by_date.get(day, 0) + 1
            position = {
                "trade_id": trade_id,
                "signal": eligible_signal,
                "entry_time": candle.timestamp,
                "entry_price": entry_price,
            }

            # Check the entry candle too. Stop loss takes priority
            # if both stop and target are touched in the same candle.
            exit_data = self._check_exit(position, candle, config)

            if exit_data is not None:
                trades.append(
                    self._close_trade(
                        position=position,
                        exit_price=exit_data[0],
                        exit_time=candle.close_time if session else candle.timestamp,
                        exit_reason=exit_data[1],
                        config=config,
                    )
                )
                position = None

        # Close any remaining position at the final candle close.
        if position is not None:
            final_candle = candles[-1]

            exit_price = self._apply_slippage(
                final_candle.close,
                position["signal"].direction,
                is_entry=False,
                slippage_bps=config.slippage_bps,
            )

            trades.append(
                self._close_trade(
                    position=position,
                    exit_price=exit_price,
                    exit_time=final_candle.timestamp,
                    exit_reason=ExitReason.END_OF_DATA,
                    config=config,
                )
            )

        return self._build_result(
            config, trades, ledger.signals, ledger.finish(candles[-1].close_time),
            tuple(zero_volume_closes), tuple(zero_volume_exposure_closes),
        )

    @staticmethod
    def _apply_slippage(
        price: Decimal,
        direction: SignalDirection,
        is_entry: bool,
        slippage_bps: Decimal,
    ) -> Decimal:

        adjustment = slippage_bps / Decimal("10000")

        if direction == SignalDirection.LONG:
            multiplier = (
                Decimal("1") + adjustment
                if is_entry
                else Decimal("1") - adjustment
            )
        else:
            multiplier = (
                Decimal("1") - adjustment
                if is_entry
                else Decimal("1") + adjustment
            )

        return price * multiplier

    def _check_exit(self, position, candle, config):
        signal = position["signal"]
        direction = signal.direction

        if direction == SignalDirection.LONG:
            stop_hit = candle.low <= signal.suggested_stop_loss
            target_hit = candle.high >= signal.suggested_target

            if stop_hit:
                raw_price = (
                    candle.open
                    if candle.open <= signal.suggested_stop_loss
                    else signal.suggested_stop_loss
                )
                reason = ExitReason.STOP_LOSS

            elif target_hit:
                raw_price = signal.suggested_target
                reason = ExitReason.TARGET

            else:
                return None

        else:
            stop_hit = candle.high >= signal.suggested_stop_loss
            target_hit = candle.low <= signal.suggested_target

            if stop_hit:
                raw_price = (
                    candle.open
                    if candle.open >= signal.suggested_stop_loss
                    else signal.suggested_stop_loss
                )
                reason = ExitReason.STOP_LOSS

            elif target_hit:
                raw_price = signal.suggested_target
                reason = ExitReason.TARGET

            else:
                return None

        exit_price = self._apply_slippage(
            raw_price,
            direction,
            is_entry=False,
            slippage_bps=config.slippage_bps,
        )

        return exit_price, reason

    @staticmethod
    def _close_trade(
        position,
        exit_price: Decimal,
        exit_time,
        exit_reason: ExitReason,
        config: BacktestConfig,
    ) -> BacktestTrade:

        signal = position["signal"]
        entry_price = position["entry_price"]

        if signal.direction == SignalDirection.LONG:
            gross_pnl = (
                exit_price - entry_price
            ) * config.quantity
        else:
            gross_pnl = (
                entry_price - exit_price
            ) * config.quantity

        charges = config.brokerage_per_order * 2
        net_pnl = gross_pnl - charges

        return BacktestTrade(
            trade_id=position["trade_id"],
            signal_id=signal.signal_id,
            instrument_id=signal.instrument_id,
            direction=signal.direction,
            quantity=config.quantity,
            entry_price=entry_price,
            exit_price=exit_price,
            entry_time=position["entry_time"],
            exit_time=exit_time,
            gross_pnl=gross_pnl,
            charges=charges,
            net_pnl=net_pnl,
            exit_reason=exit_reason,
        )

    @staticmethod
    def _build_result(
        config, trades, signals, events, zero_volume_closes, zero_volume_exposure_closes,
    ):

        total_gross = sum(
            (trade.gross_pnl for trade in trades),
            Decimal("0"),
        )
        total_charges = sum(
            (trade.charges for trade in trades),
            Decimal("0"),
        )
        total_net = total_gross - total_charges

        equity = config.initial_capital
        peak_equity = equity
        max_drawdown = Decimal("0")

        for trade in trades:
            equity += trade.net_pnl
            peak_equity = max(peak_equity, equity)

            if peak_equity > 0:
                drawdown = (
                    (peak_equity - equity)
                    / peak_equity
                    * Decimal("100")
                )
                max_drawdown = max(max_drawdown, drawdown)

        return BacktestResult(
            instrument_id=config.instrument_id,
            initial_capital=config.initial_capital,
            final_capital=config.initial_capital + total_net,
            trades=tuple(trades),
            submitted_signals=signals,
            signal_events=events,
            signal_timing=config.signal_timing,
            zero_volume_closes=zero_volume_closes,
            zero_volume_exposure_closes=zero_volume_exposure_closes,
            missed_entry_policy=config.missed_entry_policy,
            guard_previous_zero_volume=config.guard_previous_zero_volume,
            total_gross_pnl=total_gross,
            total_charges=total_charges,
            total_net_pnl=total_net,
            max_drawdown_pct=max_drawdown,
        )
