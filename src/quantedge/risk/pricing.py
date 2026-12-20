"""Explicit tick-grid operations on positive Decimal prices."""

from decimal import Decimal, localcontext
from enum import StrEnum


class TickRounding(StrEnum):
    DOWN = "DOWN"
    UP = "UP"


def _validate(price: Decimal, tick_size: Decimal) -> None:
    for name, value in (("price", price), ("tick_size", tick_size)):
        if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
            raise ValueError(f"{name} must be a finite positive Decimal")


def round_to_tick(price: Decimal, tick_size: Decimal, *, rounding: TickRounding) -> Decimal:
    """Return a positive tick multiple. The caller chooses direction explicitly."""
    _validate(price, tick_size)
    rounding = TickRounding(rounding)
    # Work at the finest supplied scale, including room for an upward carry.
    # A quantize to the tick's exponent alone cannot enforce arbitrary multiples.
    with localcontext() as context:
        exponent = min(price.as_tuple().exponent, tick_size.as_tuple().exponent)
        context.prec = max(price.adjusted(), tick_size.adjusted()) - exponent + 2
        remainder = price % tick_size
        if not remainder:
            return price
        lower = price - remainder
        if rounding == TickRounding.UP:
            return lower + tick_size
        if not lower:
            raise ValueError("Rounding would produce a zero price")
        return lower


def is_tick_aligned(price: Decimal, tick_size: Decimal) -> bool:
    """Validate an observed price without changing the observation."""
    return price == round_to_tick(price, tick_size, rounding=TickRounding.UP)


def validate_price_geometry(
    *, entry: Decimal, stop: Decimal, target: Decimal, tick_size: Decimal, direction: str,
) -> None:
    """Check already rounded levels, including collapse onto the entry tick."""
    if not all(is_tick_aligned(p, tick_size) for p in (entry, stop, target)):
        raise ValueError("All levels must be tick-aligned")
    if direction == "LONG" and stop < entry < target:
        return
    if direction == "SHORT" and target < entry < stop:
        return
    raise ValueError("Invalid direction or price geometry")
