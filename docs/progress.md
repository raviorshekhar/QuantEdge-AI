# QuantEdge AI · Delivery record

## 2026-12-20 · Starting checkpoint

Python 3.12.16, main at 4a3f00d. Verified 438 passing tests before edits, with the nine
uncommitted 4B.1–2 contract, pricing, risk, test and documentation files present.
Blueprint v1.8 remains authoritative. No real orders or autonomous acceptance.

## Shortest safe delivery path

1. Validate dated fee rules and affordability independently. Supply all economic inputs.
2. Reuse one scheduled execution engine, adding opt-in accounting and replay invariants.
3. Reconcile verified historical contract, calendar, fee and margin inputs. Freeze
   approved ORB hypotheses and exclusions. No performance conclusions from 17 dates.
4. Build one causal signal evaluator for both completed historical and live candles.
   Pass prefix replay, adverse-fill and restart checks before live paper operation.
5. Attach read-only Upstox V3, durable idempotent journal and manual paper decisions.
   Expose market freshness, evidence, risk, execution history and recovery status
   in a local dashboard. Disable new setups when data or account state is uncertain.

## Architecture and references

- [LEAN reality models](https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/key-concepts)
  and [Apache 2.0 source license](https://github.com/QuantConnect/Lean/blob/master/LICENSE).
  Adopt separate sizing, fees and fill responsibilities within the modular monolith.
  Avoid another simulation runtime, its defaults and a second event loop.
- [Decimal](https://docs.python.org/3/library/decimal.html), Python standard library
  under the PSF license. Use controlled local precision and explicit fee rounding,
  reconcile monetary values before reporting ratios, avoid binary floats.
- [NSE Clearing](https://www.nseclearing.in/risk-management/equity-derivatives/margins)
  describes intraday margin requirements. Use supplied, dated point-in-time evidence.
  No invented exchange margin percentage or claim of SPAN equivalence.
- [Upstox V3](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/)
  documents Protobuf and exchange timestamps. Preserve event and receive times
  separately. A connection heartbeat alone does not establish market freshness.
- Provider and exchange references are documentation only. No external source code
  or licensed feed data copied. No standalone competitor study or backlog found
  in the checkout. See the [accepted research plan](strategies/orb-phase3-research.md).

## Phase 4B.3 and 4B.4

- 4B.3 [cost rules](backtesting/costs.md) · 29 targeted and 467 full-suite passes.
  Synthetic arithmetic fixtures only. Dated per-order tariffs, component bases,
  caps and rounding. No assumed current or historical rates.
- 4B.4 [sizing](backtesting/sizing.md) · 36 sizing cases. Combined fee and
  sizing run 65 passed, full suite 503 passed. Whole lots, dated collateral
  known at decision time, equity, reserve and explicit budget constraints.
- [Independent research and approval packet](research/mvp-evidence.md).
  No ORB or financial defaults authorized. Keep the existing engine as the
  legacy path, enable strict accounting only with complete explicit inputs.

## Phase 4B.5 · Scheduled backtesting integration

[Implementation and assumptions](backtesting/accounting.md). The legacy path
remains separate from explicitly configured economic runs. Decisions use
pre-fill inputs only. Actual risk, side-specific fee legs, collateral, daily
planned exposure and gross/net R are available for audit. Validation found
and fixed a low-precision JSON reload error. The first integration suite of
20 cases passed, 523 total. A separate differential replay against archived
4a3f00d matched 512 legacy fixture combinations with absent fields excluded.

Local evidence inventory contains one December-expiry Upstox series across
17 dates and overlapping variants, plus the repository sample. No dated
contract specification history, margin snapshots, applicable fee evidence,
approved session calendar or longer independent holdout was located in the
project. No tariff or numerical capital, reserve or risk inputs inferred.
These block realistic financial validation. Research-only ORB approval,
provider entitlements, durable recovery and dashboard startup remain separate
gates. No real orders, data downloads or performance claims.

Final 4B software gate · 23 integration tests, 196 focused 4B tests and 526
full-suite tests passed. Legacy comparison repeated with the same 512 matching
results. Reviewed the 24-file checkpoint including the prior untracked 4B.1
and 4B.2 files. Authorized for normal push to origin/main. Dated external
evidence remains required before interpreting results as realistic.
