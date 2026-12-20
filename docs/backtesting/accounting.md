# Phase 4B · Scheduled simulation with explicit economics

The legacy interface remains available with a top-level fixed quantity and flat
brokerage. Never cite a legacy run as evidence of dated fees or affordability.
For strict accounting use BacktestConfig with explicit sessions, capital,
slippage_bps, and Economics. Omit legacy quantity and brokerage. The
[test replay](../../tests/integration/test_backtest_economics.py) is a working
API example using artificial accounting fixtures and the tracked sample CSV.

## Boundaries

- Supply verified [contract terms](contract-economics.md), [geometry](trade-risk.md),
  [sizing policy](sizing.md) and [cost schedule](costs.md) for a single contract
  and currency. Explicitly select ADVERSE execution rounding. No approved tariff,
  margin history, sizing allowance or strategy default ships with this model.
- Preflight each scheduled date, use a complete minute grid, and reject off-grid
  market prices. This is a retrospective data-quality gate. Report failed runs
  and dates separately. A data failure must not be used as a predictive filter.
- Follow the [execution policy](execution-integrity.md). Each eligible open
  triggers a pre-fill sizing decision. Inputs include prior realized equity,
  current effective margin known by that timestamp, the proposed entry and
  protective stop and estimated friction. The opening price, current volume
  and actual future exit are absent from the sizing interface.
- Estimate both fees and adverse tick-rounded slippage from proposed prices.
  Budget at least the original stop distance, increasing it to cover an
  wider estimated stop after configured rounding. The optional daily_planned_risk_cap
  consumes the approved estimated loss per fill without recycling wins, resets
  by IST date and is not a realized daily loss guarantee. Rejections consume
  neither a trade nor collateral and carry their sizing evidence.
- Keep the original gap guard before re-anchoring levels. If rounding collapses
  geometry reject the attempt. Do not resize from the observed fill. Record
  the difference between estimated filled stop loss and planned allowance as
  risk_overrun when positive. Gaps can cause a loss beyond that estimate.
- A buy rounds up and a sell rounds down after adverse slippage. Slippage and
  tick effects are embedded in prices. execution_friction attributes their
  combined effect. Never deduct it a second time. No spread or depth is inferred.
- A single position holds collateral while open. Before another entry the
  position must have closed. Reuse equity plus the previous net result,
  without subtracting released margin as an expense. There is no intraday
  margin call, partial fill or multi-position portfolio simulation.

## Replay and reconciliation

Trade.accounting retains sizing, snapshot, raw price references, charge
breakdowns and execution assumptions. Calculate gross from signed fill change
times unit quantity times currency per point per unit. Deduct both charge legs
once. The properties realized_gross_r and realized_net_r divide by initial
filled price risk. realized_planned_basis_r divides net by planned price risk.
These properties are derived on access. Legacy results return None.

Use BacktestResult.model_validate_json(result.model_dump_json()) to replay
validated evidence. Result validation rechecks pre-fill sizing from prior
equity, dated fees, filled risk, cost lines, trade identities, net P&L and
aggregate capital. Retain the original candles, config, external invalidations,
versions and input hashes separately. Reconciliation cannot authenticate inputs
or reconstruct intrabar paths. The zero-volume flags remain diagnostics.

## Validation boundary

The tests verify calculation mechanics only. Do not run a purported realistic
NIFTY simulation without contemporaneous specifications, independently checked
fee examples, collateral evidence, session calendar, capital and risk limits.
If historical costs aggregate by contract note or day, the per-order model is
insufficient. No silent zero-cost substitution, current-master fallback or
production market connectivity is enabled by this module.
