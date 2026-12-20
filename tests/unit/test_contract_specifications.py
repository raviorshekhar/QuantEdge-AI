"""Illustrative fixture values only. No historical contract terms are asserted."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from quantedge.instruments.models import Instrument
from quantedge.instruments.specifications import ContractSchedule, ContractSpecification


@pytest.fixture
def terms():
    return dict(
        instrument_id="test-contract", currency="INR", source_reference="fixture",
        specification_version="A", valid_from=date(2026, 11, 1),
        valid_until=date(2026, 11, 10), expiry_date=date(2026, 11, 24),
        tick_size="0.05", lot_size=10, point_value_per_unit=Decimal("2"),
    )


@pytest.fixture
def future(terms):
    return Instrument(
        instrument_id=terms["instrument_id"], exchange="NSE", instrument_type="FUTURE",
        symbol="NIFTY", name="test", underlying_id="test-index",
        expiry_date=terms["expiry_date"], status="EXPIRED",
    )


def test_dated_terms_ignore_present_status_and_round_trip(future, terms):
    first = ContractSpecification(**terms)
    second = ContractSpecification(**dict(
        terms, valid_from=first.valid_until, valid_until=first.expiry_date + timedelta(days=1),
        lot_size=20, tick_size="0.10", specification_version="B",
    ))
    history = ContractSchedule(instrument=future, specifications=[second, first])
    change = datetime.fromisoformat("2026-11-09T18:30:00+00:00")
    assert history.resolve(change - timedelta(microseconds=1)) == first
    assert history.resolve(change) == second
    assert history.resolve(datetime.fromisoformat("2026-11-10T00:00:00+05:30")) == second
    assert history.resolve(datetime.fromisoformat("2026-11-24T23:59:59+05:30")) == second
    with pytest.raises(ValueError, match="No contract"):
        history.resolve(datetime.fromisoformat("2026-11-25T00:00:00+05:30"))
    assert ContractSchedule.model_validate_json(history.model_dump_json()) == history
    assert first.lots_for_quantity(20) == 2
    assert second.lots_for_quantity(20) == 1
    assert future.tick_size is None and future.lot_size is None


@pytest.mark.parametrize("field,value", [
    ("tick_size", "0"), ("tick_size", "-1"), ("tick_size", "NaN"),
    ("tick_size", "Infinity"), ("tick_size", 0.05), ("tick_size", None),
    ("lot_size", True), ("lot_size", 0), ("lot_size", -1), ("lot_size", 1.5),
    ("point_value_per_unit", "0"), ("point_value_per_unit", "Infinity"),
    ("point_value_per_unit", True), ("source_reference", " "),
    ("specification_version", ""), ("currency", " "), ("instrument_id", ""),
    ("valid_until", date(2026, 11, 1)), ("valid_until", date(2026, 11, 26)),
    ("valid_from", date(2026, 11, 11)),
])
def test_invalid_terms(terms, field, value):
    terms[field] = value
    with pytest.raises(ValidationError):
        ContractSpecification(**terms)


def test_no_specification_defaults(terms):
    for key in terms:
        with pytest.raises(ValidationError):
            ContractSpecification(**{k: v for k, v in terms.items() if k != key})
    with pytest.raises(ValidationError):
        ContractSpecification(**terms).lot_size = 1


@pytest.mark.parametrize("change", [
    {"instrument_id": "another"}, {"currency": "other"}, {"expiry_date": date(2026, 11, 23)},
])
def test_mismatched_snapshot(terms, future, change):
    with pytest.raises(ValidationError, match="does not match"):
        ContractSchedule(instrument=future, specifications=[dict(terms, **change)])


def test_invalid_histories(terms, future):
    for specs in ([], [terms, terms], [terms, dict(terms, valid_from=date(2026, 11, 9))]):
        with pytest.raises(ValidationError):
            ContractSchedule(instrument=future, specifications=specs)
    index = Instrument(
        instrument_id="test-index", exchange="NSE", instrument_type="INDEX",
        symbol="NIFTY", name="test",
    )
    with pytest.raises(ValidationError, match="futures"):
        ContractSchedule(instrument=index, specifications=[terms])


def test_gap_never_uses_nearest_terms(terms, future):
    later = dict(terms, valid_from=date(2026, 11, 11), valid_until=date(2026, 11, 12))
    history = ContractSchedule(instrument=future, specifications=[terms, later])
    with pytest.raises(ValueError, match="timezone-aware"):
        history.resolve(datetime(2026, 11, 1))
    for day in (datetime(2026, 10, 30), datetime(2026, 11, 10), datetime(2026, 11, 12)):
        with pytest.raises(ValueError, match="No contract"):
            history.resolve(day.replace(tzinfo=timezone.utc))


@pytest.mark.parametrize("quantity", [0, -10, 9, 11, 10.0, True])
def test_invalid_fixed_quantity(terms, quantity):
    with pytest.raises(ValueError, match="whole"):
        ContractSpecification(**terms).lots_for_quantity(quantity)


def test_provider_units_are_checked_without_silent_conversion(terms):
    spec = ContractSpecification(**terms)
    spec.validate_provider_terms(tick_size=Decimal("0.050"), lot_size=10)
    with pytest.raises(ValueError, match="tick"):
        spec.validate_provider_terms(tick_size=Decimal("5"), lot_size=10)
    with pytest.raises(ValueError, match="lot"):
        spec.validate_provider_terms(tick_size=spec.tick_size, lot_size=20)
