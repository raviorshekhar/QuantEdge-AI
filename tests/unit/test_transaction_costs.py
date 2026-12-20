"""Synthetic arithmetic cases, unrelated to broker tariffs or historical prices."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D, localcontext

import pytest
from pydantic import ValidationError

from quantedge.backtesting.costs import CostBreakdown, CostPeriod, CostRule, CostSchedule


AT = datetime(2026, 1, 1, tzinfo=timezone.utc)


def rule(**changes):
    return CostRule(**{
        "name": "brokerage", "side": "BOTH", "basis": "FLAT", "value": D("1"),
        "quantum": D("0.01"), "rounding": "HALF_UP", **changes,
    })


def period(**changes):
    return CostPeriod(**{
        "schedule_id": "fixture", "source_reference": "synthetic", "version": "A",
        "valid_from": date(2026, 1, 1), "valid_until": date(2026, 1, 2),
        "rules": (rule(),), "currency": "INR", **changes,
    })


def assess(*rules, side="BUY", turnover=D("100")):
    schedule = CostSchedule(periods=[period(rules=rules)])
    return schedule.calculate(at=AT, side=side, turnover=turnover)


@pytest.mark.parametrize("side,total,last", [("BUY", "4.40", "buy_levy"), ("SELL", "5.40", "sell_levy")])
def test_assessment_components_and_side(side, total, last):
    result = assess(
        rule(basis="TURNOVER", value=D("0.10"), cap=D("3")),
        rule(name="exchange", value=D("0.995")),
        rule(name="tax", value=D("0.10"), basis="COMPONENTS", components=["brokerage", "exchange"]),
        rule(name="buy_levy", side="BUY", value=D("0")),
        rule(name="sell_levy", side="SELL", value=D("1")), side=side,
    )
    assert result.total == D(total)
    assert result.lines[0].raw_amount == D("10")
    assert result.lines[2].base == D("4")
    assert result.lines[-1].name == last
    assert result.period.version == "A"
    assert CostBreakdown.model_validate_json(result.model_dump_json()) == result
    with pytest.raises(ValidationError):
        result.lines[0].amount = D("0")
    with pytest.raises(ValidationError):
        CostBreakdown.model_validate(dict(result.model_dump(), total=D("0")))


@pytest.mark.parametrize("rate,expected", [("0", 2), ("0.02", 2), ("0.03", 3), ("1", 4)])
def test_bounded_turnover(rate, expected):
    result = assess(rule(basis="TURNOVER", minimum=D(2), cap=D(4), value=D(rate)))
    assert result.total == expected


@pytest.mark.parametrize("mode,expected", [
    ("HALF_UP", "1.05"), ("HALF_EVEN", "1"), ("UP", "1.05"), ("DOWN", "1"),
])
def test_quantum_rounding_deterministic(mode, expected):
    charge = rule(value=D("1.025"), quantum=D("0.05"), rounding=mode)
    result = assess(charge)
    assert result.total == D(expected)
    with localcontext() as context:
        context.prec = 2
        assert assess(charge).model_dump_json() == result.model_dump_json()


def test_boundary_and_no_fallback():
    transition = datetime.fromisoformat("2026-01-01T18:30:00+00:00")
    first = period()
    second = period(version="B", valid_from=date(2026, 1, 2), valid_until=date(2026, 1, 3))
    schedule = CostSchedule(periods=[second, first])
    assert schedule.resolve(transition - timedelta(microseconds=1)) == first
    assert schedule.resolve(transition) == second
    assert CostSchedule.model_validate_json(schedule.model_dump_json()) == schedule
    for bad in (transition + timedelta(days=1), AT - timedelta(days=1), AT.replace(tzinfo=None)):
        with pytest.raises(ValueError):
            schedule.resolve(bad)


@pytest.mark.parametrize("changes", [
    {"minimum": D(2), "cap": D(1)}, {"cap": D("0.005")}, {"name": " "},
    {"basis": "COMPONENTS"}, {"components": ["brokerage"]},
    {"side": "SHORT"}, {"value": D("-1")}, {"value": 0.1}, {"value": D("NaN")},
    {"quantum": D(0)}, {"rounding": "unknown"}, {"scope": "DAILY"},
])
def test_reject_invalid_rules(changes):
    with pytest.raises(ValidationError):
        rule(**changes)


def test_invalid_coverage():
    for rules in (
        [], [rule(), rule()], [rule(side="SELL")],
        [rule(side="BUY"), rule(name="tax", basis="COMPONENTS", components=["brokerage"])],
        [rule(name="tax", basis="COMPONENTS", components=["brokerage"]), rule()],
    ):
        with pytest.raises(ValidationError):
            period(rules=rules)
    with pytest.raises(ValidationError):
        period(valid_until=date(2026, 1, 1))
    with pytest.raises(ValidationError, match="Overlapping"):
        CostSchedule(periods=[period(), period()])
    with pytest.raises(ValidationError, match="currencies"):
        CostSchedule(periods=[period(), period(currency="other")])


@pytest.mark.parametrize("turnover", [D("-1"), D("0"), D("Infinity"), D("NaN"), 1.5])
def test_invalid_turnover(turnover):
    with pytest.raises(ValueError):
        assess(rule(), turnover=turnover)
