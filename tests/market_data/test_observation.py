"""Synthetic wire projections. No vendor package or network dependency."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

import pytest

from quantedge.instruments.provider_mapping import InstrumentProviderMapping
from quantedge.market_data.observation import Observer

START = datetime(2026, 11, 18, 4, tzinfo=timezone.utc)
SECOND = timedelta(seconds=1)
KEY = "NSE_FO|DEMO"
MAPPING = InstrumentProviderMapping(mapping_id="mock", instrument_id="demo",
                                    provider="UPSTOX", provider_instrument_id=KEY,
                                    provider_symbol="dummy", exchange="NSE", segment="NSE_FO",
                                    valid_from=START.date())


class Message:
    def ParseFromString(self, raw):
        name, index = raw.decode().split("/")
        self.currentTs = int((START + int(index) * SECOND).timestamp() * 1000)
        self.type = {"open": 2, "closed": 2, "overlay": 2, "snapshot": 0}.get(name, 1)
        self.marketInfo = NS(segmentStatus={"NSE_FO": 3 if name == "closed" else 2},
                             expiringIndexStatus={"NSE_FO": True} if name == "overlay" else {},
                             casMarketStatus={}, preOpenSessionStatus={})
        quote = NS(bidP=99 if name == "different" else 100, askP=101, askQ=1, bidQ=1)
        full = NS(HasField=lambda k: k == "marketFF",
                  marketFF=NS(marketLevel=NS(bidAskQuote=[quote])))
        key = "OTHER" if name == "wrong" else KEY
        self.feeds = {} if self.type == 2 else {
            key: NS(requestMode=0 if name == "ltpc" else 1, fullFeed=full)}

    def HasField(self, key):
        return key == "marketInfo" and self.type == 2


class Stream:
    instrument_key = KEY
    now = START

    @contextmanager
    def observe(self):
        def events():
            for value in self.values:
                if isinstance(value, Exception):
                    raise value
                if isinstance(value, int):
                    self.now = START + value * SECOND
                    yield "heartbeat", None
                else:
                    yield "binary", value
        yield events()


@pytest.fixture
def replay():
    stream = Stream()
    observer = Observer(mapping=MAPPING, start=START, end=START + 60*SECOND,
                        timeout=5*SECOND, clock=lambda: stream.now, response_factory=Message)

    def run(*events):
        stream.values = events
        rows = list(observer.run(stream))
        assert all(row.freshness == "UNKNOWN" and not hasattr(row, "price") for row in rows)
        assert rows[-1].envelope_at is None
        return rows

    return run


STARTUP = (b"open/0", b"snapshot/0")


def test_handshake_duplicate_heartbeat_and_reconnect(replay):
    rows = replay(*STARTUP, b"tick/0", 1, b"tick/0", 2, b"tick/2", b"tick/1")
    assert rows[2].health == "OBSERVING"
    assert rows[3].envelope_at == START
    assert rows[4].reason == "DUPLICATE"
    assert rows[-2].reason == "OUT_OF_ORDER"
    assert rows[-1].updates == 2 and rows[-1].health == "DISCONNECTED"
    assert replay(b"tick/2")[-1].health == "HALTED"
    assert replay(b"open/2", b"snapshot/2", b"tick/2")[-1].updates == 0


@pytest.mark.parametrize("events,reason", [
    ((b"tick/0",), "UNEXPECTED_STREAM"),
    ((b"open/0", b"tick/0"), "UPDATE_BEFORE_SNAPSHOT"),
    ((*STARTUP, b"closed/0"), "MARKET_NOT_NORMAL"),
    ((*STARTUP, b"overlay/0"), "STATUS_OVERLAY"),
    ((*STARTUP, b"tick/0", b"different/0"), "CONFLICTING_DEPTH"),
    ((*STARTUP, b"wrong/0"), "UNEXPECTED_STREAM"),
    ((*STARTUP, b"ltpc/0"), "INVALID_FRAME"),
    ((*STARTUP, b"tick/1"), "ENVELOPE_TIME"),
    ((*STARTUP, b"bad"), "INVALID_FRAME"),
    ((3, 5), "STREAM_TIMEOUT"),
    ((*STARTUP, 5), "TRANSPORT_TIMEOUT"),
    ((*STARTUP, b"tick/0", 3, 5), "STREAM_TIMEOUT"),
    ((*STARTUP, 60), "SESSION_END"),
    ((*STARTUP, PermissionError()), "AUTHORIZATION_ENDED"),
    ((*STARTUP, TimeoutError()), "TRANSPORT_TIMEOUT"),
    ((*STARTUP, ConnectionError()), "CONNECTION_LOST"),
])
def test_fail_closed(replay, events, reason):
    assert replay(*events)[-1].reason == reason


def test_status_repeats_cannot_keep_a_silent_book_alive(replay):
    rows = replay(*STARTUP, b"tick/0", 3, b"open/3", b"snapshot/3", 5)
    assert rows[-2].health == "SYNCING"
    assert rows[-1].reason == "STREAM_TIMEOUT"


def test_wrong_mapping_prevents_transport_start():
    observer = Observer(mapping=MAPPING, start=START, end=START+60*SECOND,
                        timeout=5*SECOND, clock=lambda: START, response_factory=Message)
    with pytest.raises(ValueError, match="key"):
        list(observer.run(NS(instrument_key="NSE_FO|OTHER")))
