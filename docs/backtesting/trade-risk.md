# Phase 4B.2 · Initial trade risk

This is a standalone, deterministic measurement API. It does not select a setup,
size an order or modify the backtesting engine. The [contract terms](contract-economics.md)
must be supplied from verified evidence.

## Create the plan before execution

Use the existing immutable TradeSignal and a ContractSchedule resolved on the
signal's IST date. Select both geometry policies and commit the intended quantity
in contract units before observing the opening fill. The caller remains
responsible for enforcing signal availability and session eligibility.

```python
from quantedge.risk.models import PlannedRisk, TradeRiskSnapshot

plan = PlannedRisk(
    signal=signal,
    specification=schedule.resolve(signal.generated_at),
    quantity=planned_units,
    geometry=approved_geometry,
    estimated_stop_costs=planned_cost_estimate,
)
# Later, after matching the execution to this signal and quantity
snapshot = TradeRiskSnapshot(
    plan=plan,
    filled_at=execution_time,
    actual_entry=simulated_fill,
    estimated_stop_costs=updated_cost_estimate,
)
```

The snapshot has no quantity override. Preserve the pre-entry plan independently
to audit when it was produced. A model cannot prove when its caller learned a
price. Match the executed signal, instrument, direction and quantity before
passing fill data. Partial fills are outside this interface.

## Explicit geometry

RiskGeometry requires a stop_basis and target_basis. PLANNED_PRICE retains
the corresponding signal level. PLANNED_DISTANCE moves the original absolute
entry-to-level distance to the fill. EXPLICIT_DISTANCE on the stop requires
a positive stop_distance in points. FILLED_R on the target requires a positive
reward_multiple and uses the distance to the already rounded effective stop.

For each derived price specify stop_rounding or target_rounding using UP or
DOWN. Absolute prices and actual fills must already be tick-aligned. The
snapshot never applies slippage or rounds an observed fill again. Validate
long stop < entry < target and short target < entry < stop before and after
execution. A collapsed price interval fails validation. Re-anchoring describes
hypothetical geometry only. It does not authorize an entry through the
original stop or target. Phase 4A admission and exit rules are unchanged.

## Interpretation and replay

- Planned price risk is the intended entry-to-stop distance times unit quantity
  times the currency point value per unit. Filled price risk uses the supplied
  fill and effective stop with that same quantity and point value.
- risk_deviation_amount is filled minus planned price risk. A positive number
  means increased exposure. absolute_risk_deviation gives its magnitude.
  risk_deviation_pct divides the signed change by planned price risk times 100.
- Each estimated_stop_costs input is a nonnegative currency amount for the
  whole position, covering expected friction through a stop exit that is not
  already included in the prices. Missing estimates leave estimated_loss_at_stop
  unknown. Explicit zero is distinct. Never add embedded entry slippage twice.
  Fees are not computed here. A gap or lack of liquidity can cause losses
  beyond either estimate. There is no guaranteed loss ceiling.
- Provide Decimal prices, distances, multiples and cost estimates. Calculations
  trap inexact price and currency arithmetic at 64 significant digits. Reporting
  ratios use 34 significant digits and half-even rounding. These are arithmetic
  conventions, not exchange fee or price rounding rules.
- Use snapshot.model_dump_json() for evidence with computed metrics. For
  replay, persist snapshot.model_dump_json(round_trip=True) together with
  the code version, then use TradeRiskSnapshot.model_validate_json(payload).
  Computed outputs are regenerated from frozen inputs and never accepted as
  overrides. Compare the regenerated report with the archived report.
