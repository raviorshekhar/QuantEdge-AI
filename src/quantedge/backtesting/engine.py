
from decimal import Decimal
from uuid import uuid4

from quantedge.market_data.models import MarketCandle
from quantedge.paper_trading.models import (
    SignalDirection,
    TradeSignal,
)

from quantedge.backtesting.models import (
    BacktestConfig,
    BacktestResult,
    BacktestTrade,
    ExitReason,
)


class BacktestEngine:

    def run(
        self,
        config: BacktestConfig,
        candles: list[MarketCandle],
        signals: list[TradeSignal],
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

        signals = sorted(signals, key=lambda item: item.generated_at)

        signal_ids = [signal.signal_id for signal in signals]
        if len(signal_ids) != len(set(signal_ids)):
            raise ValueError("Duplicate signal IDs detected")

        signals = [
            signal
            for signal in signals
            if config.start_time <= signal.generated_at <= config.end_time
        ]

        used_signals: set[str] = set()
        trades: list[BacktestTrade] = []

        position = None

        for index, candle in enumerate(candles):

            # Manage an existing position first.
            if position is not None:
                exit_data = self._check_exit(position, candle, config)

                if exit_data is not None:
                    trade = self._close_trade(
                        position=position,
                        exit_price=exit_data[0],
                        exit_time=candle.timestamp,
                        exit_reason=exit_data[1],
                        config=config,
                    )
                    trades.append(trade)
                    position = None

                if position is not None:
                    continue

                # Do not re-enter on the same candle as an exit.
                if trades and trades[-1].exit_time == candle.timestamp:
                    continue

            # Never enter on the final candle: no future bar exists
            # to simulate the trade lifecycle.
            if index == len(candles) - 1:
                continue

            eligible_signal = next(
                (
                    signal
                    for signal in signals
                    if signal.signal_id not in used_signals
                    and signal.generated_at < candle.timestamp
                    and candle.timestamp <= signal.expires_at
                ),
                None,
            )

            if eligible_signal is None:
                continue

            used_signals.add(eligible_signal.signal_id)

            entry_price = self._apply_slippage(
                candle.open,
                eligible_signal.direction,
                is_entry=True,
                slippage_bps=config.slippage_bps,
            )

            # Reject entries where a gap makes the original
            # stop/target geometry invalid.
            if eligible_signal.direction == SignalDirection.LONG:
                if not (
                    eligible_signal.suggested_stop_loss
                    < entry_price
                    < eligible_signal.suggested_target
                ):
                    continue
            else:
                if not (
                    eligible_signal.suggested_target
                    < entry_price
                    < eligible_signal.suggested_stop_loss
                ):
                    continue

            position = {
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
                        exit_time=candle.timestamp,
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

        return self._build_result(config, trades)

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
            trade_id=str(uuid4()),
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
    def _build_result(config, trades):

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
            total_gross_pnl=total_gross,
            total_charges=total_charges,
            total_net_pnl=total_net,
            max_drawdown_pct=max_drawdown,
        )
