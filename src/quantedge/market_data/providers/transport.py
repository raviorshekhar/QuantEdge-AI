"""One-key V3 full-depth transport contract. Offline fixtures only.

No HTTP client, WebSocket implementation, credentials or order methods.
Injected fixtures must implement the indicated timeouts and TLS settings.
The observation consumer must validate status, snapshot and exchange timing.
"""

from contextlib import contextmanager
from datetime import timedelta
import re

from quantedge.market_data.depth import subscription
from quantedge.market_data.providers.upstox_stream import AUTHORIZE, ReplayTransport

_FEED_PATH = "/market-data-feeder/v3/upstox-developer-api/feeds"
_FIELD = r"[A-Za-z0-9._~-]+"
_QUERY = rf"(?:requestId={_FIELD}&code={_FIELD}|code={_FIELD}&requestId={_FIELD})"


class RestrictedTransport:
    """Single-owner offline harness. No automatic connection or reconnect."""

    def __init__(self, *, instrument_key: str, allowed_host: str, timeout: timedelta,
                 clock, authorize, socket):
        if not isinstance(timeout, timedelta) or timeout <= timedelta(0):
            raise ValueError("Supply a positive I/O timeout")
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.upstox\.com", allowed_host):
            raise ValueError("Require an explicitly approved Upstox feed host")
        if not instrument_key.isascii():
            raise ValueError("Expected an ASCII key")
        subscription(instrument_key)
        self._key = instrument_key
        self._busy = False
        endpoint = re.compile(re.escape("wss://" + allowed_host + _FEED_PATH) + r"\?" + _QUERY)
        timeout_seconds = timeout.total_seconds()

        def grant(url):
            if url != AUTHORIZE:
                raise PermissionError
            data = authorize(method="GET", url=AUTHORIZE, timeout=timeout_seconds,
                             verify=True, follow_redirects=False)
            if not endpoint.fullmatch(data["data"]["authorized_redirect_uri"]):
                raise PermissionError
            return data

        def connect(uri):
            # Pass the same validated value to the fixture. Do not expose it to the observer.
            if not endpoint.fullmatch(uri.get_secret_value()):
                raise PermissionError
            return socket(uri, timeout=timeout_seconds, verify=True, follow_redirects=False)

        self._wire = ReplayTransport(authorize=grant, socket=connect, clock=clock,
                                     response_factory=None)

    @property
    def instrument_key(self):
        return self._key

    def renew(self, expires_at):
        self._wire.renew(expires_at)

    def revoke(self):
        self._wire.revoke()

    def run(self):
        raise PermissionError("Authenticated transport disabled pending separate approval")

    @contextmanager
    def observe(self):
        """Subscribe exactly once per grant. Expose only inbound events to callers."""
        if self._busy:
            raise RuntimeError("Observation already active")
        self._busy = True
        try:
            with self._wire.connect() as frames:
                frames.send_binary(subscription(self._key))
                events = self._events(frames)
                try:
                    yield events
                finally:
                    events.close()
        finally:
            self._busy = False

    def _events(self, frames):
        # Reuse the wire's sanitized I/O and authorization generation. Its
        # normal iterator projects LTPC, which must never substitute for D5.
        wire = self._wire
        wire._check(frames.generation)
        reader = wire._io(lambda: iter(frames.stream))
        end = object()
        while True:
            wire._check(frames.generation)
            event = wire._io(lambda: next(reader, end))
            wire._check(frames.generation)
            if event is end:
                return
            if not isinstance(event, tuple) or len(event) != 2:
                raise ConnectionError("Invalid observation")
            kind, value = event
            if kind == "unauthorized":
                self.revoke()
                raise PermissionError("Authorization ended")
            if kind == "heartbeat" and value is None:
                yield "heartbeat", None
            elif kind == "binary" and type(value) is bytes and value:
                yield "binary", value
            else:
                raise ConnectionError("Unsupported observation")
