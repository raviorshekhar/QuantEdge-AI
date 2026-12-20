"""Decimal risk arithmetic. Only reporting ratios may round."""

from decimal import Context, Decimal, Inexact, ROUND_HALF_EVEN, localcontext

from quantedge.paper_trading.models import SignalDirection
from quantedge.risk.pricing import TickRounding, round_to_tick


def _exact_context() -> Context:
    # Fail rather than silently lose a tick or round a monetary amount.
    context = Context(prec=64, rounding=ROUND_HALF_EVEN)
    context.traps[Inexact] = True
    return context


def difference(left: Decimal, right: Decimal) -> Decimal:
    with localcontext(_exact_context()):
        return left - right


def price_risk(points: Decimal, quantity: int, point_value_per_unit: Decimal) -> Decimal:
    if type(quantity) is not int or quantity <= 0:
        raise ValueError("Quantity must be a positive integer")
    if not all(
        isinstance(v, Decimal) and v.is_finite() and v > 0
        for v in (points, point_value_per_unit)
    ):
        raise ValueError("Risk distance and point value must be finite positive Decimals")
    with localcontext(_exact_context()):
        return points * quantity * point_value_per_unit


def estimated_loss(price_risk_amount: Decimal, costs: Decimal | None) -> Decimal | None:
    if not price_risk_amount.is_finite() or price_risk_amount <= 0:
        raise ValueError("Price risk must be positive")
    if costs is None:
        return None
    if not costs.is_finite() or costs < 0:
        raise ValueError("Costs must be finite and nonnegative")
    with localcontext(_exact_context()):
        return price_risk_amount + costs


def ratio(numerator: Decimal, denominator: Decimal, *, percent: bool = False) -> Decimal:
    if denominator <= 0:
        raise ValueError("Risk denominator must be positive")
    with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
        return (numerator * 100 if percent else numerator) / denominator


def relative_level(
    entry: Decimal,
    distance: Decimal,
    *,
    direction: SignalDirection,
    is_stop: bool,
    tick_size: Decimal,
    rounding: TickRounding,
    multiple: Decimal | None = None,
) -> Decimal:
    """Apply the requested offset to the fill before rounding to a price tick."""
    if not distance.is_finite() or distance <= 0:
        raise ValueError("Price distance must be positive")
    direction = SignalDirection(direction)
    with localcontext(_exact_context()):
        offset = distance if multiple is None else distance * multiple
        if offset <= 0:
            raise ValueError("Price distance must be positive")
        subtract = (direction == SignalDirection.LONG) == is_stop
        raw = entry - offset if subtract else entry + offset
        return round_to_tick(raw, tick_size, rounding=rounding)
