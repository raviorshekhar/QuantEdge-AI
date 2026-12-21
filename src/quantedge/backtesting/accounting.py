"""Opt-in single-contract economics. Sizing never receives the entry bar."""

from datetime import datetime
from decimal import Context, Decimal, localcontext
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, model_validator

from quantedge.backtesting.costs import CostBreakdown, CostSchedule
from quantedge.instruments.specifications import ContractSchedule, IST
from quantedge.paper_trading.models import SignalDirection, TradeSignal
from quantedge.risk.calculations import _exact_context, ratio, relative_level
from quantedge.risk.models import PlannedRisk, RiskGeometry, StopBasis, TradeRiskSnapshot
from quantedge.risk.pricing import TickRounding, is_tick_aligned, round_to_tick, validate_price_geometry
from quantedge.risk.sizing import SizingDecision, SizingPolicy, size_position


class Economics(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contracts: ContractSchedule
    costs: CostSchedule
    sizing: SizingPolicy
    geometry: RiskGeometry
    execution_rounding: Literal["ADVERSE"]
    daily_planned_risk_cap: Decimal | None = Field(default=None, strict=True, ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def check_currency(self):
        if self.contracts.instrument.currency != self.costs.periods[0].currency:
            raise ValueError("Contract and fee currencies differ")
        return self


def side_for(direction: SignalDirection, entry: bool) -> Literal["BUY", "SELL"]:
    return "BUY" if (direction == SignalDirection.LONG) == entry else "SELL"


def entry_within_levels(signal: TradeSignal, reference: Decimal, fill: Decimal) -> bool:
    """Adverse slippage must never restore a setup already invalid at the open."""
    low, high = sorted((signal.suggested_stop_loss, signal.suggested_target))
    return low < reference < high and low < fill < high


def execution_price(reference, direction, entry, bps, tick):
    """Actual fill includes adverse slippage and tick rounding exactly once."""
    buy = side_for(direction, entry) == "BUY"
    with localcontext(_exact_context()):
        adjustment = bps / Decimal("10000")
        raw = reference * (1 + adjustment if buy else 1 - adjustment)
        return round_to_tick(raw, tick, rounding=TickRounding.UP if buy else TickRounding.DOWN)


def _fees(terms, at, direction, entry, price, exposure):
    return terms.costs.calculate(
        at=at, side=side_for(direction, entry), turnover=price * exposure,
    )


def plan_entry(
    terms: Economics, signal: TradeSignal, at: datetime, equity: Decimal,
    bps: Decimal, remaining: Decimal | None,
) -> tuple[SizingDecision, PlannedRisk | None]:
    """Estimate from the proposed entry and stop, never the observed fill."""
    spec = terms.contracts.resolve(at)
    if signal.instrument_id != spec.instrument_id:
        raise ValueError("Instrument mismatch during sizing")
    tick = spec.tick_size
    price, stop = signal.suggested_entry, signal.suggested_stop_loss
    direction = signal.direction
    validate_price_geometry(entry=price, stop=stop, target=signal.suggested_target,
                            tick_size=tick, direction=direction)
    with localcontext(_exact_context()):
        entry_est = execution_price(price, direction, True, bps, tick)
        unit_value = spec.point_value_per_unit
        distance = abs(price - stop)
        if terms.geometry.stop_basis != StopBasis.PLANNED_PRICE:
            stop = relative_level(
                entry_est, terms.geometry.stop_distance or distance,
                direction=direction, is_stop=True, tick_size=tick,
                rounding=terms.geometry.stop_rounding,
            )
            # Fund the larger of the proposal and the pre-fill effective distance.
            distance = max(distance, abs(entry_est - stop))
        stop_est = execution_price(stop, direction, False, bps, tick)

        def estimate(units):
            exposure = units * unit_value
            opening = _fees(terms, at, direction, True, entry_est, exposure)
            closing = _fees(terms, at, direction, False, stop_est, exposure)
            friction = (abs(entry_est - price) + abs(stop_est - stop)) * exposure
            return opening.total + closing.total + friction

        decision = size_position(
            policy=terms.sizing, specification=spec, at=at, equity=equity,
            risk_per_unit=distance * unit_value, estimate_costs=estimate,
            remaining_daily_budget=remaining,
        )
        if decision.reason:
            return decision, None
        return decision, PlannedRisk(
            signal=signal, specification=spec, quantity=decision.quantity,
            geometry=terms.geometry, estimated_stop_costs=decision.estimated_costs,
        )


class InvalidGeometry(ValueError):
    """An attempted fill collapses or inverts the effective price levels."""


def risk_at_fill(terms, plan, at, fill, bps):
    """Re-estimate the stop scenario without double counting entry slippage."""
    try:
        risk = TradeRiskSnapshot(plan=plan, filled_at=at, actual_entry=fill)
    except ValueError as exc:
        raise InvalidGeometry(str(exc)) from exc
    direction = plan.signal.direction
    with localcontext(_exact_context()):
        exposure = plan.quantity * plan.specification.point_value_per_unit
        stop = execution_price(risk.effective_stop, direction, False, bps, plan.specification.tick_size)
        opening = _fees(terms, at, direction, True, fill, exposure)
        closing = _fees(terms, at, direction, False, stop, exposure)
        estimate = opening.total + closing.total + abs(stop - risk.effective_stop) * exposure
        return TradeRiskSnapshot(
            plan=plan, filled_at=at, actual_entry=fill, estimated_stop_costs=estimate,
        )


class TradeAccounting(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    risk: TradeRiskSnapshot
    sizing: SizingDecision
    entry_reference: Decimal = Field(gt=0)
    exit_reference: Decimal = Field(gt=0)
    entry_costs: CostBreakdown
    exit_costs: CostBreakdown
    slippage_bps: Decimal = Field(ge=0, lt=10000)

    @field_serializer("risk")
    def replayable_risk(self, risk, info):
        return risk.model_dump(mode=info.mode, round_trip=True)

    @property
    def exposure_units(self):
        with localcontext(_exact_context()):
            return self.risk.plan.quantity * self.risk.plan.specification.point_value_per_unit

    @property
    def planned_budget_used(self):
        with localcontext(_exact_context()):
            return self.sizing.quantity * self.sizing.risk_per_unit + self.sizing.estimated_costs

    @property
    def risk_overrun(self):
        with localcontext(_exact_context()):
            return max(Decimal(0), self.risk.estimated_loss_at_stop - self.planned_budget_used)

    @property
    def charges(self):
        with localcontext(_exact_context()):
            return self.entry_costs.total + self.exit_costs.total

    def gross(self, exit_price):
        sign = 1 if self.risk.plan.signal.direction == SignalDirection.LONG else -1
        with localcontext(_exact_context()):
            return sign * (exit_price - self.risk.actual_entry) * self.exposure_units

    @property
    def execution_friction(self) -> Decimal:
        """Slippage and tick effect embedded in gross P&L, never a second charge."""
        with localcontext(_exact_context()):
            sign = 1 if self.risk.plan.signal.direction == SignalDirection.LONG else -1
            reference_gross = sign * (self.exit_reference - self.entry_reference) * self.exposure_units
            actual_exit = execution_price(
                self.exit_reference, self.risk.plan.signal.direction, False,
                self.slippage_bps, self.risk.plan.specification.tick_size,
            )
            return reference_gross - self.gross(actual_exit)

    def validate_trade(self, trade):
        plan = self.risk.plan
        spec = plan.specification
        with localcontext(_exact_context()):
            if (
                not entry_within_levels(plan.signal, self.entry_reference, trade.entry_price)
                or self.sizing.reason or self.sizing.quantity != trade.quantity
                or self.sizing.at != trade.entry_time or self.sizing.estimated_costs != plan.estimated_stop_costs
                or self.risk.estimated_loss_at_stop is None
                or self.risk.filled_at != trade.entry_time or self.risk.actual_entry != trade.entry_price
                or plan.signal.direction != trade.direction or plan.signal.signal_id != trade.signal_id
                or spec.instrument_id != trade.instrument_id or plan.quantity != trade.quantity
                or self.gross(trade.exit_price) != trade.gross_pnl or self.charges != trade.charges
            ):
                raise ValueError("Trade economics do not reconcile")
            for entry, reference, price, at, costs in (
                (True, self.entry_reference, trade.entry_price, trade.entry_time, self.entry_costs),
                (False, self.exit_reference, trade.exit_price, trade.exit_time, self.exit_costs),
            ):
                if (
                    not is_tick_aligned(reference, spec.tick_size)
                    or costs.at != at or costs.period.currency != spec.currency
                    or costs.side != side_for(trade.direction, entry)
                    or costs.turnover != price * self.exposure_units
                    or execution_price(reference, trade.direction, entry,
                                       self.slippage_bps, spec.tick_size) != price
                ):
                    raise ValueError("Execution and charge details do not reconcile")

    def realized_r(self, pnl: Decimal):
        return ratio(pnl, self.risk.filled_risk_amount)


def settle(terms, risk, decision, entry_reference, exit_reference, at, bps):
    plan = risk.plan
    direction = plan.signal.direction
    with localcontext(_exact_context()):
        exposure = plan.quantity * plan.specification.point_value_per_unit
        price = execution_price(exit_reference, direction, False, bps, plan.specification.tick_size)
        return price, TradeAccounting(
            risk=risk, sizing=decision, entry_reference=entry_reference,
            exit_reference=exit_reference, slippage_bps=bps,
            entry_costs=_fees(terms, risk.filled_at, direction, True, risk.actual_entry, exposure),
            exit_costs=_fees(terms, at, direction, False, price, exposure),
        )


def realized_drawdown(initial_capital: Decimal, trades) -> Decimal:
    """Maximum peak-to-trough loss in percent on the closed-trade equity curve."""
    equity = peak = initial_capital
    worst = Decimal(0)
    for trade in trades:
        equity += trade.net_pnl
        peak = max(peak, equity)
        if peak > 0:
            worst = max(worst, (peak - equity) / peak * Decimal(100))
    return worst


def reconcile_account(result):
    """Rebuild pre-entry decisions and both legs from the retained economic evidence."""
    terms = result.economics
    if terms.contracts.instrument.instrument_id != result.instrument_id or result.submitted_signals is None:
        raise ValueError("Missing or mismatched economic evidence")
    # Match the scheduled engine's reporting precision, including repeating ratios.
    with localcontext(Context(prec=64)):
        if result.max_drawdown_pct != realized_drawdown(result.initial_capital, result.trades):
            raise ValueError("Realized drawdown does not reconcile")
    signals = {s.signal_id: s for s in result.submitted_signals}
    equity = result.initial_capital
    used = {}
    gross = charges = Decimal(0)
    previous_exit = None
    with localcontext(_exact_context()):
        for trade in result.trades:
            record = trade.accounting
            if not record or signals.get(trade.signal_id) != record.risk.plan.signal:
                raise ValueError("Missing or mismatched trade evidence")
            if previous_exit is not None and trade.entry_time < previous_exit:
                raise ValueError("Overlapping positions")
            previous_exit = trade.exit_time
            day = trade.entry_time.astimezone(IST).date()
            cap = terms.daily_planned_risk_cap
            remaining = None if cap is None else cap - used.get(day, Decimal(0))
            decision, plan = plan_entry(
                terms, signals[trade.signal_id], trade.entry_time, equity,
                record.slippage_bps, remaining,
            )
            if decision != record.sizing or plan != record.risk.plan:
                raise ValueError("Pre-entry decision does not reconcile")
            risk = risk_at_fill(terms, plan, trade.entry_time, trade.entry_price, record.slippage_bps)
            price, rebuilt = settle(
                terms, risk, decision, record.entry_reference, record.exit_reference,
                trade.exit_time, record.slippage_bps,
            )
            if record != rebuilt or price != trade.exit_price:
                raise ValueError("Replayed trade economics differ")
            used[day] = used.get(day, Decimal(0)) + record.planned_budget_used
            gross += trade.gross_pnl
            charges += trade.charges
            equity += trade.net_pnl
        if (
            result.total_gross_pnl != gross or result.total_charges != charges
            or result.total_net_pnl != gross - charges or result.final_capital != equity
        ):
            raise ValueError("Account balance does not reconcile")
