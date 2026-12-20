# Phase 4B.4 · Pre-entry sizing

The sizing API accepts a flat account in the contract currency. Supply only
pre-entry information. Use the last observable equity, an explicit currency
reserve, the dated contract specification, decision timestamp, planned
price risk per unit in currency and a deterministic estimate_costs(units)
callback. That callback must return **total currency** for the estimated
round trip to the stop, including any relevant spread, slippage and fees
not already in the unit risk. Never include an actual future fill or exit.
A gap can exceed estimated loss.

- Supply fixed_quantity in units or a risk_budget in currency or risk_fraction
  of prior equity. A fixed size may have a budget guard. A fixed quantity is
  accepted whole or rejected. Only budget sizing searches for affordable lots.
- The optional remaining_daily_budget is a separate currency cap supplied
  by the caller. This module does not maintain a daily account or infer a
  reset convention. A zero allowance blocks positive risk.
- Cash after reserve must cover both collateral plus estimated friction and,
  independently, estimated stop loss including friction. This conservative
  affordability rule reserves the whole fee estimate, not just the entry fee.
  Collateral is not deducted from net P&L. Rejections reserve no funds.
- Binary search assumes nondecreasing total costs as quantity increases.
  This supports minimums, caps and ordinary rounding. Discontinuous rebates
  that make total charges decrease require a different solver. Invalid costs,
  overlapping terms or unavailable data fail the simulation explicitly.
- A MarginRequirement is effective over [valid_from, valid_until) and must
  have been known by the decision instant. Margin is linear in whole lots
  of a single contract. Supply verified aggregate per-lot collateral with
  source and version. Do not infer a universal percentage or reuse current
  requirements for earlier dates. Missing or mismatched terms are errors.
- A SizingDecision preserves timestamp, effective requirement, equity, reserve,
  budget, quantity, lot size and estimated friction. It validates approved
  decisions at construction and replay. Do not resize after entry.

## Design sources

[NSE Clearing equity derivative margins](https://www.nseclearing.in/risk-management/equity-derivatives/margins)
describes upfront collateral and intraday calculations. This motivated
effective and knowledge timestamps. This component does not reproduce
SPAN, intraday calls or offsetting portfolio exposures. The exchange page
is an authoritative reference only, with no exchange dataset redistributed.

[LEAN BuyingPowerModel](https://github.com/QuantConnect/Lean/blob/master/Common/Securities/BuyingPowerModel.cs)
is Apache-2.0. Adopted the separation of affordability checks from order
execution and explicit fee awareness. Avoided broker-specific leverage
defaults and a multi-asset portfolio model. Independent implementation,
no third-party code or dependencies imported.

All numeric test inputs are isolated arithmetic fixtures. They establish
neither historical margin values nor approved risk parameters.
