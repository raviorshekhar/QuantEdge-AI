# Phase 3 · NIFTY Futures opening-range breakout experiment

**Research proposal for approval.** No signal generation, parameter search or performance evaluation has been run. Every rule below is a candidate or a proposed experimental control. None is a production default. The [approved Phase 2 scope](orb.md) and Product Blueprint v1.8 remain unchanged. See the [technical audit](orb-phase3-audit.md) for execution limitations.

## Research question

Does a completed opening-range breakout retain positive net expectancy across unseen contract cycles after realistic fills and costs? Does waiting for a retest improve net results per eligible day after accounting for missed trades? Compare candidates on identical eligible dates, capital and data. Keep a no-trade reference with zero trading P&L. Report both absolute results and paired differences.

## Experimental matrix

Let H and L denote the high and low of completed one-minute bars in the window starting at the verified continuous-session open. Use IST for sessions and UTC for event storage. Direction d is +1 for long and −1 for short. Both directions are proposed for separate reporting. Approval of direction eligibility remains open.

| Factor | Candidate levels | Comparison and required controls |
| --- | --- | --- |
| Opening range | 5, 15, 30 minutes | Freeze [open, open + duration). Shorter ranges enable earlier decisions. Report range width, time remaining, eligible sessions and breakout frequency. |
| Confirmation | Completed breakout, breakout then retest | Compare confirmation delay, missed setups, adverse excursion and net P&L per session. Match initial breakout events before comparing conversion. |
| Entry | Next eligible open | Use information available by that open only. Record delay, gap, estimated versus filled price and rejected geometry. |
| Stop | Opposite boundary, midpoint, ATR alternatives | Long at L or short at H, either at (H + L)/2, or a volatility offset. Compare distance, stop frequency, exposure and costs in R. |
| Target | 1R, 1.5R, 2R, 3R | Hold stop and sizing constant. Report target hits, time exits, realized R and adverse gaps. A nominal multiple does not guarantee its realized payoff. |
| Trades per IST session | 1, 2 | Count fills. Report the incremental second trade and the change in whole-day drawdown. Specify re-arming and whether reversal is allowed. |
| Signal validity | 1, 3, 5 elapsed minutes | Start at decision availability. Expiry is exclusive. Compare attempted and missed fills under identical eligibility rules. |
| Entry cutoff and square-off | Earlier versus later approved cutoff, earlier versus later approved liquidation | Specify dated IST times or offsets from verified close. Vary one boundary at a time. Reserve final bar for exits. No exact times approved. |
| Size | Fixed quantity, risk-based whole lots | Compare equal initial capital, exposure, rejected lots, margin usage, drawdown and risk-adjusted results. |
| Costs | Frictionless diagnostic, dated all-in estimate, adverse execution stress, break-even cost | Reprice identical decisions and separately replay when costs change eligibility, capital or lots. No assumed fee rates. |

With one ATR definition, a single schedule and one cost scenario, the nominal product is 3 × 2 × 3 × 4 × 2 × 3 × 2 = **864** cells. With A distinct ATR definitions the count is 288 × (2 + A), before schedule and cost variants. This count illustrates selection risk. Do not run an unrestricted grid. Merge empirically identical event streams and disclose all attempted comparisons.

### Proposed event definitions to freeze before testing

- **Direct confirmation.** First completed post-range bar closing strictly above H or below L. Equality and wick-only crossings do not qualify in this proposal. Decide buffer, repeated crosses and re-arming before any run.
- **Retest confirmation.** After a qualifying breakout, require a later completed candle to revisit the broken boundary and close back outside in the breakout direction. For a long, low reaches H and close exceeds H. Mirror for a short. No same-bar retest. Approve tolerance, waiting horizon, close-back-inside cancellation, opposite breach and dual-boundary treatment. Retest waiting time precedes signal expiry.
- **Availability.** Upstox documents bar starts for [historical](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/) and [intraday](https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data/) data. Set availability no earlier than confirmation close plus documented processing delay. Use AVAILABLE_AT for actual availability. Equality at the next open assumes zero extra delay and needs a separate latency stress case. Never backdate a signal to obtain an earlier fill.
- **Eligibility.** Require a flat position, unused capacity, valid session, approved liquidity and valid price geometry. Entry open must precede both cutoff and expiry. Never infer opening liquidity from the future volume of that same bar. Decide whether a blocked open cancels the signal or permits waiting. Do not introduce artificial waiting to distinguish expiry settings. If every signal fills immediately, report expiry as unidentifiable. Strict NEXT_OPEN with a minute-aligned decision and one-minute validity leaves no eligible open.
- **Risk.** Propose a filled-risk comparison. Let F be the simulated entry after adverse slippage and S the tick-valid stop. Require D = d × (F − S) > 0. Target before rounding is F + d × m × D. Initial currency risk R = D × quantity × applicable point multiplier, without double counting lot size. Report actual post-rounding multiples. Reject invalid geometry, zero-width ranges under the proposed exclusion, and absent metadata with separate reasons. The existing engine fixes targets before entry. A planned-risk experiment using a known reference price must be labelled separately and must disclose gap distortion.
- **ATR.** Compare a fill-relative stop F − d × k × ATR with a stop beyond the opposite boundary by k × ATR. Specify k, period, timeframe, completed observation cutoff, smoothing seed, warm-up and overnight-gap policy in advance. Existing Wilder ATR groups by instrument and spans dates. Never carry it across contracts or backfill unavailable values. Report differential warm-up exclusions.
- **Sizing.** For the fixed arm specify the unit quantity and verify lot divisibility for every date. For the risk arm use only prior equity and a pre-entry estimate of loss per lot including estimated friction. Select the largest affordable whole-lot count within the approved budget and margin constraints. Reject zero feasible lots. Do not use the eventual opening fill to choose quantity retroactively. Report gap-driven risk overruns. An assumed protective stop cannot cap a gap loss.
- **Exits.** Preserve stop-first ambiguity handling, adverse stop gaps, target and then mandatory final close. No same-bar re-entry. Count ambiguous bars and run a separate sensitivity check for opens beyond target. Define tick rounding per side and adverse slippage before comparing stops.

## Historical evidence and eligibility

The local validated file for NSE-FUT-NIFTY-20261229 contains 6,240 one-minute observations across 17 IST dates from 2 to 25 November 2026. SHA-256 is `5e18ef9f34917d0440edad4ef5f0050c6ff05fd6d6d0a9a6905364a90026b553`. Sixteen dates contain 385 bars and one contains 80. There are 68 zero-volume rows. None occurs in the first 30 observed rows of any date. Observed coverage alone cannot establish tradability.

The 8 November window from 14:20 through the 15:39 bar matches the special continuous session in [NSE/FAOP/76940](https://archives.nseindia.com/content/circulars/FAOP76940.pdf). Tag it separately. Verify each remaining date against the applicable trading calendar and segment schedule. Do not derive square-off from file endpoints. This one contract provides at most 17 or 34 fills under the proposed caps before exclusions. Use it for data and replay checks only.

Obtain multiple complete expiry cycles covering varied market conditions, with earlier warm-up history, multiple forward validation blocks and untouched later cycles. Determine duration by required precision and regime coverage before booking the holdout. Do not treat additional minutes, duplicate Parquet variants or overlapping contract histories as independent days.

1. Archive immutable Upstox OHLCV, optional OI, provider keys, timezone and retrieval metadata, revisions and file hashes. Acquire contemporaneous spread, depth or other execution evidence for slippage calibration. Mark unsupported scenarios explicitly.
2. Retain exchange calendars, special sessions, historical mappings and effective-dated expiry, lot size, tick units, multiplier and margin specifications. NSE has revised [index future tick sizes](https://nsearchives.nseindia.com/content/circulars/FAOP67135.pdf) and [market lots](https://nsearchives.nseindia.com/content/circulars/FAOP61415.pdf). These examples do not establish the applicable values for each sample date.
3. Choose the eligible contract using facts available before that session. Freeze roll and expiry-day policy. Never pick the best-performing or most liquid contract using realized future volume. Keep raw contract prices separate, reset contract-specific state and avoid duplicated exposure on roll dates.
4. Build an expected minute grid by contract and session. Reconcile duplicates, order, missing windows, stale prices, off-grid prices, invalid OHLC, zero volume and missing metadata. Quarantine failures with reasons and retain every date in the coverage report. Do not impute fills or erase a morning decision because a later outage appeared. Mark affected outcomes unobservable and report sensitivity to missing dates.

## Costs and sensitivity

Version the applicable broker plan and exchange and tax schedules by effective date. Verify entry and exit separately against dated contract notes or reconciled examples. Capture brokerage per executed order, exchange fees, applicable regulatory and investor protection levies, STT, GST and stamp duty with correct side, tax base, caps and rounding. [Upstox pricing](https://upstox.com/brokerage-charges/) is a starting reference. Do not apply a current tariff retroactively.

Use side-specific turnover and distinguish fees from spread, impact and slippage. Never deduct slippage twice when it is embedded in fills. Stress worse spreads and adverse fills using documented observations or preapproved assumptions. Vary brokerage and slippage separately, then jointly. Keep statutory obligations at their applicable rates in realistic runs. Report change in expectancy, profit factor, drawdown, fill count and the cost that removes the edge. With fixed fills, additional break-even bps per side = 10,000 × total net P&L / total two-sided turnover. A nonpositive value leaves no positive cost allowance. Re-simulate when fill or size changes.

## Study sequence and leakage controls

1. **Register before inspecting outcomes.** Freeze eligible universe, schedule, hypotheses, baseline, trial budget, contrast order, transaction assumptions, split dates, regime definitions, precision targets, drawdown budget, promotion criteria and failure handling. Archive rejected variants. Multiple testing creates [backtest selection risk](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf).
2. **Chronological development.** Group all observations for an IST date together. Reserve the latest complete contract cycles as a sealed out-of-sample period. Within earlier data train only on the past, validate on the next complete block and advance. Keep overlapping trade outcomes out of adjacent folds. Allow only strictly earlier observations for indicator warm-up. Never randomize rows or use full-history scaling.
3. **Paired ablations.** Compare range × confirmation on the same eligible dates under one preregistered control. Compare stop × target next, then limits, validity and schedule, then sizing and cost stress. Predeclare any cross-stage interactions to revisit. Keep fixed controls across stages to detect interactions. Record all attempts, including discarded ones. Do not optimize each regime separately.
4. **Regime analysis.** Stratify using information available before entry, such as prior completed-session trend, lagged realized volatility and opening gap relative to the prior close of the same contract. Fit thresholds on training data only. Track expiry proximity, special dates and direction separately. Report counts, intervals, losses and contribution by group. Mark sparse groups inconclusive. Full-day trend may only be a labelled retrospective diagnostic.
5. **Lock and verify.** Select for stable net expectancy, drawdown, cost resilience, neighboring settings and consistent forward blocks. Prefer simpler alternatives within sampling uncertainty. Apply a preregistered multiple-comparison correction such as Holm for confirmatory contrasts. Evaluate the frozen finalist once on the sealed holdout. Any change after inspection requires fresh unseen dates.

## Event ledger and reproducibility

Log every setup and transition with run ID, instrument, IST date, strategy and parameter fingerprint, range evidence, direction, source bar IDs, availability, expiry, first eligible open, decision time, status, reason, proposed and actual prices, quantity, cost components and linked trade ID. Keep the provider snapshot, code revision plus dirty diff and untracked hashes, environment, Decimal precision, calendar version, fold and random seed for resampling.

Track unconfirmed setups separately. Assign each emitted signal one terminal result under a frozen event precedence rule. **Filled** links to one trade. **Rejected** means attempted but infeasible, such as invalid gap geometry. **Expired** means the validity deadline passed. **Invalidated** means the premise failed before execution. **Ignored** means policy prevented execution, such as a cap or conflict. Keep temporary blocking distinct from terminal disposition. Quarantine unresolved observations at dataset truncation. Reconcile totals by date and report counts and rates for every reason.

## Metrics and acceptance

Use net currency P&L P per trade after all costs. Report per trade, eligible day, direction, fold, expiry and regime. Include legitimate no-trade days in daily results at zero and keep missing observations separate.

| Measure | Calculation and interpretation |
| --- | --- |
| Expectancy | Mean P, mean P/R using each trade's initial risk, and mean daily net P&L. Use paired daily differences for variants with different participation. |
| Profit factor | Sum positive P divided by absolute sum negative P. Flag no losses separately. Never rank undefined values as superior. |
| Win rate and payoff | Positive trades divided by all fills including flat trades. Average win divided by absolute average loss. Show flat rate and class counts. Missing denominators are undefined. |
| Maximum drawdown | Largest peak-to-subsequent-trough equity decline in currency and percentage of prior positive peak. Include initial capital. Report realized and marked-to-market curves separately with recovery duration. |
| MFE and MAE | Maximum favorable and adverse signed movement from F while exposed, floored at zero. Use highs for long MFE and short MAE, lows for long MAE and short MFE. Report points, currency and R. Include known exit fill, exclude unobserved post-exit movement. Bound ambiguous exit-bar extremes or use finer data. |
| Sample size and uncertainty | Count scheduled, usable, excluded and active dates, contracts, setups, signals, dispositions, fills and independent time blocks. Report median, tails and confidence intervals using contiguous session-block resampling, keeping paired variants and within-day trades together. |

**Proposed gates for approval**

- **Integrity.** Require complete provenance, zero future-data violations, identical repeated results, correct calendar and tick handling, and balanced signal, trade and cost ledgers. Verify prefix invariance, future-data perturbations, incomplete windows, settlement boundaries and edge-case fills. Any failure blocks interpretation.
- **Evidence.** Before opening the holdout, approve minimum meaningful net effect, confidence level, interval width, dependence-aware sample-size plan, minimum regime and cycle coverage, and maximum acceptable drawdown. Estimate required blocks from development variance and dependence. Insufficient precision or coverage yields an inconclusive result.
- **Economic robustness.** Proposed promotion requires the adjusted lower confidence bound for net expectancy above zero, net profit factor above one with observed losses, acceptable drawdown and positive expectancy under the approved adverse-cost case. Require stable forward results and inspect dependence on individual sessions or contracts. A profitable outlier or maximum historical return alone cannot pass.
- **Decision.** Report pass, fail or inconclusive with exceptions and limits. No result authorizes live execution. Obtain separate approval before generating signals or running experiments.

## Decisions still open

Approve the event definitions and schedules, direction and conflict rules, retest tolerance and deadline, delay and retry behavior, risk anchor, ATR variants and warm-up, tick rounding, sizing and margin budget, data exclusions and roll policy. Then freeze the dated cost model, sample requirements, splits, regime thresholds, trial budget and statistical gates. Until those are resolved, no candidate is selected.
