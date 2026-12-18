
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from quantedge.backtesting import BacktestConfig, BacktestEngine, ExitReason
from quantedge.market_data.models import MarketCandle
from quantedge.paper_trading.models import SignalDirection, TradeSignal


START = datetime(2026, 11, 20, 9, 15, tzinfo=timezone.utc)


def candle(minute, open_, high, low, close):
    return MarketCandle(
        instrument_id="NIFTY-FUT-001",
        timestamp=START + timedelta(minutes=minute),
        open=Decimal(str(open_)),
        high=Decimal(str(high)),
        low=Decimal(str(low)),
        close=Decimal(str(close)),
        volume=100,
    )


def signal(direction=SignalDirection.LONG):
    if direction == SignalDirection.LONG:
        entry, stop, target = "100", "95", "110"
    else:
        entry, stop, target = "100", "105", "90"

    return TradeSignal(
        signal_id="SIG-001",
        instrument_id="NIFTY-FUT-001",
        strategy_id="TEST-STRATEGY",
        strategy_version="1.0",
        direction=direction,
        suggested_entry=Decimal(entry),
        suggested_stop_loss=Decimal(stop),
        suggested_target=Decimal(target),
        generated_at=START,
        expires_at=START + timedelta(minutes=10),
    )


def config(**overrides):
    values = {
        "instrument_id": "NIFTY-FUT-001",
        "start_time": START,
        "end_time": START + timedelta(minutes=10),
        "initial_capital": Decimal("100000"),
        "quantity": 10,
    }
    values.update(overrides)
    return BacktestConfig(**values)


def test_long_trade_exits_at_target():
    candles = [
        candle(0, 100, 101, 99, 100),
        candle(1, 102, 111, 101, 109),
        candle(2, 109, 110, 108, 109),
    ]

    result = BacktestEngine().run(
        config(),
        candles,
        [signal()],
    )

    assert result.total_trades == 1
    assert result.trades[0].exit_reason == ExitReason.TARGET
    assert result.trades[0].entry_price == Decimal("102")
    assert result.trades[0].exit_price == Decimal("110")
    assert result.total_net_pnl == Decimal("80")


def test_stop_loss_takes_priority_when_both_levels_hit():
    candles = [
        candle(0, 100, 101, 99, 100),
        candle(1, 100, 111, 94, 100),
        candle(2, 100, 101, 99, 100),
    ]

    result = BacktestEngine().run(
        config(),
        candles,
        [signal()],
    )

    assert result.total_trades == 1
    assert result.trades[0].exit_reason == ExitReason.STOP_LOSS
    assert result.trades[0].exit_price == Decimal("95")
    assert result.total_net_pnl == Decimal("-50")


def test_trade_is_closed_at_end_of_data():
    candles = [
        candle(0, 100, 101, 99, 100),
        candle(1, 102, 104, 101, 103),
        candle(2, 105, 106, 104, 105),
    ]

    result = BacktestEngine().run(
        config(),
        candles,
        [signal()],
    )

    assert result.total_trades == 1
    assert result.trades[0].exit_reason == ExitReason.END_OF_DATA
    assert result.trades[0].exit_price == Decimal("105")


def test_brokerage_and_slippage_are_applied():
    candles = [
        candle(0, 100, 101, 99, 100),
        candle(1, 102, 104, 101, 103),
        candle(2, 105, 106, 104, 105),
    ]

    result = BacktestEngine().run(
        config(
            brokerage_per_order=Decimal("10"),
            slippage_bps=Decimal("10"),
        ),
        candles,
        [signal()],
    )

    trade = result.trades[0]

    assert trade.entry_price == Decimal("102.102")
    assert trade.exit_price == Decimal("104.895")
    assert trade.charges == Decimal("20")
    assert trade.net_pnl == (
        trade.gross_pnl - Decimal("20")
    )


def test_no_signal_returns_empty_result():
    candles = [
        candle(0, 100, 101, 99, 100),
        candle(1, 102, 104, 101, 103),
    ]

    result = BacktestEngine().run(config(), candles, [])

    assert result.total_trades == 0
    assert result.total_net_pnl == Decimal("0")
    assert result.final_capital == Decimal("100000")


def test_engine_rejects_duplicate_candle_timestamps():
    candles = [
        candle(0, 100, 101, 99, 100),
        candle(0, 100, 101, 99, 100),
    ]

    import pytest

    with pytest.raises(ValueError, match="Duplicate candle"):
        BacktestEngine().run(config(), candles, [])


def test_short_trade_exits_at_target():
    candles = [
        candle(0, 100, 101, 99, 100),
        candle(1, 99, 100, 89, 91),
        candle(2, 91, 92, 90, 91),
    ]

    result = BacktestEngine().run(
        config(),
        candles,
        [signal(SignalDirection.SHORT)],
    )

    assert result.total_trades == 1
    assert result.trades[0].direction == SignalDirection.SHORT
    assert result.trades[0].exit_reason == ExitReason.TARGET
    assert result.trades[0].exit_price == Decimal("90")
    assert result.total_net_pnl == Decimal("90")


def test_signal_cannot_enter_on_its_generation_candle():
    candles = [
        candle(0, 100, 101, 99, 100),
        candle(1, 102, 104, 101, 103),
    ]

    result = BacktestEngine().run(
        config(),
        candles,
        [signal()],
    )

    assert result.total_trades == 0


def test_result_calculates_win_rate():
    candles = [
        candle(0, 100, 101, 99, 100),
        candle(1, 102, 111, 101, 109),
        candle(2, 109, 110, 108, 109),
    ]

    result = BacktestEngine().run(
        config(),
        candles,
        [signal()],
    )

    assert result.winning_trades == 1
    assert result.losing_trades == 0
    assert result.win_rate_pct == Decimal("100")
