"""Synthetic regression scenarios for causal timing and restart boundaries."""

from datetime import timedelta
from decimal import Decimal

import pytest

from test_paper_replay import fixture, proposal
from quantedge.backtesting.orb_research import replay_orb
from quantedge.market_data.live import FeedSnapshot, FeedHealth, Quote
from quantedge.paper_trading.journal import JournalConflict
from quantedge.paper_trading.lifecycle import SignalExpiredError
from quantedge.paper_trading.replay import PaperReplay


def frame(bars, at, quote=None, state=FeedHealth.FRESH, reason="OK"):
    return FeedSnapshot(bars[0].instrument_id, state, reason, quote, tuple(bars), at, at)


def test_expiry_durable_before_error(tmp_path):
    path = tmp_path / "expiry.db"
    paper, bars = proposal(path)
    with pytest.raises(SignalExpiredError):
        paper.decide("ACCEPT", paper.signal.expires_at)
    reopened = PaperReplay(path)
    assert reopened.status == "EXPIRED"
    with pytest.raises(ValueError):
        reopened.decide("ACCEPT", bars[16].open_time)


def test_repeat_across_bar_and_missed_entry(tmp_path):
    cfg, bars = fixture()
    path = tmp_path / "repeat.db"
    run = PaperReplay.create(path, cfg)
    close = bars[16].open_time
    instant = close - timedelta(seconds=1)
    quote = Quote(bars[15].close, instant, instant, instant)
    run.observe(frame(bars[:15], instant, quote), instant)
    run.observe(frame(bars[:16], close, quote), close)
    assert run.status == "PENDING"
    late = close + timedelta(seconds=1)
    run.observe(frame(bars[:16], late, quote), late)
    assert PaperReplay(path).reason == "MISSED_OPEN"
    with pytest.raises(ValueError):
        run.decide("ACCEPT", close)


@pytest.mark.parametrize("case", ["revision", "fill", "halt"])
def test_quarantine_persists(tmp_path, case):
    path = tmp_path / "halt.db"
    run, bars = proposal(path)
    at = bars[16].open_time
    if case == "revision":
        with pytest.raises(JournalConflict):
            run.completed(bars[15].model_copy(update={"volume": 0}), at)
    elif case == "fill":
        run.decide("ACCEPT", at)
        run.simulated_open(bars[16].close, at)
        with pytest.raises(JournalConflict):
            run.completed(bars[16], bars[16].close_time)
    else:
        run.observe(frame(bars[:16], at, state=FeedHealth.HALTED, reason="REVISED_BAR"), at)
    with pytest.raises(JournalConflict):
        PaperReplay(path).completed(bars[16], bars[16].close_time)


def test_same_clock_outages(tmp_path):
    run, bars = proposal(tmp_path / "outage.db")
    at = bars[16].open_time
    for state in [FeedHealth.STALE, FeedHealth.DISCONNECTED]:
        run.observe(frame(bars[:16], at, state=state), at)
    assert run.status == "CANCELLED"
    assert run.health == "DISCONNECTED"


@pytest.mark.parametrize("short", [True, False])
@pytest.mark.parametrize("ticks", [0, 1])
def test_slippage_cannot_repair_invalid_opening(tmp_path, short, ticks):
    cfg, bars = fixture(short)
    cfg = cfg.model_copy(update={"slippage_bps": Decimal("1")})
    run = PaperReplay.create(tmp_path / "gap.db", cfg)
    for bar in bars[:16]:
        run.completed(bar, bar.close_time)
    stop = run.signal.suggested_stop_loss
    raw = stop + (1 if short else -1) * ticks * Decimal("0.25")
    at = bars[16].open_time
    run.decide("ACCEPT", at)
    run.simulated_open(raw, at)
    assert run.reason == "INVALID_GAP" and run.position is None
    bar = bars[16]
    bars[16] = type(bar).model_validate(dict(bar.model_dump(), open=raw,
                                            high=max(raw,bar.high), low=min(raw,bar.low)))
    result = replay_orb(cfg, bars)
    assert not result.trades and result.terminal_events[0].reason.value == "INVALID_GAP"



def test_invalidation_and_private_decision_codes(tmp_path):
    path = tmp_path / "cancel.db"
    run, bars = proposal(path)
    at = run.signal.generated_at
    with pytest.raises(ValueError):
        run.decide("REJECT", at, reason="Bearer synthetic-sensitive-input")
    assert b"synthetic-sensitive-input" not in path.read_bytes()
    run.decide("ACCEPT", at)
    run.invalidate(at)
    recovered = PaperReplay(path)
    assert recovered.status == "INVALIDATED"
    with pytest.raises(ValueError):
        recovered.simulated_open(bars[16].open, at)
    historical = replay_orb(run.config, bars, invalidations={run.signal.signal_id: at})
    assert historical.terminal_events[0].disposition.value == "INVALIDATED"


@pytest.mark.parametrize("field", [5, 6])
@pytest.mark.parametrize("bad", [True, "1.1", "-1", "Infinity"])
def test_counts_never_truncate(field, bad):
    from quantedge.market_data.providers.upstox import UpstoxResponseError, map_upstox_candles

    cfg, bars = fixture()
    bar = bars[0]
    row = [bar.timestamp.isoformat(), bar.open, bar.high, bar.low, bar.close, 1, 2]
    row[field] = bad
    with pytest.raises(UpstoxResponseError):
        map_upstox_candles({"status": "success", "data": {"candles": [row]}}, cfg.instrument_id)


@pytest.mark.parametrize("action", ["open", "reject", "second", "bad_quote"])
def test_failed_input_still_consumes_time(tmp_path, action):
    path = tmp_path / "clock.db"
    run, bars = proposal(path)
    at = run.signal.generated_at
    later = run.signal.expires_at
    if action == "second":
        run.decide("ACCEPT", at)
    with pytest.raises((ValueError, JournalConflict)):
        if action == "open":
            run.simulated_open(bars[16].open, later)
        elif action == "bad_quote":
            later = at + timedelta(seconds=1)
            run.observe(frame(bars[:16], later, Quote(Decimal(-1), at, at, at)), later)
        elif action == "reject":
            later = at + timedelta(seconds=1)
            run.decide("REJECT", later)
        else:
            run.decide("ACCEPT", later)
    reopened = PaperReplay(path)
    assert reopened.at == later
    assert reopened.status in ("EXPIRED", "CANCELLED")
    with pytest.raises(ValueError):
        reopened.simulated_open(bars[16].open, at)


def test_duplicate_before_signal_advances_clock(tmp_path):
    cfg, bars = fixture()
    path = tmp_path / "before.db"
    run = PaperReplay.create(path, cfg)
    for bar in bars[:15]:
        run.completed(bar, bar.close_time)
    run.completed(bars[14], bars[16].close_time)
    with pytest.raises(ValueError, match="reversal"):
        PaperReplay(path).completed(bars[15], bars[15].close_time)
