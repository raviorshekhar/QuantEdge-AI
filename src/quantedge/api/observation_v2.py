"""Read-only V2 projection. No replay controller, trading data or provider client."""

from datetime import datetime
from importlib.resources import files
import json

from quantedge.api.dashboard import _pick
from quantedge.api.display_v2 import _aggregate, _bars


def assets():
    root = files("quantedge.api.workspace_v2")
    manifest = {
        "/": ("text/html", "observation.html"),
        "/shell.css": ("text/css", "shell.css"),
        "/observation.css": ("text/css", "observation.css"),
        "/chart.js": ("text/javascript", "chart.js"),
        "/observation.js": ("text/javascript", "observation.js"),
    }
    return {path: (mime, root.joinpath(name).read_text(encoding="utf-8"))
            for path, (mime, name) in manifest.items()}


def _verified_bars(data, check):
    """Never promote a merged WebSocket bar to an independently verified candle."""
    if check["outcome"] not in ("VERIFIED", "PENDING_HISTORY"):
        if check["complete"]:
            raise ValueError("Unverified coverage")
        return []
    count = check["rest_eligible"]
    pending = check["outcome"] == "PENDING_HISTORY"
    through = check["verified_through"]
    if (any(type(check[k]) is not int for k in
            ("rest_eligible", "expected", "current_expected", "current_merged", "missing"))
            or check["missing"] != int(pending) or count < 0
            or count + check["missing"] != check["expected"]
            or check["current_merged"] != len(data["candles"])
            or not check["expected"] <= check["current_merged"] <= check["current_expected"]):
        raise ValueError("Invalid REST coverage")
    if type(check["complete"]) is not bool or check["complete"] != (
            not pending and count == check["current_expected"]):
        raise ValueError("Invalid completion claim")
    if pending and (not check["pending_deadline"] or not check["pending_open"]
                    or datetime.fromisoformat(check["pending_deadline"]) <= data["now"]
                    or check["first_missing"] != check["pending_open"]
                    or (count and check["pending_open"] != through)):
        raise ValueError("Invalid pending interval")
    if not count:
        return []
    if not through:
        raise ValueError("Missing verification boundary")
    bars, _ = _bars(dict(now=data["now"], candles=data["candles"][:count]), "observation")
    if bars[-1].close_time != datetime.fromisoformat(through):
        raise ValueError("Invalid verification boundary")
    return bars


def serialize(data):
    health = data["health"]
    if (data.get("observation") is not True or data.get("demo") or data.get("historical")
            or any(data.get(k) for k in ("trades", "position", "signals"))
            or health.get("execution_eligible") is not False or health.get("quote_age") != "UNKNOWN"):
        raise ValueError("Expected observation-only data")
    sources = {"SYNTHETIC": "synthetic_observation", "Upstox V3": "observation"}
    mode = sources[data["source"].split(" · ")[0]]
    result = _pick(data, "contract now observation")
    state = _pick(health, "status market last_trade trade_stale update_age_ms envelope_age_ms "
                  "trade_age_ms quote_age execution_eligible")
    check = _pick(data.get("reconciliation") or {},
                  "complete outcome expected rest_eligible current_expected current_merged missing "
                  "first_missing pending_open pending_deadline verified_through checked_at")
    observing = state["status"] == "OBSERVING" and state["market"] == "NORMAL_OPEN"
    if check["outcome"] not in (None, "VERIFIED", "PENDING_HISTORY"):
        observing = False
    state["price"] = (_pick(health, "price")["price"]
                      if observing and state["trade_stale"] is False else None)
    depth = [_pick(level, "bid bid_qty ask ask_qty") for level in data["depth"]] if observing else []
    if len(depth) > 5:
        raise ValueError("Expected D5")
    bars = _verified_bars(data, check)
    result.update(schema_version=2, mode=mode, health=state, depth=depth, reconciliation=check,
                  series={f"{n}m": _aggregate(bars, n) for n in (1, 5, 15)})
    return json.dumps(result, allow_nan=False, separators=(",", ":")).encode()
