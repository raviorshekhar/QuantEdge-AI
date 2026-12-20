from decimal import Decimal, localcontext

import pytest

from quantedge.paper_trading.models import SignalDirection
from quantedge.risk.pricing import TickRounding, is_tick_aligned, round_to_tick, validate_price_geometry


@pytest.mark.parametrize("price,tick,lower,upper", [
    ("1.25", "0.25", "1.25", "1.25"),
    ("1.125", "0.25", "1", "1.25"),
    ("1.0499", "0.05", "1", "1.05"),
    ("2.0001", "0.05", "2", "2.05"),
    ("19.99", "2.5", "17.5", "20"),
    ("19", "3", "18", "21"),
    ("99.99999999999999999999999999999", "0.01", "99.99", "100"),
])
def test_exact_grid_independent_of_context(price, tick, lower, upper):
    p, step = Decimal(price), Decimal(tick)
    with localcontext() as context:
        context.prec = 2
        assert is_tick_aligned(p, step) == (Decimal(lower) == Decimal(upper))
        for mode, expected in [(TickRounding.UP, upper), (TickRounding.DOWN, lower)]:
            result = round_to_tick(p, step, rounding=mode)
            assert result == Decimal(expected)
            assert is_tick_aligned(result, step)
            assert round_to_tick(result, step, rounding=mode) == result
        assert context.prec == 2


@pytest.mark.parametrize("value", [Decimal("0"), Decimal("-1"), Decimal("NaN"),
                                   Decimal("Infinity"), 0.05, True, None])
def test_invalid_price_or_tick(value):
    with pytest.raises(ValueError):
        is_tick_aligned(Decimal("1"), value)
    with pytest.raises(ValueError):
        round_to_tick(value, Decimal("1"), rounding=TickRounding.UP)


def test_sub_tick_price_and_unknown_rounding():
    price, tick = Decimal("0.01"), Decimal("0.05")
    assert not is_tick_aligned(price, tick)
    assert round_to_tick(price, tick, rounding=TickRounding.UP) == tick
    with pytest.raises(ValueError, match="zero"):
        round_to_tick(price, tick, rounding=TickRounding.DOWN)
    with pytest.raises(ValueError):
        round_to_tick(price, tick, rounding="unknown")


@pytest.mark.parametrize("direction", list(SignalDirection))
def test_geometry_after_rounding(direction):
    entry, tick = Decimal("10"), Decimal("0.25")
    delta = tick if direction == SignalDirection.LONG else -tick
    levels = dict(entry=entry, tick_size=tick, direction=direction,
                  stop=entry - delta, target=entry + delta)
    validate_price_geometry(**levels)
    for change in ({"stop": entry}, {"target": entry}, {"stop": entry + delta},
                   {"direction": "unknown"}, {"target": entry + delta / 2}):
        with pytest.raises(ValueError):
            validate_price_geometry(**dict(levels, **change))
