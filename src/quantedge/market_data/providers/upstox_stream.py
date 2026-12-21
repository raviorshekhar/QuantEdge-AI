"""Upstox V3 wire boundary. No credential loader, order client or live dialer."""

from contextlib import contextmanager, suppress
from datetime import datetime
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit

from pydantic import SecretStr

from quantedge.market_data.live import _utc

AUTHORIZE = "https://api.upstox.com/v3/feed/market-data-feed/authorize"


def decode_frame(raw: bytes, response_factory) -> dict:
    """Project the generated V3 FeedResponse into the LTPC adapter's narrow schema."""
    if not isinstance(raw, bytes) or not raw:
        raise ValueError("Expected binary Protobuf frame")
    try:
        message = response_factory()
        message.ParseFromString(raw)
        def enum(obj, name):
            descriptor = obj.DESCRIPTOR.fields_by_name[name].enum_type
            return descriptor.values_by_number[getattr(obj, name)].name
        kind = enum(message, "type")
        if kind == "market_info":
            info = message.marketInfo
            status = info.segmentStatus
            if "NSE_FO" not in status:
                raise ValueError
            field = info.DESCRIPTOR.fields_by_name["segmentStatus"].message_type
            segment = field.fields_by_name["value"].enum_type.values_by_number[status["NSE_FO"]]
            market = dict(segmentStatus={"NSE_FO": segment.name})
            if "NSE_FO" in info.expiringIndexStatus:
                expiry = info.expiringIndexStatus["NSE_FO"]
                market["expiringIndexStatus"] = {"NSE_FO": dict(status=expiry.status,
                                                                updatedTime=expiry.updatedTime)}
            return dict(type=kind, currentTs=message.currentTs, marketInfo=market)
        feeds = {}
        for key, item in message.feeds.items():
            if not item.HasField("ltpc"):
                raise ValueError
            feeds[key] = dict(ltpc=dict(ltt=item.ltpc.ltt, ltp=item.ltpc.ltp))
        return dict(type=kind, currentTs=message.currentTs, feeds=feeds)
    except Exception:
        raise ValueError("Invalid V3 response") from None


class ReplayTransport:
    """Inject recorded authorization, binary websocket and generated schema fixtures.

    No default I/O. The supplied socket handles control ping/pong and must surface
    heartbeat events and bounded read timeouts. Reauthorize on every connection.
    """

    def __init__(self, *, authorize, socket, clock, response_factory):
        self.authorize, self.socket = authorize, socket
        self.clock, self.response_factory = clock, response_factory
        self._used = set()
        self._expiry = None
        self._generation = 0

    def renew(self, expires_at: datetime):
        self.revoke()
        self._expiry = _utc(expires_at)

    def revoke(self):
        self._generation += 1
        self._expiry = None

    def _check(self, generation):
        if (generation != self._generation or self._expiry is None
                or _utc(self.clock()) >= self._expiry):
            raise PermissionError("Reauthorization required")

    def _grant(self):
        try:
            response = self.authorize(AUTHORIZE)
            uri = response["data"]["authorized_redirect_uri"]
            addr = urlsplit(uri)
            if (response["status"] != "success" or addr.scheme != "wss"
                    or not addr.hostname or not addr.hostname.endswith(".upstox.com")
                    or addr.username is not None or addr.password is not None
                    or addr.port not in (None, 443) or addr.fragment):
                raise ValueError
            code, = parse_qs(addr.query)["code"]
            digest = sha256(code.encode()).digest()
            if digest in self._used:
                raise ValueError
            self._used.add(digest)
            return SecretStr(uri)
        except Exception:
            self.revoke()
        raise PermissionError("Invalid or reused authorization")

    def _io(self, operation):
        # Raise outside the provider exception handler to avoid preserving signed
        # URIs in chained exceptions. Only wrap the injected I/O operations.
        try:
            return operation()
        except PermissionError:
            self.revoke()
            failure = PermissionError("Authorization ended")
        except Exception:
            failure = ConnectionError("Feed disconnected")
        raise failure

    @contextmanager
    def connect(self):
        generation = self._generation
        self._check(generation)
        uri = self._grant()
        self._check(generation)
        manager = self._io(lambda: self.socket(uri))
        stream = self._io(lambda: manager.__enter__())
        try:
            self._check(generation)
            yield _Frames(self, generation, stream)
        except BaseException:
            # Consumer errors remain primary, even if cleanup also fails.
            with suppress(ConnectionError, PermissionError):
                self._io(lambda: manager.__exit__(None, None, None))
            raise
        else:
            self._io(lambda: manager.__exit__(None, None, None))


class _Frames:
    def __init__(self, owner, generation, stream):
        self.owner, self.generation, self.stream = owner, generation, stream

    def send_binary(self, frame):
        self.owner._check(self.generation)
        self.owner._io(lambda: self.stream.send_binary(frame))

    def __iter__(self):
        iterator = self.owner._io(lambda: iter(self.stream))
        end = object()
        while True:
            event = self.owner._io(lambda: next(iterator, end))
            if event is end:
                return
            self.owner._check(self.generation)
            if not isinstance(event, tuple) or len(event) != 2:
                raise ConnectionError("Invalid socket event")
            kind, data = event
            if kind == "binary":
                try:
                    payload = decode_frame(data, self.owner.response_factory)
                except ValueError:
                    yield "message", {}
                    return
                yield "message", payload
            elif kind == "unauthorized":
                self.owner.revoke()
                raise PermissionError("Reauthorization required")
            elif kind in ("heartbeat", "intraday"):
                yield kind, data
            else:
                raise ConnectionError("Unexpected socket event")
