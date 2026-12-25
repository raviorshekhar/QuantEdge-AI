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

## Phase 4B checkpoint and research-only ORB v1

Pushed e4b00b006b01d366f9b0bcbecb46db42171140ca without force. The live
origin/main hash matched and the tree was clean before ORB development.
The following research change remains outside that checkpoint.

The user approved one historical hypothesis after 4B. This narrows the
[Phase 3 matrix](strategies/orb-phase3-research.md) for mechanical replay.
No optimization, live activation, parameter superiority or profitability is implied.

- [first_breakout](../src/quantedge/strategies/orb/research.py) requires explicit
  aware start, exclusive cutoff and observation time. Freeze the high and low
  of exactly 15 completed minutes. Use the first later completed minute closing
  strictly outside, long above or short below. Return the original proposal
  even on a later query. Never submit it as a fresh decision. Halt for review
  on zero width or incomplete evidence. No rearming or retest.
- Use confirmation close as intended entry for sizing and the planned gap
  guard. Opposite range boundary is the fixed stop. Recompute the target at
  twice actual filled risk. With a common tick grid and integer 2R there is
  no fractional target tick to round. Fills round adversely.
- [replay_orb](../src/quantedge/backtesting/orb_research.py) accepts a strict
  BacktestConfig and candles. Require explicit economics, one fill per IST date,
  scheduled liquidation, AVAILABLE_AT and CANCEL. Entry at the next open equal
  to confirmation close time assumes optimistic zero processing delay.
  Expiry at one elapsed minute is exclusive. A blocked open or invalid gap
  ends the opportunity. Preserve zero-volume diagnostics at completion.
  See [fixture replay](../tests/integration/test_backtest_economics.py).
- 39 tests passed across the research unit and economics integration files.
  Full suite passed 542 tests. Fixture sequences rearrange checked-in CSV
  observations solely for boundary tests. No fabricated market series stored.
- Local timing check reproduced the Phase 3 SHA-256 for the validated
  NSE-FUT-NIFTY-20261229 Parquet. Group 6,240 rows by IST date. For every
  prefix from 15 bars through the penultimate bar, compare first_breakout on
  the prefix and entire date at that prefix close. All 5,985 pairs matched
  over 17 dates. First observed open and last observed close served only
  as test bounds. No session calendar, fill or P&L was inferred.

**Next gate.** Reconcile verified dated contract, margin, cost, calendar and
slippage inputs. Approve expiry selection, entry cutoff, square-off, sizing,
reserve and capital constraints before financial replay. Obtain independent
expiry cycles for holdout validation. Live use, market-data entitlements,
manual acceptance timing and outage policy remain separate decisions under
the [evidence plan](research/mvp-evidence.md). No Git authorization beyond 4B.

## 2026-12-21 · Accepted ORB and offline infrastructure review

ORB acceptance passed 542 tests, 5,985 prefix checks and 512 legacy comparisons.
Five files pushed without force at 709aae40860e32b6fbf4af92ee45ea43d0d60502.
Verified live origin/main and zero divergence before starting new work.

Incremental suites passed 546 with the journal, 557 with the feed adapter,
565 with orchestration, 566 with loopback HTTP and 570 after wire and recovery
checks. The final legacy comparison against 709aae4 matched all 512 results.
The sandbox denied the local bind. The full suite ran with loopback permission.
No skipped tests, supplied credentials, live connections or financial claims.
The browser presentation and real provider transport remain unverified.

[Operator guide, architecture, references and readiness decisions](paper-mvp.md).
[Separate evidence acquisition checklist](research/evidence-checklist.md).
The paper changes remain uncommitted. Next steps are a review of the offline
workflow, official schema validation and a decision on manual acceptance
latency. Keep activation disabled and protect recorded files outside Git.

## 2026-12-21 · Offline readiness acceptance

[Consolidated report and decision gates](readiness.md). Reviewed all 15
starting files on main at 709aae4. Six independent reviews completed.
Fixed the clock, gap, quarantine, fee-reference, expiry, history provenance,
authentication error and dashboard defects. Independent QA and security
rechecks passed. Chrome desktop and compact views verified with synthetic
screenshots. Both full-session simulations reconciled through restart.
Official schema validated with synthetic frames only. Baseline 570 tests,
final 622 tests passed. No trading defaults or authenticated access added.

Offline checkpoint accepted for normal push. The [public evidence register](research/evidence-checklist.md)
records archive timeouts and missing inputs. Manual execution, read-only
connectivity and supervised live activation remain separate approval gates.

## 2026-12-21 · Accepted checkpoint and workspace V1

The 27-file offline milestone passed 622 tests, matched the reviewed manifest
and was pushed without force as c2909a2882c66001dbf7a22cd189a87b3d8a43f4.
Verified a clean tree, matching live origin/main and zero divergence before
new work. The following workspace and manual changes remain uncommitted.

[Interactive workspace and browser evidence](dashboard-v1.md) · [Manual execution](manual-execution.md)
· [Contract evidence](research/evidence-update.md). Final regression suite
644 passed, including 23 focused manual and dashboard cases. Independent QA
reproduced missing-minute and malformed-frame failures, then verified
unresolved exposure and durable quarantine after correction. The generated
Upstox schema accepted simulated D5 frames and rejected seven incompatible
cases. No authenticated services accessed. No real orders or live switch.

The manual policy is approved for offline testing. Numerical settings,
account entitlements, financial inputs, genuine depth and latency checks,
operational recovery and dependency release review remain outstanding.
Obtain explicit approval for controlled read-only access and separate
approval for activation. No performance claim.

### Workspace V1 acceptance · 22 December 2026 IST

648 regressions passed. Offline Chrome passed desktop and mobile demo interactions
and synthetic history replay with restart. The generated V3 schema probe accepted
the synthetic D5 projection without an exchange quote time and rejected seven
incompatible frames. Single-owner locking, stale-controller detection and private
journal launch protect local recovery. Delayed valuations show exchange time.
No authenticated connectivity, live activation or real orders.

### Connectivity preparation · 22 December 2026 IST

Workspace V1 commit 7674bb5 verified on origin/main. Separate offline preparation
passed 38 focused tests and 686 total. Generated V3 synthetic status, snapshot,
update and duplicate passed through the restricted fixture and observer.
Both environments passed pip check. No authenticated access. See the
[runbook](controlled-observation.md) and [approval packet](approval-packet.md)
for remaining network, evidence and policy gates.

### Controlled observation · 22 December 2026 IST

The 11-file preparation checkpoint passed 686 tests and was pushed without
force as 120b266. Independent review fixed resynchronization after a repeated
market status. The subsequent network adapter, CLI, private workspace,
dated contract verification, optional intraday reconciliation and isolation
locks remain separate for review. No authenticated request occurred.

762 tests passed. All three synthetic protocol probes passed in the isolated
runtime. Chrome passed desktop and mobile observation, stale withdrawal,
synthetic demo and historical replay. See [operator commands and screenshots](controlled-observation.md),
[dependencies](observation-dependencies.md) and [approval gates](approval-packet.md).
The remaining observation gates are dated evidence, attested NSE match,
entitlement, verified host, time synchronization, approved numerical limits,
scoped test plan and separate authorization. Genuine quote timing is unknown.
No live execution or order routing is permitted.

### Observation workspace acceptance · 22 December 2026 IST

The independent review identified a race between a clock change during TLS
setup and the dashboard's stop check. Network operations now recheck the
window, cancellation, elapsed time and drift before sending. Revocation
during TLS prevents sending the bearer. 142 targeted tests and all 764
regressions passed, as did the three isolated protocol probes. No authenticated
connection was attempted. Genuine testing requires a separate approved plan.

### Restricted HTTPS discovery · 22 December 2026 IST

The first attempt stopped without a hostname. After explicit retry approval,
the one-shot helper received a validated Upstox hostname and discarded the
signed URI. The local plan holds the exact hostname and a conservative cutoff
for the operator-confirmed expiry date. The credential is never written to disk
by the helper. The local session did not connect a WebSocket or access account
or order data. No execution was enabled.

36 targeted tests and 779 total passed. Initial clock checks were within
100 ms including reported uncertainty. The private draft passed field checks
and failed closed at the session evidence check. Revalidate the public master
pair and clock on 23 December, confirm account data rights and require a new
validated digest and separate authorization before a WebSocket connection.

## 23 December 2026 · Noon observation investigation

The manual test reached D5 and halted on failed history verification.
[Incident review and authorization timeline](reconciliation-review.md)
records the evidence hashes and limits of attribution. Original private
files remain unchanged. The worker now enforces a terminal history check
and persists sanitized outcomes. Independent QA and security reviews
identified a serialization error and evidence handling issues in the draft.
Corrected and retested. 66 focused and 802 total tests passed along with
three isolated synthetic probes. No authenticated market connection during
the investigation. A new supervised plan and approval are required.

## 2026-12-25 · Blueprint v1.8 offline checkpoint

- Phase 1 — Market data foundation. Both archived 24 December masters matched NSE_FO|58875, expiry 29 December, 65 units and ₹0.10. The [supervised rehearsal](observation-reliability.md) passed its positive and negative fixtures. Next trading date requires fresh evidence.
- Phase 2 — Quant foundation. Run `PYTHONPATH=src .venv/bin/python -B scripts/rehearse_orb_shadow.py`. Delayed confirmation cannot extend expiry or authorize an entry.
- Phase 3 — Scoring & opportunity intelligence. Edge and Lab share versioned directional distances, evidence coverage and abstention reasons. No calibration, optimization or score weights.
- Phase 4 — Guidance product & paper simulation. See the [mode isolation plan](v2/production.md). The local V3 protobuf Quote has price and quantity fields only. Real market fills remain blocked. Public [Upstox charges](https://upstox.com/brokerage-charges/?exchange=NSE&expiry=0&optionType=C&product=0&segment=Equities&side=1) reconfirmed the published futures examples in [section B](approval-packet.md). No account-specific tariff, known-at margin, budget or execution-age policy was inferred.
- Phase 5 — AI research & explanation. [Local Phi-3 retrieval](local-copilot.md) ran on three synthetic questions with read-only Python facts and pinned citations. The dashboard uses its existing deterministic tool.

124 focused and 1,024 total tests passed. Desktop and mobile Chrome observation and replay checks passed. A separate simulated five-minute supervisor loop used 300 local snapshots and recovered one omission. No live connection, financial activation or extension was authorized by these checks.

## 2026-12-25 · Decision replay and observation timing

**Offline acceptance passed. Live observation requires a new plan.** Baseline 7051943 passed 1,024 tests. The integrated build passed 73 focused and 1,055 total tests. Chrome exercised the synthetic workflow at 1440×1000 and 390×844, checked accessible button names and layout, and passed a separate synthetic historical-prefix replay. See the [desktop](verification/v2/decision-review.png) and [mobile](verification/v2/decision-review-mobile.png) captures.

### Try the completed workflow

From the repository root with the existing private Python 3.12 environment, start a disposable demo.

```sh
PYTHONPATH=src .venv/bin/python -m quantedge.api.monitor --v2 --demo --state "$(mktemp -d)"
```

Open the private launcher printed locally. Keep its URL private. Advance the pending demo by one minute without accepting. In Edge Report select **Replay this decision**. Inspect the 16 completed minutes, range, proposed levels and confirmation evidence. Choose **What followed** to return to the outcomes. At the exact expiry snapshot, ask **Why was this missed?** in Copilot. Reset the synthetic session, accept, then Finish to inspect the closed trade in Journal or compare hypothetical costs in Strategy Lab. Stop with Ctrl+C. Use the [persistent state instructions](v2/production.md) to resume between launches.

### Blueprint v1.8 results and gates

- **Phase 1 — Market data foundation.** The five-minute supervisor checks the configured earliest check time, validates OHLCV and stops on revisions to verified minutes. Equivalent Decimal display scales compare equal. It records local check and first-seen lags by minute, which cannot establish provider publication time. Four 300-sample synthetic runs covered no omissions, one recovered omission, rolling recovery and an unresolved final gap. The last correctly failed.
- **Phase 2 — Quant foundation.** Synthetic verification at +2 s left 58 s. At +62 s the proposal was expired on arrival. Missing recovery yielded no signal. No extension or trade was inferred.
- **Phase 3 — Scoring & opportunity intelligence.** The chart reuses confirmation evidence. No weights, optimization or performance claims were added.
- **Phase 4 — Guidance product & paper simulation.** V2 decision/1 is limited to the current verified single-proposal demo. Terminal, Edge, a matching closed Journal trade, matching Lab comparison and supported Copilot answer open a read-only chart. The view reconstructs the prefix immediately before a choice or at proposal for unanswered signals. Its digest distinguishes runs and survives restart. The full session response still contains later outcomes for retrospective use. The projection is a display boundary, never a strategy input or a separate access-control boundary.
- **Phase 5 — AI research & explanation.** Browser answers use the Python evidence tool. A separate [local Phi-3 run](local-copilot.md) selected the pinned expiry passage for the synthetic expiry fixture. No external model was used.

**Next checkpoint.** Refresh dated masters, account eligibility, trading window, runtime and clock, then obtain separate approval for one five-minute read-only observation with an exact digest. Review request dispatch, independent history recovery, D5 and fresh trades each minute, and cutoff evidence before considering a longer test. Execution remains blocked on quote timestamp provenance, dated fees and margins, financial policies and separate authorization. No live signals, account access or orders in this milestone.

## 2026-12-25 · Synthetic QuantEdge Flow

The [Flow demo and data requirements](v2/flow.md) cover four fictional sectors, nine aliases, an independent synthetic benchmark, daily direction, momentum, relative returns, sector breadth and correlation. Flow is isolated from trading snapshots and private market observation. A genuine basket requires separately approved source rights and dated input validation.

Baseline 1,055 passed. All 33 new focused tests and 1,088 total tests passed. Chrome checked desktop and mobile navigation, keyboard selection, motion and reduced motion, sector, direction and alias drill-down, horizon changes, isolation from historical replay and unchanged demo state. A standalone HTML export was also exercised offline. No market data was requested.
