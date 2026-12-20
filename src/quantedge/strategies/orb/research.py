"""Frozen research hypothesis. No routing to live or paper execution."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext

from quantedge.market_data.models import MarketCandle
from quantedge.paper_trading.models import SignalDirection, TradeSignal
from quantedge.risk.calculations import _exact_context

from .opening_range import IST, calculate_opening_range, orb_signal_id

STRATEGY = "orb-research"
VERSION = "1"
WINDOW = timedelta(minutes=15)
MINUTE = timedelta(minutes=1)
REWARD = Decimal("2")


def first_breakout(
    candles: list[MarketCandle], *, instrument_id: str, start: datetime,
    entry_cutoff: datetime, as_of: datetime,
) -> TradeSignal | None:
    """Reconstruct the earliest historical proposal, even if it has since expired."""
    if any(t.utcoffset() is None for t in (start, entry_cutoff, as_of)):
        raise ValueError("Research times must be timezone-aware")
    start, cutoff = (t.astimezone(timezone.utc) for t in (start, entry_cutoff))
    if (cutoff.second or cutoff.microsecond or start.second or start.microsecond
            or start.astimezone(IST).date() != cutoff.astimezone(IST).date()
            or cutoff <= start + WINDOW + MINUTE):
        raise ValueError("Require minute boundaries and an eligible open before cutoff")
    end = start + WINDOW
    if as_of < end:
        return None
    opening = calculate_opening_range(
        candles, instrument_id=instrument_id, start=start, end=end, as_of=as_of,
    )
    if opening.low == opening.high:
        raise ValueError("Zero-width opening range requires review")

    completed = sorted(
        (bar for bar in candles if end <= bar.open_time and bar.close_time <= as_of
         and bar.close_time < cutoff),
        key=lambda bar: bar.open_time,
    )
    expected = end
    for index, bar in enumerate(completed):
        if bar.open_time != expected or bar.instrument_id != instrument_id:
            raise ValueError("Missing, misaligned or mismatched confirmation candle")
        if index + 1 < len(completed) and completed[index + 1].open_time == expected:
            raise ValueError("Duplicate confirmation candle")
        expected = bar.close_time
        if bar.close > opening.high:
            direction, stop = SignalDirection.LONG, opening.low
        elif bar.close < opening.low:
            direction, stop = SignalDirection.SHORT, opening.high
        else:
            continue

        # Signed distance handles both sides. The intended entry is known at close.
        with localcontext(_exact_context()):
            target = bar.close + REWARD * (bar.close - stop)
        return TradeSignal(
            signal_id=orb_signal_id(
                opening, strategy_id=STRATEGY, strategy_version=VERSION,
                parameters_id=f"15m-close-2R-1m:{cutoff.isoformat()}",
                direction=direction, confirmation=bar, as_of=bar.close_time,
            ),
            instrument_id=instrument_id, strategy_id=STRATEGY, strategy_version=VERSION,
            direction=direction, suggested_entry=bar.close, suggested_stop_loss=stop,
            suggested_target=target, generated_at=bar.close_time,
            expires_at=bar.close_time + MINUTE,
        )
    if expected + MINUTE <= as_of and expected + MINUTE < cutoff:
        raise ValueError("Missing confirmation candle")
    return None
