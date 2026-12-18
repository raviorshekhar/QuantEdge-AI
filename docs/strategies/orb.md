# Opening Range Breakout research specification

**Phase 2 approved.** Approval covers the opening-range specification and validation.
The trading rules remain undecided. No strategy version is approved for
signal generation or performance reporting.

Product Blueprint v1.8, sections 6, 9 and 11, calls for a fully specified
first strategy, reproducible simulation and protection against data leakage.
This document separates implemented behavior from research decisions.

## Scope and evidence

Use one explicitly identified NIFTY Futures expiry contract per evaluation.
Upstox is the primary data source. The caller must verify the underlying,
expiry and historical instrument mapping before passing candles to the
strategy. The range calculator checks instrument IDs only. Never combine
different expiries into one range. The NIFTY 50 index is a reference.

All prices come from validated candles and use Decimal arithmetic. The
strategy has no provider client, broker connection or AI dependency.
Any future explanation must refer to the recorded inputs and decisions.

## Opening range

1. Supply the instrument, inclusive start, exclusive end and evaluation
   instant explicitly. Use timezone-aware datetimes. The window must fit
   within one Asia/Kolkata date and align with minute boundaries.
2. A one-minute candle covers [open_time, close_time). Its final high,
   low and close become observable at close_time. Do not evaluate before
   the range ends, even when a historical file contains the entire day.
3. Require exactly one matching candle for every minute in the window.
   Missing, duplicate, misaligned or mixed-instrument observations within
   the window invalidate the calculation. Never impute a missing candle.
4. Compute the maximum high and minimum low of those candles. Retain the
   UTC boundaries, instrument and count. A candle opening at the end is
   excluded. Later data cannot change the result.
5. A completed range alone does not authorize a signal. The identity helper
   can identify a completed post-range bar, but does not verify a breakout.

## Simulation contract

Supply a dated BacktestSession for each eligible IST date. The current
engine accepts one session per date and requires continuous data through
square-off. Do not derive a schedule from the first or last row in a file.
The strategy caller must verify that the range belongs to the intended
session. A valid range does not guarantee a complete backtest session.

SignalTiming.NEXT_OPEN requires an opening timestamp strictly after
generated_at. SignalTiming.AVAILABLE_AT permits equality only when
generated_at records actual availability, including processing delay.
For a close-based decision this cannot precede the source candle close.
Record which convention was used. Session configuration does not select it.

Expiry and the last-entry cutoff are exclusive. Only fills consume the
session allowance. The final bar is reserved for exits. When both stop
and target are touched the stop takes precedence. If neither is hit,
an open position exits at the scheduled final close with configured
slippage. Intrabar exit timestamps mark when the outcome became observable.

## Decisions required before producing TradeSignal objects

| Decision | Required specification | Boundary to test |
| --- | --- | --- |
| Schedule | Eligible dates, special sessions, opening window and evaluation timeframe | First and last included candles |
| Trigger | Allowed directions, price field, comparison, buffer, confirmation and any filters | Equality, wick reversal, both sides breached |
| Entry | Signal availability, delay, order assumption and gap policy | Next open, missed fill and invalid geometry |
| Risk | Stop, target, tick rounding and treatment of zero-width ranges | Both exits touched, gap through stop |
| Invalidation | Cancellation conditions and expiry | Invalidated before fill, exact expiry |
| Limits | Trade cap, re-entry, reversal and conflicting signals | Rejected entry, prior exit and next date |
| Exit | Last-entry cutoff and mandatory square-off | At cutoff, missing final bar |
| Data quality | Missing sessions, zero volume, stale bars and liquidity | Suppressed setup with reason |
| Economics | Contract lot size, quantity, fees, taxes, spread and slippage | Gross-to-net reconciliation |
| Identity | Approved strategy ID, version and parameter fingerprint | Identical replay and changed configuration |

An intrabar trigger with a stop-entry fill needs an execution model beyond
the current opening-price engine. Re-entry based on a prior trade outcome
needs feedback from simulated executions. Resolve those choices before
building a precomputed signal list.

## Validation before reporting results

- Replay prefixes and the complete dataset. The same evidence and signals
  must be available at each common evaluation instant. Change future candles
  and check that earlier outcomes remain unchanged.
- Record the dataset fingerprint, provider, contract metadata snapshot,
  session schedule, code revision, ruleset, parameters, timing and costs.
  Deterministic identifiers alone cannot reconstruct a run.
- Separate development and holdout dates chronologically. Freeze rules
  before evaluation and report walk-forward results, sample size, excluded
  dates, costs, realized drawdown and limitations. Never use holdout outcomes
  to retroactively choose a parameter for the same evaluation.
- Keep all fills simulated. Paper trade creation still requires acceptance.
