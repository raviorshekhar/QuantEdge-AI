"""Offline synthetic V3 frames using prices from the checked-in CSV fixture."""

import json
from contextlib import nullcontext
from datetime import timedelta
from pathlib import Path

import pytest

from quantedge.market_data.csv_reader import load_candles
from quantedge.market_data.live import FeedHealth, UpstoxLiveFeed, replay_connections


BARS = load_candles(Path(__file__).resolve().parents[2] / "data/sample/nifty_futures_sample.csv")
START = BARS[0].open_time
KEY = "NSE_FO|FUT001"
INFO = {"type": "market_info", "marketInfo": {"segmentStatus": {"NSE_FO": "NORMAL_OPEN"}}}
INITIAL = {"type": "initial_feed", "feeds": {KEY: {"ltpc": {}}}}


def tick(at=START):
    stamp = str(int(at.timestamp() * 1000))
    return {"type": "live_feed", "currentTs": stamp, "feeds": {
        KEY: {"ltpc": {"ltt": stamp, "ltp": str(BARS[0].open)}},
    }}


@pytest.fixture
def feed():
    return UpstoxLiveFeed(
        instrument_id=BARS[0].instrument_id, instrument_key=KEY, session_start=START,
        session_end=BARS[-1].close_time, stale_after=timedelta(seconds=5),
    )


def sync(feed, at=START):
    message = json.loads(feed.connected(at))
    assert message["data"] == {"mode": "ltpc", "instrumentKeys": [KEY]}
    feed.on_message(INFO, at)
    feed.on_message(INITIAL, at)
    feed.reconcile(BARS, at)
    assert not feed.snapshot(at).fresh
    feed.on_message(tick(at), at)
    return message["guid"]


def test_disabled(feed):
    with pytest.raises(PermissionError):
        feed.run(token=object())
    assert feed.snapshot(START).health == FeedHealth.DISCONNECTED


def test_duplicate_old_and_heartbeat_do_not_refresh_price(feed):
    t = START + timedelta(seconds=1)
    sync(feed, t)
    original = feed.snapshot(t)
    assert original.fresh and original.quote.price == BARS[0].open
    now = t + timedelta(seconds=5)
    feed.on_message(tick(t), now)
    feed.on_message(tick(START), now)
    feed.heartbeat(now)
    assert feed.snapshot(now).quote == original.quote
    assert feed.snapshot(now).reason == "QUOTE_TIMEOUT"


def test_stalled_transport_and_clock(feed):
    sync(feed)
    assert feed.snapshot(START + timedelta(seconds=5)).reason == "HEARTBEAT_TIMEOUT"
    with pytest.raises(ValueError):
        feed.snapshot(START)


def test_reconnect_and_reconcile(feed):
    guid = sync(feed)
    feed.disconnected(START)
    now = BARS[2].open_time
    assert guid != sync(feed, now)
    assert feed.snapshot(now).candles == tuple(BARS[:2])
    feed.reconcile(BARS[1:], now)
    assert not feed.snapshot(now).fresh
    feed.reconcile([*reversed(BARS), BARS[0]], now)
    assert feed.snapshot(now).fresh
    changed = BARS[0].model_copy(update={"volume": 0})
    feed.reconcile([changed, *BARS[1:]], now)
    assert feed.snapshot(now).reason == "REVISED_BAR"
    assert feed.snapshot(now).candles[0] == BARS[0]


@pytest.mark.parametrize("frame", [
    {"type": "live_feed", "feeds": {}}, tick(START + timedelta(seconds=1)),
    {"type": "live_feed", "feeds": {"other": {}}}, {},
])
def test_invalid_frames_fail_closed(feed, frame):
    sync(feed)
    feed.on_message(frame, START)
    assert feed.snapshot(START).health == FeedHealth.HALTED


def test_session_close_is_exclusive(feed):
    sync(feed)
    feed.reconcile(BARS, BARS[-1].close_time)
    view = feed.snapshot(BARS[-1].close_time)
    assert view.health == FeedHealth.CLOSED
    assert view.candles == tuple(BARS)


def test_rest_completion(feed):
    sync(feed)
    bar = BARS[0]
    payload = {"status": "success", "data": {"candles": [[
        bar.open_time.isoformat(), bar.open, bar.high, bar.low, bar.close, bar.volume, None,
    ]]}}
    feed.on_intraday(payload, START)
    assert not feed.snapshot(START).candles
    feed.on_intraday(payload, bar.close_time)
    assert feed.snapshot(bar.close_time).candles == (bar,)


def test_reauthorization_and_bounded_retry(feed):
    subscriptions, delays = [], []

    class Socket:
        def send_binary(self, frame):
            subscriptions.append(json.loads(frame))

        def __iter__(self):
            if len(subscriptions) == 1:
                raise ConnectionError
            yield "unauthorized", None

    views = list(replay_connections(
        feed, connect=lambda: nullcontext(Socket()), pause=delays.append,
        clock=lambda: START, retry_delays=[1, 2],
    ))
    assert delays == [1]
    assert len(subscriptions) == 2
    assert views[-1].health == FeedHealth.AUTH_REQUIRED


def test_synthetic_wire_grant_expiry_and_reuse(feed):
    from quantedge.market_data.providers.upstox_stream import ReplayTransport
    now = [START]
    sent = []

    class Socket:
        def send_binary(self, data):
            sent.append(json.loads(data))

        def __iter__(self):
            yield "heartbeat", None
            now[0] += timedelta(seconds=1)
            yield "heartbeat", None

    def authorize(endpoint):
        assert endpoint.endswith("/v3/feed/market-data-feed/authorize")
        return {"status": "success", "data": {
            "authorized_redirect_uri": "wss://fixture.upstox.com/feed?code=synthetic"}}

    wire = ReplayTransport(authorize=authorize, socket=lambda uri: nullcontext(Socket()),
                           clock=lambda: now[0], response_factory=None)
    with pytest.raises(PermissionError):
        with wire.connect():
            pytest.fail("No authorization")
    wire.renew(START + timedelta(seconds=1))
    views = list(replay_connections(feed, connect=wire.connect, clock=wire.clock,
                                    pause=lambda _: None, retry_delays=[]))
    assert views[-1].health == FeedHealth.AUTH_REQUIRED
    assert len(sent) == 1
    wire.renew(now[0] + timedelta(seconds=1))
    with pytest.raises(PermissionError, match="reused"):
        with wire.connect():
            pytest.fail("Single-use grant reopened")


def test_synthetic_binary_projection():
    from types import SimpleNamespace as NS
    from quantedge.market_data.providers.upstox_stream import decode_frame

    def response():
        enum = NS(values_by_number={1: NS(name="live_feed")})
        return NS(ParseFromString=lambda raw: None, type=1, currentTs=100,
                  DESCRIPTOR=NS(fields_by_name={"type": NS(enum_type=enum)}),
                  feeds={KEY: NS(HasField=lambda name: name == "ltpc", ltpc=NS(ltt=99, ltp=1))})
    assert decode_frame(b"fixture", response)["feeds"][KEY]["ltpc"]["ltt"] == 99
    with pytest.raises(ValueError):
        decode_frame(b"", response)


def history(requested, key=KEY, interval="1m"):
    from quantedge.market_data.live import IntradayHistory

    rows = [[b.open_time.isoformat(), b.open, b.high, b.low, b.close, b.volume, None]
            for b in BARS]
    return IntradayHistory(key, interval, requested, {"status": "success", "data": {"candles": rows}})


def test_final_heartbeat_waits_for_confirmed_history(feed):
    end = BARS[-1].close_time
    now = [START]

    class Socket:
        def send_binary(self, payload):
            assert json.loads(payload)["method"] == "sub"

        def __iter__(self):
            now[0] = end
            yield "heartbeat", None
            yield "intraday", history(end - timedelta(seconds=1))
            now[0] += timedelta(seconds=1)
            yield "intraday", history(end)

    first, late, final = replay_connections(
        feed, connect=lambda: nullcontext(Socket()), clock=lambda: now[0],
        retry_delays=[], pause=lambda _: None,
    )
    assert first.reason == late.reason == "FINAL_HISTORY_REQUIRED"
    assert not late.candles
    assert final.health == FeedHealth.CLOSED and final.candles == tuple(BARS)


@pytest.mark.parametrize("data", [
    {}, history(START, "NSE_FO|OTHER"), history(START, interval="5m"),
    history(START + timedelta(seconds=1)), history(START.replace(tzinfo=None)),
])
def test_wire_rejects_unbound_history(feed, data):
    sync(feed)
    feed.on_history(data, START)
    assert feed.snapshot(START).reason == "INVALID_HISTORY_BINDING"


def test_expiry_overlay_and_status_order(feed):
    sync(feed)
    previous = int(START.timestamp() * 1000) - 1
    feed.on_message(dict(INFO, currentTs=previous, marketInfo={
        "segmentStatus": {"NSE_FO": "NORMAL_CLOSE"}}), START)
    assert feed.snapshot(START).fresh
    feed.on_message(dict(INFO, marketInfo=dict(INFO["marketInfo"],
                        expiringIndexStatus={"NSE_FO": {"status": "CLOSED"}})), START)
    assert feed.snapshot(START).reason == "VERIFY_EXPIRY_STATUS"


def test_conflicting_trade(feed):
    sync(feed)
    changed = tick()
    changed["feeds"][KEY]["ltpc"]["ltp"] = BARS[0].high
    feed.on_message(changed, START)
    assert feed.snapshot(START).reason == "CONFLICTING_QUOTE"


def transport(socket):
    from quantedge.market_data.providers.upstox_stream import ReplayTransport

    def grant(_):
        return {"status": "success", "data": {
            "authorized_redirect_uri": "wss://fixture.upstox.com/feed?code=synthetic"}}

    wire = ReplayTransport(authorize=grant, socket=socket, clock=lambda: START,
                           response_factory=None)
    wire.renew(START + timedelta(minutes=1))
    return wire


def test_invalid_renewal_revokes_authorization():
    wire = transport(lambda _: pytest.fail("Should never dial"))
    with pytest.raises(ValueError):
        wire.renew(START.replace(tzinfo=None))
    with pytest.raises(PermissionError):
        with wire.connect():
            pytest.fail("Old credentials survived")


@pytest.mark.parametrize("stage", ["grant", "factory", "enter", "send", "read", "exit", "consumer"])
def test_no_sensitive_transport_exceptions(stage):
    def check(step):
        if stage == step or (stage == "consumer" and step == "exit"):
            raise RuntimeError("private fixture failure")

    class Socket:
        def __init__(self, uri):
            check("factory")

        def __enter__(self):
            check("enter")
            return self

        def send_binary(self, frame):
            check("send")

        def __iter__(self):
            check("read")
            return iter(())

        def __exit__(self, *args):
            assert args == (None, None, None)
            check("exit")

    wire = transport(Socket)
    if stage == "grant":
        wire.authorize = lambda _: check("grant")
    expected = {"grant": PermissionError, "consumer": LookupError}.get(stage, ConnectionError)
    with pytest.raises(expected) as caught:
        with wire.connect() as frames:
            frames.send_binary(b"synthetic")
            list(frames)
            if stage == "consumer":
                raise LookupError("business logic")
    assert "private fixture" not in str(caught.value)
    assert caught.value.__context__ is None
