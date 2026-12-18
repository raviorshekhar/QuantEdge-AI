
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from quantedge.backtesting import (
    BacktestConfig,
    BacktestEngine,
    BacktestSession,
    ExitReason,
    MissedEntryPolicy,
    SignalTiming,
)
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


def session(start=START, **overrides):
    return BacktestSession(**{
        "start": start,
        "entry_cutoff": start + timedelta(minutes=2),
        "square_off": start + timedelta(minutes=3),
        **overrides,
    })


def session_bars():
    return [
        candle(0, 100, 101, 99, 100),
        candle(1, 102, 104, 101, 103),
        candle(2, 105, 106, 104, 105),
    ]


def timed_signal(at, name="SIG-001", **overrides):
    return TradeSignal(**{
        **signal().model_dump(),
        "signal_id": name,
        "generated_at": at,
        "expires_at": at + timedelta(minutes=10),
        **overrides,
    })


@pytest.mark.parametrize("direction", list(SignalDirection))
def test_scheduled_close_uses_final_bar_close_and_costs(direction):
    bars = session_bars()
    bars[-1] = bars[1].model_copy(update={"timestamp": bars[-1].timestamp})
    cfg = config(sessions=[session()], slippage_bps=10, brokerage_per_order=10)
    trade, = BacktestEngine().run(cfg, bars, [signal(direction)]).trades
    assert trade.exit_time == bars[-1].close_time
    assert trade.exit_reason == ExitReason.SESSION_END
    assert trade.exit_price == Decimal("103") * (
        Decimal("0.999") if direction == SignalDirection.LONG else Decimal("1.001")
    )
    assert trade.charges == Decimal("20")


def test_confirmation_at_close_can_only_fill_at_next_open():
    bars = session_bars()
    confirmed = timed_signal(bars[0].close_time)
    cfg = config(sessions=[session()], signal_timing=SignalTiming.AVAILABLE_AT)
    trade, = BacktestEngine().run(cfg, bars, [confirmed]).trades
    assert trade.entry_time == bars[1].open_time
    assert trade.entry_price == bars[1].open


@pytest.mark.parametrize("offset", [-1, 2, 3])
def test_no_pre_session_or_late_signal(offset):
    cfg = config(start_time=START - timedelta(minutes=1), sessions=[session()])
    candidate = timed_signal(START + timedelta(minutes=offset))
    assert not BacktestEngine().run(cfg, session_bars(), [candidate]).trades


@pytest.mark.parametrize("scheduled", [False, True])
def test_expiry_at_entry_is_exclusive(scheduled):
    bars = session_bars()
    candidate = timed_signal(START + timedelta(seconds=1), expires_at=bars[1].open_time)
    cfg = config(sessions=[session()] if scheduled else None)
    assert not BacktestEngine().run(cfg, bars, [candidate]).trades


def test_missing_square_off_is_not_end_of_data():
    with pytest.raises(ValueError, match="Missing square-off"):
        BacktestEngine().run(config(sessions=[session()]), session_bars()[:-1], [signal()])


def test_stop_precedes_target_and_square_off():
    bars = session_bars()
    bars[-1] = candle(2, 102, 111, 94, 100)
    trade, = BacktestEngine().run(config(sessions=[session()]), bars, [signal()]).trades
    assert trade.exit_reason == ExitReason.STOP_LOSS
    assert trade.exit_price == Decimal("95")


@pytest.mark.parametrize("limit,count", [(0, 0), (1, 1), (2, 2), (None, 2)])
def test_daily_limit_counts_fills_and_resets(limit, count):
    tomorrow = START + timedelta(days=1)
    bars = [candle(i, 102, 111, 101, 109) for i in range(3)]
    bars += [bar.model_copy(update={"timestamp": bar.timestamp + timedelta(days=1)})
             for bar in bars]
    cfg = config(
        signal_timing=SignalTiming.AVAILABLE_AT,
        end_time=tomorrow + timedelta(minutes=3),
        sessions=[session(t, max_entries=limit) for t in (START, tomorrow)],
    )
    signals = [timed_signal(bar.open_time, str(i)) for i, bar in enumerate(bars)]
    result = BacktestEngine().run(cfg, bars, signals)
    assert result.total_trades == 2 * count
    assert [t.entry_time for t in result.trades] == [
        bar.timestamp for bar in bars[:count] + bars[3:3 + count]
    ]


def test_overnight_position_and_pending_signal_cannot_carry():
    tomorrow = START + timedelta(days=1)
    bars = session_bars()
    bars += [bar.model_copy(update={"timestamp": bar.timestamp + timedelta(days=1)})
             for bar in bars]
    cfg = config(end_time=bars[-1].close_time, sessions=[session(), session(tomorrow)])
    pending = timed_signal(bars[1].timestamp, "pending", expires_at=bars[-1].close_time)
    trade, = BacktestEngine().run(cfg, bars, [signal(), pending]).trades
    assert trade.exit_time == bars[2].close_time


def test_repeat_and_permutation_preserve_trade_identity():
    cfg = config(sessions=[session()])
    bars = session_bars()
    candidates = [timed_signal(START, name) for name in ("B", "A")]
    first = BacktestEngine().run(cfg, bars, candidates)
    second = BacktestEngine().run(cfg, bars[::-1], candidates[::-1])
    assert first.trades[0].signal_id == "A"
    assert first.model_dump_json() == second.model_dump_json()


@pytest.mark.parametrize("changes", [
    {"start": START.replace(tzinfo=None)},
    {"entry_cutoff": START},
    {"entry_cutoff": START + timedelta(minutes=3)},
    {"square_off": START + timedelta(days=1)},
    {"square_off": START + timedelta(minutes=3, seconds=1)},
    {"max_entries": -1},
    {"max_entries": True},
])
def test_invalid_session(changes):
    with pytest.raises(ValueError):
        session(**changes)


@pytest.mark.parametrize("sessions", [[], [session(), session()], [session(START - timedelta(minutes=1))]])
def test_invalid_schedule(sessions):
    with pytest.raises(ValueError):
        config(sessions=sessions)


def test_missing_minute_cannot_hide_intrabar_exit():
    bars = session_bars()
    with pytest.raises(ValueError, match="Missing session candle"):
        BacktestEngine().run(config(sessions=[session()]), [bars[0], bars[-1]], [signal()])


def test_gap_rejected_before_counting_daily_fill():
    bars = session_bars()
    bars[0] = candle(0, 109, 110, 108, 109)
    cfg = config(
        signal_timing=SignalTiming.AVAILABLE_AT,
        sessions=[session(max_entries=1)],
        slippage_bps=100,
    )
    candidate = timed_signal(bars[1].open_time, "second")
    trade, = BacktestEngine().run(cfg, bars, [signal(), candidate]).trades
    assert trade.signal_id == candidate.signal_id


@pytest.mark.parametrize("scheduled", [False, True])
def test_session_schedule_alone_never_enables_same_bar_entry(scheduled):
    bars = session_bars()
    cfg = config(sessions=[session()] if scheduled else None)
    trade, = BacktestEngine().run(cfg, bars, [signal()]).trades
    assert trade.entry_time == bars[1].open_time
    assert trade.entry_price == bars[1].open


@pytest.mark.parametrize("scheduled", [False, True])
def test_signal_available_just_after_open_misses_that_fill(scheduled):
    bars = session_bars()
    candidate = timed_signal(bars[0].close_time + timedelta(microseconds=1))
    cfg = config(
        sessions=[session()] if scheduled else None,
        signal_timing=SignalTiming.AVAILABLE_AT,
    )
    assert not BacktestEngine().run(cfg, bars, [candidate]).trades


def test_legacy_ties_preserve_supplied_priority_and_repeatable_identity():
    signals = [timed_signal(START, name) for name in ("B", "A")]
    first = BacktestEngine().run(config(), session_bars(), signals)
    again = BacktestEngine().run(config(), session_bars(), signals)
    assert first.trades[0].signal_id == "B"
    assert first == again


def test_ist_midnight_prevents_execution_even_on_same_utc_date():
    from zoneinfo import ZoneInfo

    midnight = START.astimezone(ZoneInfo("Asia/Kolkata")).replace(hour=0, minute=0)
    before = midnight - timedelta(minutes=1)
    bars = [
        bar.model_copy(update={"timestamp": midnight.astimezone(timezone.utc) + timedelta(minutes=i)})
        for i, bar in enumerate(session_bars())
    ]
    candidate = timed_signal(before)
    assert candidate.generated_at.date() == bars[0].timestamp.date()
    cfg = config(start_time=before, end_time=bars[-1].close_time)
    assert not BacktestEngine().run(cfg, bars, [candidate]).trades


def test_ist_session_boundaries_match_equivalent_utc_schedule():
    from zoneinfo import ZoneInfo

    local = session(START.astimezone(ZoneInfo("Asia/Kolkata")))
    assert local == session()
    cfg = config(sessions=[local])
    trade, = BacktestEngine().run(cfg, session_bars(), [signal()]).trades
    assert trade.exit_time == local.square_off


def test_cutoff_excludes_pending_signal_before_final_bar():
    cfg = config(sessions=[session(entry_cutoff=START + timedelta(minutes=1))])
    assert not BacktestEngine().run(cfg, session_bars(), [signal()]).trades


def test_unknown_signal_timing_rejected():
    with pytest.raises(ValueError, match="signal_timing"):
        config(signal_timing="unknown")


def test_ledger_expiry_between_opens_and_at_equality():
    bars = session_bars()
    deadlines = [START + timedelta(seconds=30), bars[1].open_time]
    signals = [timed_signal(START, str(i), expires_at=t) for i, t in enumerate(deadlines)]
    result = BacktestEngine().run(config(), bars, signals)
    assert not result.trades
    assert [e.at for e in result.terminal_events] == deadlines
    assert all(e.disposition == "EXPIRED" for e in result.terminal_events)


def test_ledger_keeps_all_filtered_inputs():
    bars = session_bars()
    cfg = config(start_time=START - timedelta(minutes=1), sessions=[session()])
    signals = [
        timed_signal(START - timedelta(minutes=2), "window"),
        timed_signal(START - timedelta(minutes=1), "early"),
        timed_signal(START, "fill"),
        timed_signal(bars[2].open_time, "cutoff"),
        timed_signal(bars[2].close_time, "late"),
    ]
    result = BacktestEngine().run(cfg, bars, signals)
    assert {e.signal_id: e.reason for e in result.terminal_events} == {
        "window": "OUTSIDE_WINDOW", "early": "OUTSIDE_SESSION",
        "fill": "ENTRY_FILLED", "cutoff": "ENTRY_CUTOFF", "late": "OUTSIDE_SESSION",
    }
    assert len(result.terminal_events) == len(signals)


def test_conflict_blocked_then_retried_after_same_bar_exit():
    bars = session_bars()
    bars[0] = candle(0, 102, 111, 101, 109)
    cfg = config(
        missed_entry_policy=MissedEntryPolicy.RETRY,
        signal_timing=SignalTiming.AVAILABLE_AT,
        sessions=[session()],
    )
    signals = [timed_signal(START, key) for key in ("B", "A")]
    result = BacktestEngine().run(cfg, bars, signals)
    assert [(e.reason, e.at) for e in result.signal_events if e.signal_id == "B"] == [
        ("RECEIVED", START), ("CONFLICT", START), ("ENTRY_FILLED", bars[1].open_time),
    ]
    assert [e.trade_id for e in result.terminal_events] == [t.trade_id for t in result.trades]
    assert result.model_dump_json() == BacktestEngine().run(
        cfg, bars[::-1], signals[::-1],
    ).model_dump_json()


def test_blocked_signal_does_not_enter_on_exit_bar():
    bars = session_bars() + [candle(3, 105, 106, 104, 105)]
    bars[1] = candle(1, 102, 111, 101, 109)
    cfg = config(missed_entry_policy=MissedEntryPolicy.RETRY, signal_timing=SignalTiming.AVAILABLE_AT)
    result = BacktestEngine().run(cfg, bars, [signal(), timed_signal(bars[1].open_time, "B")])
    events = [e for e in result.signal_events if e.signal_id == "B"]
    assert events[1].reason == "POSITION_OPEN"
    assert not events[1].terminal
    assert events[2].at == bars[2].open_time
    assert events[2].disposition == "FILLED"


@pytest.mark.parametrize("direction", list(SignalDirection))
def test_gap_rejection_is_terminal_even_if_price_recovers(direction):
    bars = session_bars()
    bars[0] = candle(0, 109, 110, 108, 109)
    cfg = config(signal_timing=SignalTiming.AVAILABLE_AT, slippage_bps=100)
    result = BacktestEngine().run(cfg, bars, [signal(direction)])
    event, = result.terminal_events
    assert event.disposition == "REJECTED"
    assert event.reason == "INVALID_GAP"
    assert event.attempted_price == Decimal("109") * (
        Decimal("1.01") if direction == SignalDirection.LONG else Decimal("0.99")
    )
    assert event.trade_id is None and not result.trades


def test_ledger_reports_session_limit_and_truncation():
    cfg = config(sessions=[session(max_entries=0)])
    limited = BacktestEngine().run(cfg, session_bars(), [signal()])
    assert limited.terminal_events[0].reason == "SESSION_LIMIT"
    truncated = BacktestEngine().run(config(), session_bars()[:2], [signal()])
    assert truncated.signal_events[-2].reason == "FINAL_BAR"
    assert truncated.terminal_events[0].disposition == "UNRESOLVED"


def test_current_bar_volume_is_only_known_at_close():
    bars = session_bars()
    original = BacktestEngine().run(config(), bars, [signal()])
    bars[1] = bars[1].model_copy(update={"volume": 0})
    flagged = BacktestEngine().run(config(), bars, [signal()])
    assert flagged.zero_volume_exposure_closes == (bars[1].close_time,)
    assert flagged.trades == original.trades
    assert flagged.signal_events == original.signal_events
    assert flagged.zero_volume_closes == (bars[1].close_time,)
    bars[1] = bars[1].model_copy(update={"volume": None})
    assert not BacktestEngine().run(config(), bars, [signal()]).zero_volume_closes


def test_ledger_reconciles_after_serialization_and_rejects_tampering():
    result = BacktestEngine().run(config(), session_bars(), [signal()])
    assert type(result).model_validate_json(result.model_dump_json()) == result
    for changes in (
        {"trades": ()},
        {"trades": result.trades * 2},
        {"signal_events": result.signal_events[:-1]},
        {"signal_events": (*result.signal_events, result.terminal_events[0])},
        {"submitted_signals": ()},
    ):
        with pytest.raises(ValueError):
            type(result).model_validate({**result.model_dump(), **changes})


def test_gap_rejection_does_not_promote_conflict_at_same_open():
    bars = session_bars()
    bars[0] = candle(0, 109, 110, 108, 109)
    cfg = config(
        missed_entry_policy=MissedEntryPolicy.RETRY,
        signal_timing=SignalTiming.AVAILABLE_AT,
        slippage_bps=100,
    )
    result = BacktestEngine().run(cfg, bars, [signal(), timed_signal(START, "B")])
    rejected, filled = result.terminal_events
    assert rejected.reason == "INVALID_GAP"
    assert filled.signal_id == "B"
    assert filled.at == bars[1].open_time
    assert [e.reason for e in result.signal_events if not e.terminal and e.signal_id == "B"] == [
        "RECEIVED", "CONFLICT",
    ]


def test_ledger_does_not_expire_pending_signal_using_unobserved_future():
    bars = session_bars()
    future = timed_signal(bars[-1].close_time + timedelta(minutes=1))
    result = BacktestEngine().run(config(), bars, [future])
    event, = result.terminal_events
    assert event.at == future.generated_at
    assert event.disposition == "UNRESOLVED"
    assert not result.trades


def test_legacy_result_without_ledger_remains_readable():
    result = BacktestEngine().run(config(), session_bars(), [signal()])
    old = result.model_dump(exclude={
        "submitted_signals", "signal_events", "signal_timing", "zero_volume_closes",
        "zero_volume_exposure_closes", "missed_entry_policy", "guard_previous_zero_volume",
    })
    restored = type(result).model_validate(old)
    assert restored.submitted_signals is None
    assert restored.trades == result.trades


def test_expiry_wins_reporting_tie_at_cutoff():
    bars = session_bars()
    candidate = timed_signal(bars[1].open_time, expires_at=bars[2].open_time)
    result = BacktestEngine().run(config(sessions=[session()]), bars, [candidate])
    event, = result.terminal_events
    assert event.reason == "EXPIRED"
    assert event.at == session().entry_cutoff


@pytest.mark.parametrize("simultaneous", [True, False])
def test_first_blocked_open_cancels_by_default(simultaneous):
    bars = session_bars() + [candle(3, 105, 106, 104, 105)]
    bars[1] = candle(1, 102, 111, 101, 109)
    second = timed_signal(START if simultaneous else bars[1].open_time, "B")
    cfg = config(signal_timing=SignalTiming.AVAILABLE_AT)
    result = BacktestEngine().run(cfg, bars, [signal(), second])
    assert result.missed_entry_policy == MissedEntryPolicy.CANCEL
    assert result.total_trades == 1
    event, = [e for e in result.terminal_events if e.signal_id == "B"]
    assert event.disposition == "IGNORED"
    assert event.reason == ("CONFLICT" if simultaneous else "POSITION_OPEN")
    assert event.at == second.generated_at


@pytest.mark.parametrize("policy", list(MissedEntryPolicy))
def test_prior_zero_guard_respects_missed_entry_policy(policy):
    bars = session_bars() + [candle(3, 105, 106, 104, 105)]
    bars[0] = bars[0].model_copy(update={"volume": 0})
    cfg = config(guard_previous_zero_volume=True, missed_entry_policy=policy)
    result = BacktestEngine().run(cfg, bars, [signal()])
    assert result.signal_events[1].reason == "PREVIOUS_ZERO_VOLUME"
    assert result.zero_volume_exposure_closes == ()
    if policy == MissedEntryPolicy.RETRY:
        assert result.trades[0].entry_time == bars[2].open_time
    else:
        assert not result.trades
        assert result.terminal_events[0].disposition == "IGNORED"


def test_volume_guard_does_not_use_current_or_stale_bar():
    bars = session_bars() + [candle(3, 105, 106, 104, 105)]
    bars[0] = bars[0].model_copy(update={"volume": 0})
    bars[2] = bars[2].model_copy(update={"volume": 0})
    bars[3] = bars[3].model_copy(update={"volume": 0})
    cfg = config(guard_previous_zero_volume=True)
    result = BacktestEngine().run(cfg, [bars[0], *bars[2:]], [signal()])
    assert result.trades[0].entry_time == bars[2].open_time
    assert result.zero_volume_exposure_closes == (bars[2].close_time, bars[3].close_time)


@pytest.mark.parametrize("seconds", [0, 30, 60, 61])
def test_invalidation_is_effective_at_equality_and_never_retroactive(seconds):
    candidate = signal()
    when = START + timedelta(seconds=seconds)
    result = BacktestEngine().run(
        config(), session_bars(), [candidate], invalidations={candidate.signal_id: when},
    )
    event, = result.terminal_events
    if seconds <= 60:
        assert event.disposition == "INVALIDATED"
        assert event.at == when
        assert not result.trades
    else:
        assert event.disposition == "FILLED"


@pytest.mark.parametrize("key,when", [
    ("unknown", START),
    ("SIG-001", START.replace(tzinfo=None)),
    ("SIG-001", START - timedelta(seconds=1)),
])
def test_invalid_invalidation_rejected(key, when):
    with pytest.raises(ValueError, match="[Ii]nvalidation"):
        BacktestEngine().run(config(), session_bars(), [signal()], invalidations={key: when})


def test_blocked_signal_invalidated_before_retry():
    bars = session_bars()
    bars[0] = candle(0, 102, 111, 101, 109)
    cfg = config(missed_entry_policy="RETRY", signal_timing="AVAILABLE_AT")
    result = BacktestEngine().run(
        cfg, bars, [signal(), timed_signal(START, "B")],
        invalidations={"B": START + timedelta(seconds=30)},
    )
    assert [e.disposition for e in result.signal_events if e.signal_id == "B"] == [
        "SUBMITTED", "BLOCKED", "INVALIDATED",
    ]
    assert result.total_trades == 1
