"""Single-writer Upstox V3 market-data adapter. Network activation is disabled."""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from uuid import uuid4
from zoneinfo import ZoneInfo

from quantedge.market_data.models import MarketCandle
from quantedge.market_data.providers.upstox import map_upstox_candles

IST = ZoneInfo("Asia/Kolkata")
MINUTE = timedelta(minutes=1)


def _utc(at: datetime) -> datetime:
    if at.utcoffset() is None:
        raise ValueError("Expected timezone-aware time")
    return at.astimezone(timezone.utc)


def _millis(raw) -> datetime:
    if not str(raw).isdigit():
        raise ValueError("Expected epoch milliseconds")
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=int(raw))


class FeedHealth(StrEnum):
    FRESH = "FRESH"
    SYNCING = "SYNCING"
    STALE = "STALE"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    DISCONNECTED = "DISCONNECTED"
    CLOSED = "CLOSED"
    HALTED = "HALTED"


@dataclass(frozen=True, slots=True)
class Quote:
    price: Decimal
    traded_at: datetime
    provider_at: datetime
    received_at: datetime


@dataclass(frozen=True, slots=True)
class FeedSnapshot:
    instrument_id: str
    health: FeedHealth
    reason: str
    quote: Quote | None
    candles: tuple[MarketCandle, ...]
    last_heartbeat: datetime | None
    reconciled_at: datetime | None

    @property
    def fresh(self) -> bool:
        return self.health == FeedHealth.FRESH


@dataclass(frozen=True, slots=True)
class IntradayHistory:
    """Binding supplied by the REST requester, never inferred from OHLCV."""
    instrument_key: str
    timeframe: str
    requested_at: datetime
    response: dict
    sent_at: datetime | None = None
    headers_at: datetime | None = None
    body_at: datetime | None = None
    cache_age_seconds: int | None = None
    server_date: datetime | None = None
    elapsed_us: int | None = None


class UpstoxLiveFeed:
    """One explicitly mapped NSE futures session. Inject observations in receipt order."""

    def __init__(self, *, instrument_id: str, instrument_key: str,
                 session_start: datetime, session_end: datetime, stale_after: timedelta):
        self.start, self.end = _utc(session_start), _utc(session_end)
        if not instrument_id.strip() or not instrument_key.startswith("NSE_FO|") or not instrument_key[7:]:
            raise ValueError("Missing futures mapping")
        if (self.start >= self.end or self.start.astimezone(IST).date() != self.end.astimezone(IST).date()
                or any(t.second or t.microsecond for t in (self.start, self.end))):
            raise ValueError("Invalid IST session")
        if stale_after <= timedelta(0):
            raise ValueError("Specify a positive staleness threshold")
        self.instrument_id, self.key = instrument_id, instrument_key
        self.stale_after = stale_after
        self._connected = False
        self._auth_required = False
        self._halt = ""
        self._clock = None
        self._heartbeat = None
        self._quote = None
        self._last_trade = None
        self._bars = ()
        self._reconciled = None
        self._market_open = False
        self._status_at = None
        self._snapshot_seen = False

    def run(self, *args, **kwargs):
        raise PermissionError("Live transport disabled pending readiness approval")

    def _observe(self, now):
        instant = _utc(now)
        if self._clock and instant < self._clock:
            raise ValueError("Observation clock moved backwards")
        self._clock = instant
        return instant

    def connected(self, now: datetime) -> bytes:
        """After successful socket authorization, subscribe once per connection."""
        instant = self._observe(now)
        if self._halt or self._connected:
            raise RuntimeError("Cannot start a duplicate or halted connection")
        self._connected, self._auth_required = True, False
        self._market_open = self._snapshot_seen = False
        self._heartbeat = instant
        self._quote = self._reconciled = None
        return json.dumps({"guid": str(uuid4()), "method": "sub",
                           "data": {"mode": "ltpc", "instrumentKeys": [self.key]}}).encode()

    def disconnected(self, now: datetime, *, unauthorized=False):
        self._observe(now)
        self._connected = False
        self._auth_required = unauthorized or self._auth_required
        self._quote = self._reconciled = None

    def heartbeat(self, now: datetime):
        instant = self._observe(now)
        if self._connected:
            self._heartbeat = instant

    def on_message(self, payload: dict, now: datetime):
        instant = self._observe(now)
        if not self._connected or self._halt:
            return
        try:
            kind = payload.get("type", "initial_feed")
            if kind == "market_info":
                status_at = _millis(payload["currentTs"]) if "currentTs" in payload else instant
                if status_at > instant:
                    raise ValueError
                if self._status_at and status_at < self._status_at:
                    return
                self._status_at = status_at
                info = payload["marketInfo"]
                if "NSE_FO" in info.get("expiringIndexStatus", {}):
                    # The broad segment remains open when expiring contracts close.
                    self._halt = "VERIFY_EXPIRY_STATUS"
                    return
                self._market_open = info["segmentStatus"]["NSE_FO"] == "NORMAL_OPEN"
                if not self._market_open:
                    self._quote = None
                self._heartbeat = instant
                return
            if kind not in ("initial_feed", "live_feed"):
                raise ValueError
            feeds = payload["feeds"]
            if set(feeds) != {self.key}:
                raise ValueError
            data = feeds[self.key]["ltpc"]
            if kind == "initial_feed":
                self._snapshot_seen = True
                self._heartbeat = instant
                return
            if not self._snapshot_seen or not self._market_open:
                return
            traded = _millis(data["ltt"])
            provider = _millis(payload["currentTs"])
            price = Decimal(str(data["ltp"]))
            if not price.is_finite() or price <= 0 or not traded <= provider <= instant:
                raise ValueError
            if not self.start <= traded < self.end:
                return
            last = self._last_trade
            if last and traded == last.traded_at and price != last.price:
                self._halt = "CONFLICTING_QUOTE"
                return
            if last and (traded <= last.traded_at or provider < last.provider_at):
                return
            self._heartbeat = instant
            self._quote = self._last_trade = Quote(price, traded, provider, instant)
        except (ValueError, TypeError, AttributeError, KeyError, OverflowError, InvalidOperation):
            self._halt = "INVALID_FRAME"

    def on_history(self, data: IntradayHistory, now: datetime):
        """Wire path. A delayed response cannot finalize the minute it was requested in."""
        instant = self._observe(now)
        if not self._connected or self._halt:
            return
        if (not isinstance(data, IntradayHistory) or data.instrument_key != self.key
                or data.timeframe != "1m" or not isinstance(data.requested_at, datetime)
                or data.requested_at.utcoffset() is None or data.requested_at > instant):
            self._halt = "INVALID_HISTORY_BINDING"
            return
        requested = _utc(data.requested_at)
        elapsed = (min(instant, self.end) - self.start) // MINUTE
        if requested < self.start + max(0, elapsed) * MINUTE:
            self._reconciled = None
            return
        self.on_intraday(data.response, now)

    def on_intraday(self, response: dict, now: datetime):
        """Offline fixture API. The transport always uses on_history instead."""
        try:
            bars = map_upstox_candles(response, self.instrument_id)
        except (ValueError, TypeError, AttributeError, OverflowError, KeyError):
            self._halt = "INVALID_HISTORY"
            return
        self.reconcile(bars, now)

    def reconcile(self, candles, now: datetime):
        """Atomically validate the complete session prefix. Never revise released bars."""
        instant = self._observe(now)
        if self._halt or not self._connected:
            return
        by_time = {}
        for bar in candles:
            if not isinstance(bar, MarketCandle) or bar.instrument_id != self.instrument_id:
                self._halt = "WRONG_INSTRUMENT"
                return
            if not self.start <= bar.open_time < self.end or bar.close_time > instant:
                continue
            if bar.open_time.second or bar.open_time.microsecond or bar.volume is None:
                self._halt = "INVALID_BAR"
                return
            old = by_time.setdefault(bar.open_time, bar)
            if old != bar:
                self._halt = "CONFLICTING_BAR"
                return
        if any(by_time.get(bar.open_time, bar) != bar for bar in self._bars):
            self._halt = "REVISED_BAR"
            return
        count = max(0, (min(self.end, instant) - self.start) // MINUTE)
        if len(by_time) != count:
            self._reconciled = None
            return
        self._bars = tuple(by_time[k] for k in sorted(by_time))
        self._reconciled = instant

    def snapshot(self, now: datetime) -> FeedSnapshot:
        instant = self._observe(now)
        state = FeedHealth
        quote = self._quote
        expected = max(0, (min(self.end, instant) - self.start) // MINUTE)
        if self._halt:
            health, reason = state.HALTED, self._halt
        elif self._auth_required:
            health, reason = state.AUTH_REQUIRED, "REAUTHORIZE"
        elif instant >= self.end and (not self._reconciled or len(self._bars) != expected):
            health, reason = state.SYNCING, "FINAL_HISTORY_REQUIRED"
        elif not self.start <= instant < self.end:
            health, reason = state.CLOSED, "OUTSIDE_SESSION"
        elif not self._connected:
            health, reason = state.DISCONNECTED, "NO_SOCKET"
        elif instant - self._heartbeat >= self.stale_after:
            health, reason = state.STALE, "HEARTBEAT_TIMEOUT"
        elif not self._market_open or not self._snapshot_seen:
            health, reason = state.SYNCING, "WAITING_FOR_MARKET"
        elif quote is None:
            health, reason = state.SYNCING, "WAITING_FOR_TRADE"
        elif instant - quote.traded_at >= self.stale_after:
            health, reason = state.STALE, "QUOTE_TIMEOUT"
        elif not self._reconciled or len(self._bars) != expected:
            health, reason = state.SYNCING, "HISTORY_REQUIRED"
        else:
            health, reason = state.FRESH, "OK"
        return FeedSnapshot(self.instrument_id, health, reason, quote, self._bars,
                            self._heartbeat, self._reconciled)


def replay_connections(feed, *, connect, clock, pause, retry_delays):
    """Drive injected offline sockets. Each reconnect requires fresh authorization.

    connect returns a context manager with send_binary and iterable events.
    It must raise PermissionError on failed or expired authorization.
    """
    delays = iter(retry_delays)
    while True:
        try:
            with connect() as socket:
                socket.send_binary(feed.connected(clock()))
                for kind, data in socket:
                    now = clock()
                    if kind == "heartbeat":
                        feed.heartbeat(now)
                    elif kind == "intraday":
                        feed.on_history(data, now)
                    elif kind == "message":
                        feed.on_message(data, now)
                    elif kind == "unauthorized":
                        raise PermissionError
                    else:
                        raise ValueError("Unknown replay event")
                    view = feed.snapshot(now)
                    yield view
                    if view.health in (FeedHealth.HALTED, FeedHealth.CLOSED):
                        return
                    if view.health == FeedHealth.STALE:
                        break
        except PermissionError:
            feed.disconnected(clock(), unauthorized=True)
            yield feed.snapshot(clock())
            return
        except (TimeoutError, ConnectionError):
            pass
        finally:
            feed.disconnected(clock())
        yield feed.snapshot(clock())
        delay = next(delays, None)
        if delay is None:
            return
        if delay <= 0:
            raise ValueError("Retry delay must be positive")
        pause(delay)
