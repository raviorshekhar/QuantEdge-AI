"""Immutable risk evidence for a signal and its simulated fill."""

from datetime import timezone
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, computed_field, field_validator,
    model_validator,
)

from quantedge.instruments.specifications import ContractSpecification, IST
from quantedge.paper_trading.models import TradeSignal
from quantedge.risk import calculations as calc
from quantedge.risk.pricing import TickRounding, is_tick_aligned, validate_price_geometry

PositiveDecimal = Annotated[Decimal, Field(strict=True, gt=0, allow_inf_nan=False)]
CostEstimate = Annotated[Decimal, Field(strict=True, ge=0, allow_inf_nan=False)]


class StopBasis(StrEnum):
    PLANNED_PRICE = "PLANNED_PRICE"
    PLANNED_DISTANCE = "PLANNED_DISTANCE"
    EXPLICIT_DISTANCE = "EXPLICIT_DISTANCE"


class TargetBasis(StrEnum):
    PLANNED_PRICE = "PLANNED_PRICE"
    PLANNED_DISTANCE = "PLANNED_DISTANCE"
    FILLED_R = "FILLED_R"


class RiskGeometry(BaseModel):
    """Select both anchors before execution. Rounding applies only to derived prices."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    stop_basis: StopBasis
    target_basis: TargetBasis
    stop_distance: PositiveDecimal | None = None
    reward_multiple: PositiveDecimal | None = None
    stop_rounding: TickRounding | None = None
    target_rounding: TickRounding | None = None

    @model_validator(mode="after")
    def validate_policy(self):
        if (self.stop_basis == StopBasis.EXPLICIT_DISTANCE) != (self.stop_distance is not None):
            raise ValueError("Only EXPLICIT_DISTANCE requires a stop distance")
        if (self.target_basis == TargetBasis.FILLED_R) != (self.reward_multiple is not None):
            raise ValueError("Only FILLED_R requires a reward multiple")
        if (self.stop_basis != StopBasis.PLANNED_PRICE) != (self.stop_rounding is not None):
            raise ValueError("Specify stop rounding exactly when deriving a stop")
        if (self.target_basis != TargetBasis.PLANNED_PRICE) != (self.target_rounding is not None):
            raise ValueError("Specify target rounding exactly when deriving a target")
        return self


class PlannedRisk(BaseModel):
    """Bind the approved quantity and assumed geometry to pre-fill evidence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    signal: TradeSignal
    specification: ContractSpecification
    quantity: int = Field(strict=True, gt=0)
    geometry: RiskGeometry
    estimated_stop_costs: CostEstimate | None = None

    @model_validator(mode="after")
    def validate_plan(self):
        spec, signal = self.specification, self.signal
        if spec.instrument_id != signal.instrument_id:
            raise ValueError("Signal and contract do not match")
        day = signal.generated_at.astimezone(IST).date()
        if not spec.valid_from <= day < spec.valid_until:
            raise ValueError("Contract terms unavailable at signal generation")
        spec.lots_for_quantity(self.quantity)
        validate_price_geometry(
            entry=signal.suggested_entry, stop=signal.suggested_stop_loss,
            target=signal.suggested_target, tick_size=spec.tick_size,
            direction=signal.direction,
        )
        if self.price_risk_amount <= 0:
            raise ValueError("Planned risk must be positive")
        return self

    @computed_field
    @property
    def price_risk_points(self) -> Decimal:
        return calc.difference(
            self.signal.suggested_entry, self.signal.suggested_stop_loss,
        ).copy_abs()

    @computed_field
    @property
    def price_risk_amount(self) -> Decimal:
        return calc.price_risk(
            self.price_risk_points, self.quantity, self.specification.point_value_per_unit,
        )

    @computed_field
    @property
    def estimated_loss_at_stop(self) -> Decimal | None:
        return calc.estimated_loss(self.price_risk_amount, self.estimated_stop_costs)


class TradeRiskSnapshot(BaseModel):
    """Initial exposure at a supplied execution price. A gap can exceed this loss estimate."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    plan: PlannedRisk
    filled_at: AwareDatetime
    actual_entry: PositiveDecimal
    estimated_stop_costs: CostEstimate | None = None

    @field_validator("filled_at")
    @classmethod
    def normalize_time(cls, value):
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_fill(self):
        spec, signal = self.plan.specification, self.plan.signal
        if not signal.generated_at <= self.filled_at < signal.expires_at:
            raise ValueError("Fill outside signal validity")
        day = self.filled_at.astimezone(IST).date()
        if day != signal.generated_at.astimezone(IST).date():
            raise ValueError("Fill crosses IST trading date")
        if not is_tick_aligned(self.actual_entry, spec.tick_size):
            raise ValueError("Actual fill must be tick-aligned")
        validate_price_geometry(
            entry=self.actual_entry, stop=self.effective_stop, target=self.effective_target,
            tick_size=spec.tick_size, direction=signal.direction,
        )
        if self.filled_risk_amount <= 0:
            raise ValueError("Filled risk must be positive")
        return self

    @computed_field
    @property
    def effective_stop(self) -> Decimal:
        policy, signal = self.plan.geometry, self.plan.signal
        if policy.stop_basis == StopBasis.PLANNED_PRICE:
            return signal.suggested_stop_loss
        distance = (
            policy.stop_distance if policy.stop_distance is not None
            else self.plan.price_risk_points
        )
        return calc.relative_level(
            self.actual_entry, distance, direction=signal.direction, is_stop=True,
            tick_size=self.plan.specification.tick_size, rounding=policy.stop_rounding,
        )

    @computed_field
    @property
    def filled_risk_points(self) -> Decimal:
        return calc.difference(self.actual_entry, self.effective_stop).copy_abs()

    @computed_field
    @property
    def effective_target(self) -> Decimal:
        policy, signal = self.plan.geometry, self.plan.signal
        if policy.target_basis == TargetBasis.PLANNED_PRICE:
            return signal.suggested_target
        if policy.target_basis == TargetBasis.FILLED_R:
            distance = self.filled_risk_points
        else:
            distance = calc.difference(signal.suggested_target, signal.suggested_entry).copy_abs()
        return calc.relative_level(
            self.actual_entry, distance, direction=signal.direction, is_stop=False,
            tick_size=self.plan.specification.tick_size, rounding=policy.target_rounding,
            multiple=policy.reward_multiple,
        )

    @computed_field
    @property
    def effective_reward_multiple(self) -> Decimal:
        reward = calc.difference(self.effective_target, self.actual_entry).copy_abs()
        return calc.ratio(reward, self.filled_risk_points)

    @computed_field
    @property
    def filled_risk_amount(self) -> Decimal:
        return calc.price_risk(
            self.filled_risk_points, self.plan.quantity, self.plan.specification.point_value_per_unit,
        )

    @computed_field
    @property
    def risk_deviation_amount(self) -> Decimal:
        return calc.difference(self.filled_risk_amount, self.plan.price_risk_amount)

    @computed_field
    @property
    def absolute_risk_deviation(self) -> Decimal:
        return self.risk_deviation_amount.copy_abs()

    @computed_field
    @property
    def risk_deviation_pct(self) -> Decimal:
        return calc.ratio(self.risk_deviation_amount, self.plan.price_risk_amount, percent=True)

    @computed_field
    @property
    def estimated_loss_at_stop(self) -> Decimal | None:
        return calc.estimated_loss(self.filled_risk_amount, self.estimated_stop_costs)
