"""Read-only V3 session diagnostics with indicative market data."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from quantedge.instruments.provider_mapping import InstrumentProviderMapping
from quantedge.market_data.depth import decode_depth, subscription
from quantedge.market_data.projection import MarketView, project_market


@dataclass(frozen=True, slots=True)
class Observation:
    health: str
    reason: str
    received_at: datetime
    envelope_at: datetime | None = None
    updates: int = 0
    freshness: str = "UNKNOWN"
    market: MarketView | None = None


def _utc(value: datetime):
    if value.utcoffset() is None:
        raise ValueError("Observation requires timezone-aware clocks")
    return value.astimezone(timezone.utc)


class Observer:
    """One session. Each run requires a new status and initial full D5 snapshot.

    The injected transport must enforce bounded reads during a silent interval.
    Health describes transport and stream ordering only. V3 currentTs is not
    an exchange-side order-book timestamp. No executable quote, fill or signal is emitted.
    """

    def __init__(self, *, mapping: InstrumentProviderMapping, start: datetime, end: datetime,
                 timeout: timedelta, clock, response_factory):
        self.start, self.end = _utc(start), _utc(end)
        ist = ZoneInfo("Asia/Kolkata")
        day = self.start.astimezone(ist).date()
        if (self.start >= self.end or day != self.end.astimezone(ist).date()
                or timeout <= timedelta(0)):
            raise ValueError("Invalid session or timeout")
        if (mapping.provider != "UPSTOX" or mapping.segment != "NSE_FO"
                or mapping.exchange != "NSE" or mapping.valid_from > day
                or (mapping.valid_to and mapping.valid_to < day)):
            raise ValueError("Expected applicable NSE futures mapping")
        self.key = mapping.provider_instrument_id
        subscription(self.key)
        self.instrument_id = mapping.instrument_id
        self.clock, self.timeout, self.factory = clock, timeout, response_factory
        self._last = None
        self._signature = None
        self._trade_at = None

    def _binary(self, raw, now, phase, prior):
        msg = self.factory()
        msg.ParseFromString(raw)
        stamp = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=msg.currentTs)
        if not self.start <= stamp <= now or now - stamp >= self.timeout:
            return "HALTED", "ENVELOPE_TIME", prior
        if msg.type == 2:
            info = msg.marketInfo
            if msg.feeds or "NSE_FO" not in info.segmentStatus or info.segmentStatus["NSE_FO"] != 2:
                return "HALTED", "MARKET_NOT_NORMAL", stamp
            if any("NSE_FO" in overlay for overlay in (
                    info.expiringIndexStatus, info.preOpenSessionStatus, info.casMarketStatus)):
                return "HALTED", "STATUS_OVERLAY", stamp
            if prior and stamp < prior:
                return "HALTED", "STATUS_REVERSAL", prior
            return "SNAPSHOT", "STATUS_RECEIVED", stamp
        if phase == "STATUS" or msg.HasField("marketInfo") or set(msg.feeds) != {self.key}:
            return "HALTED", "UNEXPECTED_STREAM", prior
        if msg.type == 0:
            feed = msg.feeds[self.key]
            if (phase != "SNAPSHOT" or stamp < prior or feed.requestMode != 1
                    or not feed.fullFeed.HasField("marketFF")
                    or not 1 <= len(feed.fullFeed.marketFF.marketLevel.bidAskQuote) <= 5):
                return "HALTED", "INVALID_SNAPSHOT", prior
            return "UPDATES", "SNAPSHOT_RECEIVED", stamp
        if msg.type != 1 or phase != "UPDATES":
            return "HALTED", "UPDATE_BEFORE_SNAPSHOT", prior
        decode_depth(raw, self.factory, instrument_key=self.key,
                     instrument_id=self.instrument_id, received_at=now)
        if stamp < prior or (self._last and stamp < self._last):
            return phase, "OUT_OF_ORDER", prior
        signature = project_market(msg.feeds[self.key].fullFeed.marketFF,
                                   instrument_id=self.instrument_id, start=self.start, stamp=stamp)
        if self._last == stamp:
            if signature != self._signature:
                return "HALTED", "CONFLICTING_DEPTH", prior
            return phase, "DUPLICATE", prior
        if signature.trade_at:
            if self._trade_at and signature.trade_at < self._trade_at:
                return "HALTED", "TRADE_TIME_REVERSAL", prior
            self._trade_at = signature.trade_at
        self._last, self._signature = stamp, signature
        return phase, "D5_RECEIVED", stamp

    def run(self, transport):
        if transport.instrument_key != self.key:
            raise ValueError("Transport key differs from dated mapping")
        previous = _utc(self.clock())
        if not self.start <= previous < self.end:
            yield Observation("CLOSED", "OUTSIDE_SESSION", previous)
            return
        phase, stamp, count = "STATUS", None, 0
        synced = False
        progress = previous
        terminal = "DISCONNECTED", "END_OF_STREAM"
        now = previous
        try:
            with transport.observe() as events:
                for kind, raw in events:
                    now = _utc(self.clock())
                    if now < previous or now >= self.end:
                        terminal = ("HALTED", "CLOCK_REVERSAL") if now < previous else ("CLOSED", "SESSION_END")
                        break
                    if now - previous >= self.timeout:
                        terminal = "STALE", "TRANSPORT_TIMEOUT"
                        break
                    previous = now
                    if now - progress >= self.timeout:
                        terminal = "STALE", "STREAM_TIMEOUT"
                        break
                    if kind == "heartbeat" and raw is None:
                        reason = "HEARTBEAT"
                    elif kind == "binary" and type(raw) is bytes and raw:
                        try:
                            phase, reason, stamp = self._binary(raw, now, phase, stamp)
                        except Exception:
                            terminal = "HALTED", "INVALID_FRAME"
                            break
                        if phase == "HALTED":
                            terminal = phase, reason
                            break
                        if reason == "STATUS_RECEIVED":
                            synced = False
                        if reason == "D5_RECEIVED":
                            synced = True
                            count += 1
                            progress = stamp
                    else:
                        terminal = "HALTED", "INVALID_EVENT"
                        break
                    yield Observation("OBSERVING" if synced else "SYNCING",
                                      reason, now, stamp, count,
                                      market=self._signature if reason == "D5_RECEIVED" else None)
        except PermissionError:
            terminal = "AUTH_REQUIRED", "AUTHORIZATION_ENDED"
        except TimeoutError:
            terminal = "STALE", "TRANSPORT_TIMEOUT"
        except ConnectionError:
            terminal = "DISCONNECTED", "CONNECTION_LOST"
        yield Observation(*terminal, now, updates=count)
