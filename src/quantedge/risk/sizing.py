"""Pre-entry checks for one flat account, one contract and one currency."""

from collections.abc import Callable
from datetime import datetime, timezone
from decimal import Context, Decimal, Inexact, localcontext
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from quantedge.instruments.specifications import ContractSpecification, IST

Money = Annotated[Decimal, Field(strict=True, ge=0, allow_inf_nan=False)]


class MarginRequirement(BaseModel):
    """Verified per-lot collateral effective over [valid_from, valid_until)."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    instrument_id: str = Field(min_length=1)
    currency: str = Field(min_length=1)
    source_reference: str = Field(min_length=1)
    version: str = Field(min_length=1)
    valid_from: AwareDatetime
    valid_until: AwareDatetime
    known_at: AwareDatetime
    margin_per_lot: Money = Field(gt=0)

    @field_validator("valid_from", "valid_until", "known_at")
    @classmethod
    def normalize(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def check_interval(self):
        if self.valid_from >= self.valid_until or self.known_at >= self.valid_until:
            raise ValueError("Unusable margin validity interval")
        return self


class SizingPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    margins: tuple[MarginRequirement, ...] = Field(min_length=1)
    reserve: Money
    fixed_quantity: int | None = Field(default=None, strict=True, gt=0)
    risk_budget: Money | None = None
    risk_fraction: Money | None = Field(default=None, le=1)

    @model_validator(mode="after")
    def validate_policy(self):
        if self.risk_budget is not None and self.risk_fraction is not None:
            raise ValueError("Choose one risk budget basis")
        if self.fixed_quantity is None and self.risk_budget is None and self.risk_fraction is None:
            raise ValueError("Provide a fixed quantity or a risk budget")
        ends = {}
        for margin in sorted(self.margins, key=lambda m: m.valid_from):
            previous = ends.get(margin.instrument_id)
            if previous is not None and margin.valid_from < previous:
                raise ValueError("Overlapping margin requirements")
            ends[margin.instrument_id] = margin.valid_until
        return self

    def resolve(self, specification: ContractSpecification, at: datetime) -> MarginRequirement:
        if at.utcoffset() is None:
            raise ValueError("Sizing requires an aware decision timestamp")
        day = at.astimezone(IST).date()
        if not specification.valid_from <= day < specification.valid_until:
            raise ValueError("Contract terms unavailable at decision time")
        for margin in self.margins:
            if (
                margin.instrument_id == specification.instrument_id
                and margin.currency == specification.currency
                and margin.valid_from <= at < margin.valid_until
                and margin.known_at <= at
            ):
                return margin
        raise ValueError("No applicable margin known at decision time")


class SizingDecision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    lot_size: int = Field(strict=True, gt=0)
    quantity: int = Field(strict=True, ge=0)
    margin: Money
    risk_budget: Money | None
    estimated_costs: Money
    reason: str | None
    requirement: MarginRequirement
    at: AwareDatetime
    equity: Decimal = Field(strict=True, allow_inf_nan=False)
    reserve: Money
    risk_per_unit: Money = Field(gt=0)
    remaining_daily_budget: Money | None

    @model_validator(mode="after")
    def check_decision(self):
        if not self.requirement.valid_from <= self.at < self.requirement.valid_until or self.at < self.requirement.known_at:
            raise ValueError("Margin not effective at decision time")
        if self.reason is None:
            if not self.quantity or not self.margin:
                raise ValueError("Approved sizing requires quantity and margin")
            with localcontext(Context(prec=64)) as context:
                context.traps[Inexact] = True
                lots, remainder = divmod(self.quantity, self.lot_size)
                if remainder or self.margin != lots * self.requirement.margin_per_lot:
                    raise ValueError("Inconsistent margin or lot size")
                loss = self.quantity * self.risk_per_unit + self.estimated_costs
                if max(loss, self.margin + self.estimated_costs) > self.equity - self.reserve:
                    raise ValueError("Insufficient capital")
                for budget in (self.risk_budget, self.remaining_daily_budget):
                    if budget is not None and loss > budget:
                        raise ValueError("Exceeded risk allowance")
        elif self.quantity or self.margin or self.estimated_costs:
            raise ValueError("Rejected sizing cannot reserve funds")
        return self


def _finite(value: Decimal) -> bool:
    return isinstance(value, Decimal) and value.is_finite()


def size_position(
    *,
    policy: SizingPolicy,
    specification: ContractSpecification,
    at: datetime,
    equity: Decimal,
    risk_per_unit: Decimal,
    estimate_costs: Callable[[int], Decimal],
    remaining_daily_budget: Decimal | None = None,
) -> SizingDecision:
    """Size from pre-entry evidence only. Friction must be monotone in units."""
    requirement = policy.resolve(specification, at)
    if not _finite(equity) or not _finite(risk_per_unit) or risk_per_unit <= 0:
        raise ValueError("Supply finite equity and positive unit risk as Decimals")
    if remaining_daily_budget is not None and (
        not _finite(remaining_daily_budget) or remaining_daily_budget < 0
    ):
        raise ValueError("Invalid remaining daily risk budget")

    with localcontext(Context(prec=64)) as context:
        context.traps[Inexact] = True
        budget = policy.risk_budget
        if policy.risk_fraction is not None:
            budget = max(equity, Decimal(0)) * policy.risk_fraction
        available = equity - policy.reserve
        lot = specification.lot_size

        def decision(reason=None, units=0, margin=Decimal(0), costs=Decimal(0)):
            return SizingDecision(
                quantity=units, lot_size=lot, margin=margin, estimated_costs=costs, reason=reason,
                requirement=requirement, at=at.astimezone(timezone.utc), equity=equity,
                reserve=policy.reserve, risk_budget=budget, risk_per_unit=risk_per_unit,
                remaining_daily_budget=remaining_daily_budget,
            )

        def evaluate(lots: int) -> SizingDecision:
            units = lots * lot
            collateral = lots * requirement.margin_per_lot
            if available <= 0:
                return decision("INSUFFICIENT_CAPITAL")
            if collateral > available:
                return decision("INSUFFICIENT_MARGIN")
            costs = estimate_costs(units)
            if not _finite(costs) or costs < 0:
                raise ValueError("Estimated friction must be a finite nonnegative Decimal")
            loss = units * risk_per_unit + costs
            if loss > available or collateral + costs > available:
                return decision("INSUFFICIENT_CAPITAL")
            if budget is not None and loss > budget:
                return decision("RISK_BUDGET_EXCEEDED")
            if remaining_daily_budget is not None and loss > remaining_daily_budget:
                return decision("DAILY_RISK_LIMIT")
            return decision(None, units, collateral, costs)

        if policy.fixed_quantity is not None:
            lots, remainder = divmod(policy.fixed_quantity, lot)
            if remainder:
                return decision("INVALID_QUANTITY")
            return evaluate(lots)

        best = evaluate(1)
        if best.reason:
            return best
        low, high = 2, int(available // requirement.margin_per_lot)
        while low <= high:
            middle = (low + high) // 2
            candidate = evaluate(middle)
            if candidate.reason:
                high = middle - 1
            else:
                low = middle + 1
                best = candidate
        return best
