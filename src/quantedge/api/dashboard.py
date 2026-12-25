"""Local monitor with optional capability-protected synthetic replay. No imports from provider or order clients."""

import json
import secrets
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer

from quantedge.api.view import _ASSETS

_FIELDS = {
    "backtest": "gross net charges trades drawdown reason",
    "events": "at type reason",
    "valuation": "price unrealized source fresh as_of",
    "health": "status last_received last_trade price fresh trade_stale market quote_age envelope execution_eligible update_age_ms envelope_age_ms trade_age_ms",
    "depth": "bid bid_qty ask ask_qty",
    "reconciliation": ("outcome requested_at checked_at expected rest_eligible merged missing "
                       "first_missing last_missing latest_rest_open outside_session not_closed "
                       "offending_open request_offset_us pending_open pending_deadline verified_through current_expected current_merged complete"),
    "opening_range": "high low",
    "position": "direction quantity entry stop target risk opened margin planned costs estimate",
    "candles": "instrument_id timestamp open high low close",
    "signals": "signal_id direction status reason entry stop target generated expires",
    "trades": "trade_id direction quantity entry exit gross charges net reason opened closed opening_fee closing_fee",
}


def _pick(row: dict, fields: str) -> dict:
    result = {}
    for field in fields.split():
        value = row.get(field)
        if isinstance(value, Decimal):
            value = str(value)
        if isinstance(value, datetime):
            value = value.isoformat()
        if value is not None and type(value) not in (str, bool, int, float):
            raise ValueError("Expected scalar display data")
        result[field] = value
    return result


def _serialize(data: dict) -> bytes:
    result = _pick(data, "source gross net demo historical revision remaining total now recovery bid ask observation contract")
    for key, fields in _FIELDS.items():
        if key in ("candles", "signals", "trades", "events", "depth"):
            result[key] = [_pick(row, fields) for row in data.get(key, [])]
        elif data.get(key) is not None:
            result[key] = _pick(data[key], fields)
        else:
            result[key] = None
    return json.dumps(result, allow_nan=False).encode()


class _LoopbackServer(ThreadingHTTPServer):
    def server_bind(self):
        # HTTPServer normally reverse-resolves even a literal loopback address.
        # The private launcher requires only the bound IPv4 address and port.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address


def make_server(snapshot: Callable[[], dict], port: int, *, demo=None, private=False, v2=False,
                observation_v2=False) -> ThreadingHTTPServer:
    """Bind only IPv4 loopback. Caller owns lifecycle and supplies thread-safe data."""
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("Invalid dashboard port")

    if observation_v2:
        if v2 or demo is not None or private is not True:
            raise ValueError("Observation requires a dedicated private server")
        from quantedge.api.observation_v2 import assets, serialize
        files = assets()
    elif v2:
        from quantedge.api.display_v2 import serialize
        from quantedge.api.workspace_v2 import assets
        files = assets()
    else:
        serialize, files = _serialize, _ASSETS
    capability = secrets.token_urlsafe(32) if demo is not None or private or v2 else None

    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def log_message(self, *args):
            # Do not log arbitrary request paths or query strings.
            pass

        def _send(self, code, mime, body):
            self.send_response(code)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; connect-src 'self'; script-src 'self'; "
                "style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _same_origin(self, *, mutation=False):
            host = f"127.0.0.1:{self.server.server_port}"
            origins = self.headers.get_all("Origin")
            return (self.headers.get_all("Host") == [host]
                    and (origins == [f"http://{host}"] or (not mutation and origins is None))
                    and ((self.path == "/" and not mutation)
                         or self.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none")))

        def _authorized(self):
            values = self.headers.get_all("Authorization") or []
            return (len(values) == 1 and values[0].isascii()
                    and secrets.compare_digest(values[0], f"Bearer {capability}"))

        def do_GET(self):
            if not self._same_origin():
                return self._send(403, "text/plain", b"Forbidden")
            if v2 and self.path == "/flow":
                from quantedge.api.demo import Demo
                if not isinstance(demo, Demo):
                    return self._send(404, "text/plain", b"Not found")
                if not self._authorized():
                    return self._send(403, "text/plain", b"Forbidden")
                from quantedge.api.flow import synthetic_flow
                body = json.dumps(synthetic_flow(), allow_nan=False).encode()
                return self._send(200, "application/json", body)
            if self.path == "/snapshot":
                if capability is not None and not self._authorized():
                    return self._send(403, "text/plain", b"Forbidden")
                try:
                    body = serialize(snapshot())
                except Exception:
                    return self._send(503, "text/plain", b"Snapshot unavailable")
                return self._send(200, "application/json", body)
            if self.path not in files:
                return self._send(404, "text/plain", b"Not found")
            mime, text = files[self.path]
            self._send(200, mime, text.encode())

        def do_POST(self):
            self.close_connection = True
            analysis = v2 and self.path in ("/study", "/ask")
            if not analysis and (demo is None or self.path != "/action"):
                return self._send(404, "text/plain", b"Not found")
            if not self._same_origin(mutation=True) or not self._authorized():
                return self._send(403, "text/plain", b"Forbidden")
            limit = 4096 if analysis else 512
            lengths = self.headers.get_all("Content-Length") or []
            if (self.headers.get_all("Content-Type") != ["application/json"]
                    or "Transfer-Encoding" in self.headers or len(lengths) != 1
                    or not lengths[0].isascii() or not lengths[0].isdecimal()
                    or len(lengths[0]) > 4 or not 0 < int(lengths[0]) <= limit):
                return self._send(400, "text/plain", b"Invalid request")
            try:
                pairs = json.loads(self.rfile.read(int(lengths[0])).decode(), object_pairs_hook=tuple)
                if analysis:
                    if not isinstance(pairs, tuple) or len(dict(pairs)) != len(pairs):
                        raise ValueError
                    return self._analysis(dict(pairs))
                if not isinstance(pairs, tuple) or len(pairs) != 3:
                    raise ValueError
                payload = dict(pairs)
                if (set(payload) != {"action", "revision", "signal_id"}
                        or type(payload["revision"]) is not int or payload["revision"] < 0
                        or type(payload["signal_id"]) not in (str, type(None))
                        or not isinstance(payload["action"], str)
                        or payload["action"] not in demo.actions):
                    raise ValueError
            except (ValueError, TypeError, OSError, RecursionError):
                return self._send(400, "text/plain", b"Invalid request")
            try:
                updated = demo.apply(**payload)
                if updated is None:
                    return self._send(409, "text/plain", b"Reload session")
                body = serialize(updated)
            except Exception:
                return self._send(503, "text/plain", b"Replay unavailable")
            self._send(200, "application/json", body)

        def _analysis(self, payload):
            # No client-supplied snapshot, paths, tool names or journal writes.
            ask = self.path == "/ask"
            fields = {"question"} if ask else {"buy", "sell", "slippage"}
            if set(payload) != fields | {"evidence_id"} or any(type(v) is not str for v in payload.values()):
                raise ValueError
            evidence_id = payload.pop("evidence_id")
            if ask and not (payload["question"].isprintable() and 1 <= len(payload["question"].strip()) <= 500):
                raise ValueError
            try:
                current = json.loads(serialize(snapshot()))
                if current["evidence_id"] != evidence_id:
                    return self._send(409, "text/plain", b"Refresh evidence")
                if ask:
                    from quantedge.api.evidence import explain
                    result = explain(current, **payload)
                else:
                    from quantedge.api.study import study
                    result = study(current, **payload)
                body = json.dumps(dict(evidence_id=evidence_id, result=result), allow_nan=False).encode()
            except (ValueError, ArithmeticError):
                return self._send(400, "text/plain", b"Unsupported analysis")
            except Exception:
                return self._send(503, "text/plain", b"Evidence unavailable")
            self._send(200, "application/json", body)

    server = _LoopbackServer(("127.0.0.1", port), Handler)
    server.capability = capability
    return server
