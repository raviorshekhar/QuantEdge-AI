"""Versioned offline workspace projection. Never load additional bars or request quotes."""

from datetime import datetime
from hashlib import sha256
import json

from quantedge.api.reports import report
from quantedge.api.dashboard import _pick, _serialize
from quantedge.market_data.models import MarketCandle
from quantedge.strategies.orb.opening_range import IST, calculate_opening_range


def _mode(data: dict) -> str:
    if data.get("observation") or (data.get("demo") and data.get("historical")):
        raise ValueError("Expected one offline source")
    if data.get("demo"):
        return "demo"
    if data.get("historical"):
        return "history"
    if data["health"]["status"] == "SAMPLE":
        return "sample"
    return "journal"


def _bars(data: dict, mode: str):
    bars = [MarketCandle.model_validate(row) for row in data.get("candles", [])]
    at = data.get("now") or data["health"].get("last_received")
    if not bars:
        return [], at

    # The sample is a static chart. All other sources require an explicit replay clock.
    if mode == "sample":
        at = bars[-1].close_time
    if not isinstance(at, datetime) or at.utcoffset() is None or bars[-1].close_time > at:
        raise ValueError("Unconfirmed replay prefix")
    first = bars[0]
    if first.open_time.second or first.open_time.microsecond:
        raise ValueError("Expected minute open labels")
    if first.open_time.astimezone(IST).date() != bars[-1].open_time.astimezone(IST).date():
        raise ValueError("Expected a single IST date")
    for prior, bar in zip(bars, bars[1:]):
        if bar.instrument_id != first.instrument_id or bar.open_time != prior.close_time:
            raise ValueError("Expected one contiguous instrument series")
    return bars, at


def _aggregate(bars: list[MarketCandle], minutes: int) -> list[dict]:
    """Anchor to the replay's first visible minute and omit unfinished groups."""
    result = []
    for offset in range(0, len(bars) - minutes + 1, minutes):
        group = bars[offset:offset + minutes]
        first = group[0]
        volumes = [bar.volume for bar in group]
        result.append(dict(
            instrument_id=first.instrument_id, timestamp=first.open_time.isoformat(),
            open=str(first.open), high=str(max(bar.high for bar in group)),
            low=str(min(bar.low for bar in group)), close=str(group[-1].close),
            volume=None if None in volumes else sum(volumes),
        ))
    return result


def serialize(data: dict) -> bytes:
    """Extend the V1 allowlist without serializing private replay objects."""
    mode = _mode(data)
    bars, at = _bars(data, mode)
    # Leave the V1 serializer and its nested field allowlists intact.
    result = json.loads(_serialize(dict(data, candles=[], depth=[])))
    series = {f"{n}m": _aggregate(bars, n) for n in (1, 5, 15)}
    result.update(schema_version=2, mode=mode, candles=series["1m"], series=series,
                  opening_range=None, capital=None)

    if mode in ("demo", "journal"):
        if data.get("initial_capital") is not None and data.get("currency"):
            result["capital"] = _pick(dict(
                initial=data["initial_capital"], currency=data["currency"],
                margin=(result["position"] or {}).get("margin"),
            ), "initial currency margin")
        opening = data.get("opening_range")
        if opening:
            if not bars or opening["start"] != bars[0].open_time:
                raise ValueError("Opening range must begin with the session")
            verified = calculate_opening_range(
                bars, instrument_id=bars[0].instrument_id, start=opening["start"],
                end=opening["end"], as_of=at)
            if (opening["high"], opening["low"]) != (verified.high, verified.low):
                raise ValueError("Conflicting opening range")
            result["opening_range"] = _pick(opening, "start end high low")

    health = result["health"]
    fresh = (mode == "demo" and health["fresh"] is True and health["status"] == "SIMULATED"
             and data.get("recovery") != "Recovery required")
    health["execution_eligible"] = False
    if fresh:
        result["depth"] = [_pick(row, "bid ask bid_qty ask_qty") for row in data.get("display_depth", [])]
    else:
        health["fresh"] = False
        result["bid"] = result["ask"] = None
    if not fresh or not result["position"] or not (result["valuation"] or {}).get("fresh"):
        result["valuation"] = None
    result["report"] = report(result, bars, at, data.get("closed_risk"))
    result["evidence_id"] = sha256(json.dumps(result, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return json.dumps(result, allow_nan=False, separators=(",", ":")).encode()
