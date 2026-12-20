"""Effective-dated, per-executed-order costs. All rates are supplied fractions."""

from datetime import date, datetime, timezone
from decimal import Context, Decimal, Inexact, ROUND_HALF_EVEN, localcontext
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

IST = ZoneInfo("Asia/Kolkata")
Side = Literal["BUY", "SELL"]
Amount = Annotated[Decimal, Field(strict=True, ge=0, allow_inf_nan=False)]
Positive = Annotated[Decimal, Field(strict=True, gt=0, allow_inf_nan=False)]
Label = Annotated[str, Field(min_length=1)]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class CostRule(_Frozen):
    name: Label
    side: Literal["BUY", "SELL", "BOTH"]
    basis: Literal["FLAT", "TURNOVER", "COMPONENTS"]
    value: Amount
    quantum: Positive
    rounding: Literal["HALF_UP", "HALF_EVEN", "UP", "DOWN"]
    minimum: Amount | None = None
    cap: Amount | None = None
    components: tuple[Label, ...] = ()

    @model_validator(mode="after")
    def validate_terms(self):
        if (self.basis == "COMPONENTS") != bool(self.components):
            raise ValueError("Only component charges require a named base")
        if len(set(self.components)) != len(self.components):
            raise ValueError("Duplicate base component")
        if self.minimum is not None and self.cap is not None and self.minimum > self.cap:
            raise ValueError("Minimum exceeds cap")
        with localcontext(Context(prec=64)):
            for bound in (self.minimum, self.cap):
                if bound is not None and bound % self.quantum:
                    raise ValueError("Charge bounds must be quantum-aligned")
        return self


class CostPeriod(_Frozen):
    schedule_id: Label
    version: Label
    source_reference: Label
    valid_from: date = Field(strict=True)
    valid_until: date = Field(strict=True)
    currency: Label
    rules: tuple[CostRule, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_period(self):
        if self.valid_until <= self.valid_from:
            raise ValueError("Empty or reversed cost period")
        for side in ("BUY", "SELL"):
            known = set()
            for rule in self.rules:
                if rule.side not in ("BOTH", side):
                    continue
                if rule.name in known:
                    raise ValueError(f"Duplicate charge on {side}")
                if not known.issuperset(rule.components):
                    raise ValueError(f"Base must precede charge on {side}")
                known.add(rule.name)
            if not known:
                raise ValueError(f"Missing explicit cost coverage on {side}")
        return self


class CostLine(_Frozen):
    name: Label
    base: Amount | None
    raw_amount: Amount
    amount: Amount


def _assess(period: CostPeriod, side: Side, turnover: Decimal):
    """Apply bounds before rounding. Dependent charges use assessed amounts."""
    with localcontext(Context(prec=64, rounding=ROUND_HALF_EVEN)) as ctx:
        ctx.traps[Inexact] = True
        amounts = {}
        lines = []
        for rule in period.rules:
            if rule.side not in (side, "BOTH"):
                continue
            base = None
            if rule.basis == "COMPONENTS":
                base = sum((amounts[k] for k in rule.components), Decimal(0))
            elif rule.basis == "TURNOVER":
                base = turnover
            raw = rule.value if base is None else base * rule.value
            value = raw
            if rule.minimum is not None:
                value = max(value, rule.minimum)
            if rule.cap is not None:
                value = min(value, rule.cap)
            # Round on arbitrary currency grids without an intermediate division.
            units, remainder = divmod(value, rule.quantum)
            twice = remainder * 2
            if (
                (rule.rounding == "UP" and remainder)
                or (rule.rounding == "HALF_UP" and twice >= rule.quantum)
                or (rule.rounding == "HALF_EVEN" and
                    (twice > rule.quantum or (twice == rule.quantum and units % 2)))
            ):
                units += 1
            amount = units * rule.quantum
            amounts[rule.name] = amount
            lines.append(CostLine(name=rule.name, base=base, raw_amount=raw, amount=amount))
        return tuple(lines), sum(amounts.values(), Decimal(0))


def _utc(at: datetime) -> datetime:
    if not isinstance(at, datetime) or at.utcoffset() is None:
        raise ValueError("Cost assessment requires an aware timestamp")
    return at.astimezone(timezone.utc)


class CostBreakdown(_Frozen):
    at: datetime
    side: Side
    turnover: Positive
    period: CostPeriod
    lines: tuple[CostLine, ...]
    total: Amount

    @model_validator(mode="after")
    def reconcile(self):
        day = _utc(self.at).astimezone(IST).date()
        if not self.period.valid_from <= day < self.period.valid_until:
            raise ValueError("Cost period does not cover execution")
        if (self.lines, self.total) != _assess(self.period, self.side, self.turnover):
            raise ValueError("Costs do not reconcile")
        return self


class CostSchedule(_Frozen):
    """One explicit tariff history for a single account, currency and product."""

    periods: tuple[CostPeriod, ...] = Field(min_length=1)

    @field_validator("periods")
    @classmethod
    def validate_periods(cls, periods):
        ordered = tuple(sorted(periods, key=lambda p: p.valid_from))
        if len({p.currency for p in ordered}) != 1:
            raise ValueError("Mixed currencies in cost schedule")
        for earlier, later in zip(ordered, ordered[1:]):
            if earlier.valid_until > later.valid_from:
                raise ValueError("Overlapping cost periods")
        return ordered

    def resolve(self, at: datetime) -> CostPeriod:
        day = _utc(at).astimezone(IST).date()
        for period in self.periods:
            if period.valid_from <= day < period.valid_until:
                return period
        raise ValueError(f"No cost period for {day}")

    def calculate(self, *, at: datetime, side: Side, turnover: Decimal) -> CostBreakdown:
        if side not in ("BUY", "SELL"):
            raise ValueError("Invalid execution side")
        if not isinstance(turnover, Decimal) or not turnover.is_finite() or turnover <= 0:
            raise ValueError("Turnover must be a finite positive Decimal")
        period = self.resolve(at)
        lines, total = _assess(period, side, turnover)
        return CostBreakdown(
            at=_utc(at), side=side, turnover=turnover, period=period, lines=lines, total=total,
        )
