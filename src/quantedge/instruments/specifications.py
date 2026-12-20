"""Dated futures economics supplied independently of the current provider master."""

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from quantedge.instruments.models import Instrument, InstrumentType

IST = ZoneInfo("Asia/Kolkata")


class ContractSpecification(BaseModel):
    """Terms for [valid_from, valid_until) in IST, including expiry if covered.

    tick_size is in candle price units. point_value_per_unit is the currency
    value of one price point for one unit, not for one lot.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    instrument_id: str = Field(min_length=1)
    valid_from: date = Field(strict=True)
    valid_until: date = Field(strict=True)
    expiry_date: date = Field(strict=True)
    lot_size: int = Field(strict=True, gt=0)
    tick_size: Decimal = Field(gt=0, allow_inf_nan=False)
    point_value_per_unit: Decimal = Field(gt=0, allow_inf_nan=False)
    currency: str = Field(min_length=1)
    source_reference: str = Field(min_length=1)
    specification_version: str = Field(min_length=1)

    @field_validator("tick_size", "point_value_per_unit", mode="before")
    @classmethod
    def reject_inexact_input(cls, value):
        if isinstance(value, (float, bool)):
            raise ValueError("Use a Decimal, integer or decimal string")
        return value

    @model_validator(mode="after")
    def validate_dates(self):
        if self.valid_until <= self.valid_from:
            raise ValueError("Empty or reversed validity interval")
        if self.valid_until.toordinal() > self.expiry_date.toordinal() + 1:
            raise ValueError("Validity extends beyond contract expiry")
        return self

    def lots_for_quantity(self, quantity: int) -> int:
        """Validate a fixed unit quantity without resizing it."""
        if type(quantity) is not int or quantity <= 0 or quantity % self.lot_size:
            raise ValueError("Quantity must be a positive whole number of lots")
        return quantity // self.lot_size

    def validate_provider_terms(self, *, tick_size: Decimal, lot_size: int) -> None:
        """Compare a same-date provider snapshot after explicit unit conversion."""
        if not isinstance(tick_size, Decimal) or not tick_size.is_finite() or tick_size != self.tick_size:
            raise ValueError("Provider tick size differs from contract specification")
        if type(lot_size) is not int or lot_size != self.lot_size:
            raise ValueError("Provider lot size differs from contract specification")


class ContractSchedule(BaseModel):
    """One contract's history. Gaps are allowed but cannot be used for pricing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    instrument: Instrument
    specifications: tuple[ContractSpecification, ...] = Field(min_length=1)

    @field_validator("specifications")
    @classmethod
    def chronological(cls, values):
        return tuple(sorted(values, key=lambda spec: spec.valid_from))

    @model_validator(mode="after")
    def validate_history(self):
        instrument = self.instrument
        if instrument.instrument_type != InstrumentType.FUTURE:
            raise ValueError("Expected a futures contract")
        previous = None
        for spec in self.specifications:
            if (
                spec.instrument_id != instrument.instrument_id
                or spec.expiry_date != instrument.expiry_date
                or spec.currency != instrument.currency
            ):
                raise ValueError("Specification does not match the contract")
            if previous and previous.valid_until > spec.valid_from:
                raise ValueError("Overlapping contract specifications")
            previous = spec
        return self

    def resolve(self, at: datetime) -> ContractSpecification:
        if not isinstance(at, datetime) or at.utcoffset() is None:
            raise ValueError("Expected a timezone-aware timestamp")
        day = at.astimezone(IST).date()
        for spec in self.specifications:
            if spec.valid_from <= day < spec.valid_until:
                return spec
        raise ValueError(f"No contract specification for {self.instrument.instrument_id} on {day}")
