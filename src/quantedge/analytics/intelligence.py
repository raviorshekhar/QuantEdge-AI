"""Offline, descriptive price context. Never authorizes an entry or a score."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Context, Decimal, localcontext

from quantedge.analytics.indicators import IST, calculate_vwap
from quantedge.market_data.models import MarketCandle


VERSION = "prefix-direction/1"
FACTOR_VERSION = "close-location/1"


def _relation(value: Decimal, reference: Decimal) -> str:
    if value == reference:
        return "equal"
    return "above" if value > reference else "below"


def describe(bars: list[MarketCandle], as_of: datetime) -> dict:
    """Classify one visible, continuous minute prefix. Offline close = availability.

    The start is the first supplied minute, which can be later than market open.
    Input order matters. Never sort away an ingestion fault.
    """
    if not isinstance(as_of, datetime) or as_of.utcoffset() is None:
        raise ValueError("Use an aware replay time")
    visible = [bar for bar in bars if bar.close_time <= as_of]
    clock = as_of.astimezone(IST)
    result = dict(version=VERSION, factor_version=FACTOR_VERSION, as_of=clock.isoformat(),
                  timeframe="1m", coverage=len(visible), instrument_id=None, reason=None,
                  score=None, score_status="UNCALIBRATED", evidence={})

    def abstain(reason, message):
        return dict(result, label="UNAVAILABLE", reason=reason, explanation=message,
                    score_status="INSUFFICIENT_EVIDENCE")

    if not visible:
        return abstain("NO_CLOSED_BARS", "No completed minutes at this replay time.")
    first, last = visible[0], visible[-1]
    if any(bar.instrument_id != first.instrument_id for bar in visible):
        return abstain("MIXED_INSTRUMENTS", "One contract is required.")
    result["instrument_id"] = first.instrument_id
    if any(bar.open_time.astimezone(IST).date() != clock.date() for bar in visible):
        return abstain("SESSION_MISMATCH", "Use one IST date per study.")
    if (first.open_time.second or first.open_time.microsecond or
            any(a.close_time != b.open_time for a, b in zip(visible, visible[1:]))):
        return abstain("INVALID_GRID", "Missing, repeated, off-grid or unordered minutes.")
    if last.close_time != clock.replace(second=0, microsecond=0):
        return abstain("STALE", "Latest completed minute is missing.")
    if any(bar.volume is None for bar in visible):
        return abstain("MISSING_VOLUME", "Volume coverage is incomplete.")
    if first.volume == 0:
        return abstain("NO_FIRST_VOLUME", "First minute has no traded volume.")
    if last.volume == 0:
        return abstain("NO_LAST_VOLUME", "Latest minute has no traded volume.")

    # Reuse the project indicator with a fixed arithmetic context for replay.
    with localcontext(Context(prec=34)):
        vwap = calculate_vwap(visible)[-1]
    if vwap is None:
        return abstain("NO_VWAP", "No weighted price available.")
    opening = _relation(last.close, first.open)
    weighted = _relation(last.close, vwap)
    evidence = dict(first_open=str(first.open), last_close=str(last.close), vwap=str(vwap),
                    close_vs_open=opening, close_vs_vwap=weighted,
                    start=first.open_time.astimezone(IST).isoformat(),
                    end=last.close_time.astimezone(IST).isoformat())
    if opening == weighted == "above":
        label = "UPWARD"
    elif opening == weighted == "below":
        label = "DOWNWARD"
    else:
        label = "MIXED"
    explanation = (f"Close {opening} the first visible open and {weighted} the visible VWAP. "
                   "Descriptive only. Predictive confidence is unknown.")
    return dict(result, label=label, evidence=evidence, explanation=explanation)


def confirmation_factors(bars: list[MarketCandle], generated: datetime,
                         available: datetime, direction: str) -> dict:
    """Frozen confirmation evidence shared by the replay ledger and research runs.

    Distances are price points signed toward the proposed side. The same close
    drives both comparisons, so do not combine these into a confidence score.
    """
    if direction not in ("LONG", "SHORT"):
        raise ValueError("Invalid proposal side")
    if available.utcoffset() is None or generated.utcoffset() is None or available < generated:
        raise ValueError("Invalid proposal time")
    context = describe(bars, generated)
    reason = context["reason"]
    if generated.second or generated.microsecond:
        reason = "OFF_GRID_CONFIRMATION"
    elif available != generated:
        reason = "DELAYED_RECEIPT"
    factors = []
    if reason is None:
        evidence = context["evidence"]
        with localcontext(Context(prec=34)):
            close = Decimal(evidence["last_close"])
            for reference in ("first_open", "vwap"):
                delta = close - Decimal(evidence[reference])
                points = delta if direction == "LONG" else -delta
                relation = "ALIGNED" if points > 0 else "OPPOSED" if points < 0 else "NEUTRAL"
                factors.append(dict(reference=reference, relation=relation, points=str(points),
                                    points_display=format(points, ".4f")))
    return dict(context, review_version="confirmation-factors/1", direction=direction,
                available=available.astimezone(IST).isoformat(), factors=factors,
                abstention=reason, score_status="INSUFFICIENT_EVIDENCE" if reason else "UNCALIBRATED")


@dataclass(frozen=True, slots=True)
class Fold:
    train: tuple[date, ...]
    embargo: tuple[date, ...]
    test: tuple[date, ...]


def walk_forward(sessions: list[date], *, initial_train: int, embargo: int,
                 test_size: int) -> tuple[Fold, ...]:
    """Expanding training sets with explicit gaps and disjoint full test blocks.

    Caller supplies verified session dates in order, excluding final holdout data.
    Sizes count sessions, not elapsed days. An incomplete tail stays unused.
    """
    if any(type(n) is not int for n in (initial_train, embargo, test_size)):
        raise ValueError("Expected integer session counts")
    if min(initial_train, test_size) < 1 or embargo < 0:
        raise ValueError("Invalid split sizes")
    dates = tuple(sessions)
    if any(type(d) is not date for d in dates) or any(a >= b for a, b in zip(dates, dates[1:])):
        raise ValueError("Expected strictly increasing session dates")
    if initial_train + embargo + test_size > len(dates):
        raise ValueError("Insufficient session dates for one complete fold")
    folds = []
    for cut in range(initial_train + embargo, len(dates) - test_size + 1, test_size):
        folds.append(Fold(dates[:cut-embargo], dates[cut-embargo:cut], dates[cut:cut+test_size]))
    return tuple(folds)
