"""Arithmetic-only fixture values. No exchange or broker terms asserted."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D, localcontext

import pytest

from quantedge.instruments.specifications import ContractSpecification
from quantedge.risk.sizing import MarginRequirement, SizingDecision, SizingPolicy, size_position

NOW = datetime(2026, 11, 2, 5, tzinfo=timezone.utc)
DAY = timedelta(days=1)
SPEC = ContractSpecification(
    instrument_id="fixture", currency="INR", expiry_date=date(2026, 11, 10),
    valid_from=NOW.date(), valid_until=(NOW + DAY).date(), tick_size="0.25",
    lot_size=10, point_value_per_unit="2", source_reference="test", specification_version="test",
)


def margin(**changes):
    return MarginRequirement(**{
        "instrument_id": SPEC.instrument_id, "currency": "INR",
        "valid_from": NOW, "valid_until": NOW + DAY, "known_at": NOW,
        "margin_per_lot": D(100), "source_reference": "fixture", "version": "test",
        **changes,
    })


def policy(**inputs):
    return SizingPolicy(**{"margins": [margin()], "reserve": D(10), **inputs})


def size(p, **inputs):
    return size_position(**{
        "policy": p, "at": NOW, "specification": SPEC, "equity": D(510),
        "risk_per_unit": D(2), "estimate_costs": lambda q: min(D(q)/2, D(12)),
        **inputs,
    })


@pytest.mark.parametrize("budget,quantity", [(24, 0), (25, 10), (49, 10), (50, 20),
                                             (71, 20), (72, 30), (92, 40), (200, 40)])
def test_nonlinear_costs_and_exact_limits(budget, quantity):
    result = size(policy(risk_budget=D(budget)))
    assert result.quantity == quantity
    assert result.margin == quantity * 10
    assert result.estimated_costs == min(D(quantity)/2, D(12))
    assert result.reason == (None if quantity else "RISK_BUDGET_EXCEEDED")


@pytest.mark.parametrize("equity,quantity", [(0, 0), (-100, 0), (250, 10), (500, 20)])
def test_fraction_uses_current_equity(equity, quantity):
    result = size(policy(risk_fraction=D("0.1")), equity=D(equity))
    assert result.quantity == quantity
    assert result.risk_budget == max(0, equity) / 10
    if equity <= 0:
        assert result.reason == "INSUFFICIENT_CAPITAL"


@pytest.mark.parametrize("quantity,reason", [
    (9, "INVALID_QUANTITY"), (60, "INSUFFICIENT_MARGIN"),
    (50, "INSUFFICIENT_CAPITAL"), (20, "RISK_BUDGET_EXCEEDED"), (10, None),
])
def test_fixed_never_reduced(quantity, reason):
    result = size(policy(fixed_quantity=quantity, risk_budget=D(25)))
    assert result.reason == reason
    assert result.quantity == (0 if reason else quantity)


def test_daily_cap_and_exact_capital():
    result = size(policy(fixed_quantity=10), equity=D(115), remaining_daily_budget=D(25))
    assert result.quantity == 10
    assert size(policy(fixed_quantity=10), remaining_daily_budget=D(24)).reason == "DAILY_RISK_LIMIT"
    assert size(policy(risk_budget=D(100)), remaining_daily_budget=D(50)).quantity == 20
    assert size(policy(fixed_quantity=10), risk_per_unit=D(60)).reason == "INSUFFICIENT_CAPITAL"


@pytest.mark.parametrize("inputs", [
    {}, {"risk_fraction": D("1.1")}, {"risk_fraction": D(-1)},
    {"risk_fraction": D(1), "risk_budget": D(1)}, {"fixed_quantity": True},
    {"fixed_quantity": 10, "margins": []}, {"fixed_quantity": 10, "reserve": D(-1)},
    {"fixed_quantity": 10, "margins": [margin(), margin()]},
])
def test_invalid_policy(inputs):
    with pytest.raises(ValueError):
        policy(**inputs)


@pytest.mark.parametrize("changes", [
    {"instrument_id": "other"}, {"currency": "other"},
    {"known_at": NOW + timedelta(seconds=1)},
    {"valid_until": NOW, "valid_from": NOW - DAY, "known_at": NOW - DAY},
])
def test_unavailable_margin(changes):
    with pytest.raises(ValueError, match="No applicable"):
        size(policy(fixed_quantity=10, margins=[margin(**changes)]))


def test_effective_boundary_without_overlap():
    boundary = NOW + timedelta(minutes=1)
    p = policy(fixed_quantity=10, margins=[
        margin(valid_until=boundary),
        margin(valid_from=boundary, margin_per_lot=D(120)),
    ])
    assert size(p).margin == 100
    assert size(p, at=boundary).margin == 120
    with pytest.raises(ValueError, match="aware"):
        size(p, at=NOW.replace(tzinfo=None))
    with pytest.raises(ValueError, match="Contract"):
        size(p, at=NOW + DAY)


@pytest.mark.parametrize("value", [D(-1), D("NaN"), D("Infinity"), 0.2])
def test_invalid_friction(value):
    with pytest.raises(ValueError):
        size(policy(fixed_quantity=10), estimate_costs=lambda q: value)


def test_replay_and_reconciliation():
    p = policy(risk_budget=D(72))
    result = size(p)
    with localcontext() as ctx:
        ctx.prec = 2
        assert size(p) == result
    assert SizingDecision.model_validate_json(result.model_dump_json()) == result
    for key, value in [("margin", D(1)), ("quantity", 11), ("risk_budget", D(1))]:
        with pytest.raises(ValueError):
            SizingDecision.model_validate({**result.model_dump(), key: value})
