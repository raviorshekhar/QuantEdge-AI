"""Opening-range evidence only. Trading rules are deliberately unspecified."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from json import dumps
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

from quantedge.market_data.models import MarketCandle
from quantedge.paper_trading.models import SignalDirection

IST = ZoneInfo("Asia/Kolkata")


def _validate_window(
    instrument_id: str, start: datetime, end: datetime,
) -> tuple[datetime, datetime]:
    if not instrument_id.strip():
        raise ValueError("Opening range requires an instrument")
    if start.utcoffset() is None or end.utcoffset() is None:
        raise ValueError("Expected timezone-aware timestamps")
    start = start.astimezone(timezone.utc)
    end = end.astimezone(timezone.utc)
    if any(t.second or t.microsecond for t in (start, end)):
        raise ValueError("Expected minute-aligned opening range")
    if start >= end or start.astimezone(IST).date() != end.astimezone(IST).date():
        raise ValueError("Opening range must be ordered within one IST date")
    return start, end


@dataclass(frozen=True, slots=True)
class OpeningRange:
    instrument_id: str
    start: datetime
    end: datetime
    high: Decimal
    low: Decimal
    candle_count: int

    def __post_init__(self) -> None:
        start, end = _validate_window(self.instrument_id, self.start, self.end)
        expected = (end - start) // timedelta(minutes=1)
        if type(self.candle_count) is not int or self.candle_count != expected:
            raise ValueError("Candle count must cover the entire opening range")
        prices = (self.low, self.high)
        if not all(isinstance(p, Decimal) and p.is_finite() and p > 0 for p in prices):
            raise ValueError("Opening-range prices must be finite positive Decimals")
        if self.low > self.high:
            raise ValueError("Opening-range low cannot exceed high")
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)


def calculate_opening_range(
    candles: list[MarketCandle],
    *,
    instrument_id: str,
    start: datetime,
    end: datetime,
    as_of: datetime,
) -> OpeningRange:
    """Require exact one-minute coverage of [start, end) as of an explicit instant."""
    start, end = _validate_window(instrument_id, start, end)
    if as_of.utcoffset() is None:
        raise ValueError("Expected timezone-aware evaluation time")
    if as_of < end:
        raise ValueError("Opening range is still incomplete")

    bars = {}
    for candle in candles:
        if not start <= candle.open_time < end:
            continue
        if candle.instrument_id != instrument_id:
            raise ValueError("Unexpected opening-range instrument")
        if candle.open_time.second or candle.open_time.microsecond:
            raise ValueError("Expected minute-aligned candle")
        if candle.open_time in bars:
            raise ValueError("Duplicate opening-range candle")
        bars[candle.open_time] = candle

    if len(bars) != (end - start) // timedelta(minutes=1):
        raise ValueError("Missing opening-range candle")

    return OpeningRange(
        instrument_id=instrument_id,
        start=start,
        end=end,
        high=max(bar.high for bar in bars.values()),
        low=min(bar.low for bar in bars.values()),
        candle_count=len(bars),
    )


def orb_signal_id(
    opening_range: OpeningRange,
    *,
    strategy_id: str,
    strategy_version: str,
    parameters_id: str,
    direction: SignalDirection,
    confirmation: MarketCandle,
    as_of: datetime,
) -> str:
    """Identify one decision per ruleset, configuration, direction and completed bar."""
    if as_of.utcoffset() is None or as_of < confirmation.close_time:
        raise ValueError("Confirmation requires a completed candle")
    if confirmation.open_time.second or confirmation.open_time.microsecond:
        raise ValueError("Expected minute-aligned confirmation")
    if confirmation.instrument_id != opening_range.instrument_id:
        raise ValueError("Unexpected confirmation instrument")
    if confirmation.open_time < opening_range.end:
        raise ValueError("Confirmation cannot overlap the opening range")
    if confirmation.open_time.astimezone(IST).date() != opening_range.start.astimezone(IST).date():
        raise ValueError("Confirmation must belong to the same IST date")
    if not all(s.strip() for s in (strategy_id, strategy_version, parameters_id)):
        raise ValueError("Strategy, version and configuration identity are required")
    key = [
        "quantedge.orb", strategy_id, strategy_version, parameters_id,
        opening_range.instrument_id, opening_range.start.isoformat(),
        opening_range.end.isoformat(), direction.value, confirmation.close_time.isoformat(),
    ]
    return str(uuid5(NAMESPACE_URL, dumps(key)))
