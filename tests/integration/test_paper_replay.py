"""Synthetic sessions assembled from the existing CSV accounting fixtures."""

from datetime import timedelta
from decimal import Decimal

import pytest

from test_backtest_economics import BARS, START, config, economics
from quantedge.backtesting import BacktestSession
from quantedge.backtesting.orb_research import replay_orb
from quantedge.market_data.live import FeedHealth, FeedSnapshot, Quote
from quantedge.paper_trading.journal import Journal, JournalConflict
from quantedge.paper_trading.replay import PaperReplay
from quantedge.risk.models import RiskGeometry


def fixture(short=False, **sizing):
    indices = ([9] * 15 + [3, 0, 1, 1]) if short else ([0] * 15 + [2, 1, 2, 3])
    bars = [BARS[n].model_copy(update={"timestamp": START + timedelta(minutes=i)})
            for i, n in enumerate(indices)]
    session = BacktestSession(start=START, entry_cutoff=bars[-1].open_time,
                              square_off=bars[-1].close_time, max_entries=1)
    terms = economics(geometry=RiskGeometry(
        stop_basis="PLANNED_PRICE", target_basis="FILLED_R", reward_multiple=Decimal(2),
        target_rounding="UP" if short else "DOWN",
    ), **sizing)
    margin = terms.sizing.margins[0].model_copy(update={"valid_until": session.square_off})
    policy = terms.sizing.model_copy(update={"margins": (margin,)})
    return config(terms.model_copy(update={"sizing": policy}), sessions=[session],
                  end_time=session.square_off), bars


def proposal(path, **kwargs):
    settings, bars = fixture(**kwargs)
    run = PaperReplay.create(path, settings)
    for bar in bars[:16]:
        run.completed(bar, bar.close_time)
    assert run.status == "PENDING"
    return run, bars


@pytest.mark.parametrize("short", [False, True])
def test_restart_reconciles_open_position_and_exact_close(tmp_path, short):
    path = tmp_path / "paper.db"
    run, bars = proposal(path, short=short)
    at = bars[16].open_time
    run.decide("ACCEPT", at)
    run.simulated_open(bars[16].open, at)
    run = PaperReplay(path)
    run.simulated_open(bars[16].open, at)
    assert run.position["risk"].effective_reward_multiple == 2
    for bar in bars[16:]:
        run.completed(bar, bar.close_time)
        run.completed(bar, bar.close_time)
    recovered = PaperReplay(path)
    assert recovered.position is None
    expected, = replay_orb(run.config, bars).trades
    assert recovered.trade == expected.model_copy(update={"trade_id": run.trade.trade_id})
    events = [e["type"] for b in Journal(path).read() for e in b.events]
    assert events.count("ENTRY_FILL") == events.count("EXIT_FILL") == 1


def test_manual_gate_stale_writer_and_gap(tmp_path):
    path = tmp_path / "paper.db"
    run, bars = proposal(path)
    at = bars[16].open_time
    stale = PaperReplay(path)
    with pytest.raises(ValueError):
        run.simulated_open(bars[16].open, at)
    run.decide("ACCEPT", at)
    with pytest.raises(JournalConflict):
        stale.decide("REJECT", at, reason="test")
    run.simulated_open(run.signal.suggested_stop_loss, at)
    assert run.reason == "INVALID_GAP"
    with pytest.raises(JournalConflict):
        run.simulated_open(bars[16].open, at)
    assert PaperReplay(path).position is None


@pytest.mark.parametrize("delay", [0, 1, 60])
def test_no_backdating(tmp_path, delay):
    run, bars = proposal(tmp_path / "paper.db")
    at = bars[16].open_time
    if delay == 0:
        run.decide("REJECT", at, reason="manual")
        assert run.status == "REJECTED"
    elif delay == 1:
        run.decide("ACCEPT", at + timedelta(seconds=1))
        assert run.reason == "MISSED_OPEN"
    else:
        run.completed(bars[16], bars[16].close_time)
        assert run.status == "EXPIRED"
    assert not run.position


def test_margin_rejection_and_wrong_open(tmp_path):
    run, bars = proposal(tmp_path / "paper.db", margin="9000")
    at = bars[16].open_time
    run.decide("ACCEPT", at)
    run.simulated_open(bars[16].open, at)
    assert run.reason == "INSUFFICIENT_MARGIN"
    run, bars = proposal(tmp_path / "conflict.db")
    run.decide("ACCEPT", at)
    run.simulated_open(bars[16].close, at)
    with pytest.raises(JournalConflict):
        run.completed(bars[16], bars[16].close_time)
    assert len(run.bars) == 16


def test_feed_reconnect_and_revision(tmp_path):
    settings, bars = fixture()
    path = tmp_path / "paper.db"
    run = PaperReplay.create(path, settings)
    at = bars[16].open_time
    quote = Quote(bars[16].open, at, at, at)
    fresh = FeedSnapshot(settings.instrument_id, FeedHealth.FRESH, "OK", quote,
                         tuple(bars[:16]), at, at)
    run.observe(fresh, at)
    run.observe(fresh, at)
    run.decide("ACCEPT", at)
    run.simulated_open(quote.price, at)
    lost = FeedSnapshot(settings.instrument_id, FeedHealth.STALE, "STALE", None, (), at, at)
    run.observe(lost, at)
    assert PaperReplay(path).position == run.position
    revised = FeedSnapshot(settings.instrument_id, FeedHealth.FRESH, "OK", quote,
                           tuple(bars[1:16]), at, at)
    with pytest.raises(JournalConflict):
        run.observe(revised, at + timedelta(seconds=1))
    assert PaperReplay(path).health == "HISTORY_CONFLICT"


def test_adapter_to_paper_outage_never_rearms(tmp_path):
    from quantedge.market_data.live import UpstoxLiveFeed

    settings, bars = fixture()
    path = tmp_path / "paper.db"
    run = PaperReplay.create(path, settings)
    key = "NSE_FO|FIXTURE"
    at = bars[16].open_time
    feed = UpstoxLiveFeed(instrument_id=settings.instrument_id, instrument_key=key,
                          session_start=START, session_end=bars[-1].close_time,
                          stale_after=timedelta(seconds=2))
    feed.connected(at)
    feed.on_message({"type": "market_info", "marketInfo": {
        "segmentStatus": {"NSE_FO": "NORMAL_OPEN"}}}, at)
    feed.on_message({"type": "initial_feed", "feeds": {key: {"ltpc": {}}}}, at)
    stamp = int(at.timestamp() * 1000)
    feed.on_message({"type": "live_feed", "currentTs": stamp, "feeds": {
        key: {"ltpc": {"ltt": stamp, "ltp": bars[16].open}}}}, at)
    feed.reconcile(bars, at)
    run.observe(feed.snapshot(at), at)
    assert len(run.bars) == 16 and run.status == "PENDING"
    feed.disconnected(at)
    run.observe(feed.snapshot(at), at)
    assert PaperReplay(path).reason == "DATA_OUTAGE"
    with pytest.raises(ValueError):
        run.decide("ACCEPT", at)


def test_outage_requires_complete_bar_history_for_exit(tmp_path):
    run, bars = proposal(tmp_path / "recover.db")
    at = bars[16].open_time
    run.decide("ACCEPT", at)
    run.simulated_open(bars[16].open, at)
    lost = FeedSnapshot(run.config.instrument_id, FeedHealth.STALE, "STALE", None, (), at, at)
    run.observe(lost, at)
    end = bars[-1].close_time
    with pytest.raises(ValueError):
        run.completed(bars[-1], end)
    assert run.position and not run.trade
    restored = FeedSnapshot(run.config.instrument_id, FeedHealth.CLOSED, "CLOSED", None,
                            tuple(bars), end, end)
    run.observe(restored, end)
    assert run.trade.exit_time == end
    assert run.trade.exit_reason.value == "SESSION_END"
