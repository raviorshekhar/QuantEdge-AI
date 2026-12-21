"""Synthetic session lengths and repeated CSV fixture bars. No return inference."""

import json
from datetime import timedelta

import pytest

from test_backtest_economics import START, config
from test_paper_replay import fixture
from quantedge.api.monitor import snapshot
from quantedge.backtesting import BacktestSession
from quantedge.backtesting.orb_research import replay_orb
from quantedge.market_data.live import FeedHealth, IntradayHistory, UpstoxLiveFeed
from quantedge.paper_trading.journal import Journal
from quantedge.paper_trading.replay import PaperReplay

KEY = "NSE_FO|SYNTHETIC"


def session_fixture(minutes, short, cutoff_breakout=False):
    settings, seed = fixture(short)
    end = START + timedelta(minutes=385)
    start = end - timedelta(minutes=minutes)
    window = BacktestSession(start=start, entry_cutoff=end - timedelta(minutes=2),
                             square_off=end, max_entries=1)
    # The first strict break closes either at the cutoff or 16 minutes after open.
    confirm = minutes - 3 if cutoff_breakout else 15
    rows = [seed[0]] * confirm + [seed[15], seed[16]] + [seed[-1]] * (minutes - confirm - 2)
    bars = [bar.model_copy(update={"timestamp": start + timedelta(minutes=i)})
            for i, bar in enumerate(rows)]
    terms = settings.economics
    margin = terms.sizing.margins[0].model_copy(update={"valid_until": end})
    policy = terms.sizing.model_copy(update={"margins": (margin,)})
    cfg = config(terms.model_copy(update={"sizing": policy}), sessions=[window],
                 start_time=start, end_time=end)
    feed = UpstoxLiveFeed(instrument_id=cfg.instrument_id, instrument_key=KEY,
                          session_start=start, session_end=end, stale_after=timedelta(seconds=5))
    return cfg, bars, feed


def subscribe(feed, at):
    subscription = json.loads(feed.connected(at))
    assert subscription["data"]["instrumentKeys"] == [KEY]
    feed.on_message({"type": "market_info", "marketInfo": {
        "segmentStatus": {"NSE_FO": "NORMAL_OPEN"}}}, at)
    feed.on_message({"type": "initial_feed", "feeds": {KEY: {"ltpc": {}}}}, at)
    return subscription["guid"]


def deliver(feed, paper, prefix, at, expected):
    # REST is reverse ordered, includes one duplicate, and may arrive late.
    rows = [[b.open_time.isoformat(), b.open, b.high, b.low, b.close, b.volume, None]
            for b in reversed(prefix)]
    response = {"status": "success", "data": {"candles": rows + [rows[0]]}}
    feed.on_history(IntradayHistory(KEY, "1m", at, response), at)
    if at < feed.end:
        for instant in (at, at, at - timedelta(seconds=1)):
            stamp = int(instant.timestamp() * 1000)
            feed.on_message({"type": "live_feed", "currentTs": stamp, "feeds": {
                KEY: {"ltpc": {"ltt": stamp, "ltp": prefix[-1].close}}}}, at)
        assert feed.snapshot(at).quote.traded_at == at
    frame = feed.snapshot(at)
    assert frame.health == expected
    paper.observe(frame, at)
    paper.observe(frame, at)


@pytest.mark.parametrize("minutes,short", [(385, False), (80, True)])
def test_feed_through_recovered_session_and_dashboard(tmp_path, minutes, short):
    cfg, bars, feed = session_fixture(minutes, short)
    path = tmp_path / "session.db"
    run = PaperReplay.create(path, cfg)
    guid = subscribe(feed, cfg.start_time)
    at = bars[16].open_time
    deliver(feed, run, bars[:16], at, FeedHealth.FRESH)
    assert run.signal.generated_at == at
    run.decide("ACCEPT", at)
    run.simulated_open(bars[16].open, at)
    assert snapshot(run)["position"]["risk"] > 0
    run = PaperReplay(path)
    run.simulated_open(bars[16].open, at)
    feed.disconnected(at, unauthorized=True)
    run.observe(feed.snapshot(at), at)
    assert run.health == "AUTH_REQUIRED" and run.position
    assert snapshot(run)["health"]["price"] is None
    resumed = bars[21].open_time
    assert subscribe(feed, resumed) != guid
    deliver(feed, run, bars[:18] + bars[19:21], resumed, FeedHealth.SYNCING)
    assert len(run.bars) == 16 and not run.trade
    deliver(feed, run, bars[:21], resumed, FeedHealth.FRESH)
    deliver(feed, run, bars[:-1], bars[-1].open_time, FeedHealth.FRESH)
    feed.heartbeat(cfg.end_time)
    waiting = feed.snapshot(cfg.end_time)
    assert waiting.health == FeedHealth.SYNCING
    run.observe(waiting, cfg.end_time)
    assert run.position and not run.trade
    late = cfg.end_time + timedelta(seconds=2)
    deliver(feed, run, bars, late, FeedHealth.CLOSED)

    recovered = PaperReplay(path)
    view = snapshot(recovered)
    assert recovered.at == late
    assert recovered.trade.exit_time == cfg.end_time
    assert recovered.trade.exit_reason.value == "SESSION_END"
    reference = replay_orb(cfg, bars)
    trade, = reference.trades
    assert recovered.trade == trade.model_copy(update={"trade_id": recovered.trade.trade_id})
    assert view["position"] is None and len(view["candles"]) == minutes
    signal, = view["signals"]
    assert signal["signal_id"] == trade.signal_id and signal["status"] == "FILLED"
    row, = view["trades"]
    assert row["charges"] == row["opening_fee"] + row["closing_fee"] == trade.charges
    assert view["gross"] - row["charges"] == view["net"] == trade.net_pnl
    kinds = [e["type"] for batch in Journal(path).read() for e in batch.events]
    for kind in ("PROPOSED", "ENTRY_ORDER", "ENTRY_FILL", "EXIT_ORDER", "EXIT_FILL"):
        assert kinds.count(kind) == 1


def test_first_confirmation_at_exclusive_cutoff(tmp_path):
    cfg, bars, feed = session_fixture(80, False, cutoff_breakout=True)
    run = PaperReplay.create(tmp_path / "cutoff.db", cfg)
    subscribe(feed, cfg.start_time)
    deliver(feed, run, bars[:-2], cfg.sessions[0].entry_cutoff, FeedHealth.FRESH)
    deliver(feed, run, bars, cfg.end_time, FeedHealth.CLOSED)
    assert run.opening.high < bars[-3].close
    assert not snapshot(run)["signals"] and not run.trade
    assert not replay_orb(cfg, bars).submitted_signals
