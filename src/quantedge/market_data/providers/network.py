"""Explicit, read-only V3 transport. No token discovery, refresh, or startup I/O."""

from contextlib import contextmanager, suppress
from datetime import datetime, timedelta
from email.utils import format_datetime, parsedate_to_datetime
from http.client import HTTPSConnection
import json
from logging import Logger
import re
import socket
import ssl
from threading import Timer
from time import monotonic
from urllib.parse import quote, urlsplit

import certifi
from pydantic import SecretStr

from quantedge.market_data.live import IntradayHistory, _utc
from quantedge.market_data.providers.transport import RestrictedTransport
from quantedge.market_data.providers.upstox import map_upstox_candles
from quantedge.market_data.providers.upstox_stream import AUTHORIZE


def _tls():
    # Explicit trust roots. Ignore ambient proxy, SSLKEYLOGFILE and custom CA variables.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(certifi.where())
    return context


def _cache_metadata(headers):
    # Parse only single, canonical values. Never retain free-form response headers.
    ages = headers.get_all("Age") or []
    dates = headers.get_all("Date") or []
    age = int(ages[0]) if len(ages) == 1 and re.fullmatch("[0-9]{1,10}", ages[0]) else None
    if len(dates) == 1 and len(dates[0]) == 29:
        try:
            stamp = parsedate_to_datetime(dates[0])
            if format_datetime(stamp, usegmt=True) == dates[0]:
                return age, stamp
        except (ValueError, TypeError, OverflowError):
            pass
    return age, None


def _get(path, token, remaining, limit, *, check_status=None, before_send=None, timing=None):
    deadline = monotonic() + remaining()

    def budget():
        seconds = min(remaining(), deadline - monotonic())
        if seconds <= 0:
            raise TimeoutError
        return seconds

    conn = HTTPSConnection("api.upstox.com", timeout=budget(), context=_tls())
    conn.set_debuglevel(0)
    watchdog = None
    try:
        conn.connect()
        stream = conn.sock

        # The stdlib HTTP parser can do many socket reads for a single header.
        def interrupt():
            with suppress(OSError):
                stream.shutdown(socket.SHUT_RDWR)

        watchdog = Timer(budget(), interrupt)
        watchdog.daemon = True
        watchdog.start()
        stream.settimeout(budget())
        if before_send is not None:
            before_send()
        conn.request("GET", path, headers={
            "Accept": "application/json", "Accept-Encoding": "identity",
            "Authorization": "Bearer " + token.get_secret_value()})
        stream.settimeout(budget())
        with conn.getresponse() as response:
            if timing is not None:
                timing("headers_at", response.headers)
            if check_status is not None:
                check_status(response.status)
            if response.status in (401, 403):
                raise PermissionError
            if (response.status != 200 or response.headers.get_content_type() != "application/json"
                    or response.getheader("Content-Encoding", "identity") != "identity"):
                raise ConnectionError
            data = bytearray()
            while len(data) <= limit and not response.isclosed():
                stream.settimeout(budget())
                chunk = response.read1(limit + 1 - len(data))
                if not chunk:
                    break
                data.extend(chunk)
            if timing is not None:
                timing("body_at")
            budget()
            if len(data) > limit:
                raise ConnectionError
            payload = json.loads(data)
            if payload["status"] != "success":
                raise ConnectionError
            return payload
    finally:
        if watchdog is not None:
            watchdog.cancel()
        conn.close()


class _Stream:
    """Sans-I/O avoids redirects and library reconnects. Caller owns the TLS socket."""

    def __init__(self, stream, uri, remaining, max_bytes):
        from websockets.client import ClientProtocol
        from websockets.http11 import Response
        from websockets.uri import parse_uri

        logger = Logger("quantedge-private")
        logger.disabled = True
        self.protocol = ClientProtocol(parse_uri(uri), max_size=max_bytes, logger=logger)
        self.stream, self.remaining = stream, remaining
        self.protocol.send_request(self.protocol.connect())
        self._flush()
        self.events = self._receive()
        event = next(self.events)
        if not isinstance(event, Response) or event.status_code != 101:
            raise ConnectionError

    def _flush(self):
        for chunk in self.protocol.data_to_send():
            if chunk:
                self.stream.settimeout(self.remaining())
                self.stream.sendall(chunk)

    def _receive(self):
        deadline = monotonic() + self.remaining()
        handshake = 0
        while True:
            left = min(self.remaining(), deadline - monotonic())
            if left <= 0:
                raise TimeoutError
            self.stream.settimeout(left)
            data = self.stream.recv(16384)
            if not data:
                raise ConnectionError
            if handshake is not None:
                handshake += len(data)
                if handshake > 65536:
                    raise ConnectionError
            self.remaining()
            self.protocol.receive_data(data)
            if self.protocol.handshake_exc or self.protocol.parser_exc:
                raise ConnectionError
            self._flush()  # includes protocol-generated pong
            for event in self.protocol.events_received():
                handshake = None
                yield event
                deadline = monotonic() + self.remaining()

    def send_binary(self, data):
        self.protocol.send_binary(data)
        self._flush()

    def __iter__(self):
        from websockets.frames import Opcode

        for event in self.events:
            if event.opcode in (Opcode.PING, Opcode.PONG):
                yield "heartbeat", None
            elif event.opcode == Opcode.BINARY and event.fin:
                yield "binary", bytes(event.data)
            else:
                # No text, fragments or user-controlled subscriptions.
                raise ConnectionError


class _NetworkTransport(RestrictedTransport):
    """A credential cannot be renewed or revived. Build a new client with new consent."""

    def renew(self, expires_at):
        raise PermissionError("Construct a new transport for a new credential")


def build_transport(*, instrument_key: str, allowed_host: str, timeout: timedelta,
                    clock, token: SecretStr, expires_at: datetime, max_bytes: int,
                    allow_history: bool = False) -> RestrictedTransport:
    """Construct only. The caller must explicitly authorize each observation session."""
    if (not isinstance(token, SecretStr)
            or not re.fullmatch(r"[A-Za-z0-9._~-]+", token.get_secret_value())
            or type(max_bytes) is not int or max_bytes <= 0 or type(allow_history) is not bool):
        raise ValueError("Invalid observation settings")
    expiry = _utc(expires_at)

    def remaining():
        if transport._wire._expiry is None:
            raise PermissionError("Observation revoked")
        seconds = (expiry - _utc(clock())).total_seconds()
        if seconds <= 0:
            raise PermissionError("Observation credential expired")
        return min(seconds, timeout.total_seconds())

    def authorize(**policy):
        if policy["url"] != AUTHORIZE:
            raise PermissionError
        return _get(urlsplit(AUTHORIZE).path, token, remaining, max_bytes)

    @contextmanager
    def connect(uri, **policy):
        with socket.create_connection((allowed_host, 443), timeout=remaining()) as raw:
            raw.settimeout(remaining())
            with _tls().wrap_socket(raw, server_hostname=allowed_host) as secure:
                yield _Stream(secure, uri.get_secret_value(), remaining, max_bytes)

    transport = _NetworkTransport(instrument_key=instrument_key, allowed_host=allowed_host,
                                  timeout=timeout, clock=clock, authorize=authorize,
                                  socket=connect)
    transport._wire.renew(expiry)
    remaining()

    def history(window):
        wire = transport._wire
        generation = wire._generation
        wire._check(generation)
        start = _utc(clock())
        if window is not None and not window[0] <= start < window[1]:
            return HistoryWindowElapsed("Outside scheduled intraday slot")
        path = "/v3/historical-candle/intraday/" + quote(instrument_key, safe="") + "/minutes/1"

        metrics = {}
        origin = monotonic()

        def timing(field, headers=None):
            metrics[field] = _utc(clock())
            if headers is not None:
                metrics["cache_age_seconds"], metrics["server_date"] = _cache_metadata(headers)
            if field == "body_at":
                metrics["elapsed_us"] = int((monotonic() - origin) * 1_000_000)

        def check_slot():
            # DNS and TLS can consume the remaining fraction of this minute.
            timing("sent_at")
            if not window[0] <= metrics["sent_at"] < window[1]:
                raise HistoryWindowElapsed

        try:
            options = {"before_send": check_slot, "timing": timing} if window is not None else {}
            payload = _get(path, token, remaining, max_bytes, **options)
            map_upstox_candles(payload, instrument_key)
        except HistoryWindowElapsed:
            return HistoryWindowElapsed("Intraday slot elapsed before GET")
        except TimeoutError:
            return IntradayTimeout("Intraday request timed out")
        except (ValueError, TypeError, ArithmeticError, AttributeError, KeyError):
            return InvalidIntradayPayload("Invalid intraday candles")
        remaining()
        wire._check(generation)
        return IntradayHistory(instrument_key, "1m", start, payload, **metrics)

    if allow_history:
        transport._history = history
    return transport


class HistoryWindowElapsed(Exception):
    """The scheduled minute changed before dispatch. No request was made."""


class IntradayTimeout(TimeoutError, ConnectionError):
    """Preserve the existing connection error contract for callers."""


class InvalidIntradayPayload(ConnectionError):
    """Response received but unable to decode provider candles."""


def fetch_intraday(transport: RestrictedTransport, *,
                   window: tuple[datetime, datetime] | None = None) -> IntradayHistory:
    """Explicit opt-in. The consumer must still validate session and completed prefix."""
    if not hasattr(transport, "_history"):
        raise PermissionError("Intraday history disabled")
    # Pass only sanitized failure categories through the generic provider I/O wrapper.
    history = transport._wire._io(lambda: transport._history(window))
    if isinstance(history, (IntradayTimeout, InvalidIntradayPayload, HistoryWindowElapsed)):
        raise history
    return history
