# Dashboard V2 · quantitative display contracts

Design proposal for review. The prototypes use synthetic examples only. Production values must come from deterministic Python calculations. Paths below are relative to `src/quantedge/`. The baseline is the allowlist in `api/dashboard.py`. No endpoint change is required for concept review.

## Common rules

* Key a snapshot by mode, session, contract, source and revision. Include observation time, availability time, coverage, unit, calculation version and reason for missing data. Show IST labels with dated contract identity. Send decimal values losslessly. Replay exposes only values known at its cursor.
* Keep synthetic, historical replay, read-only observation, paper and manually recorded broker records separate. Display transport status, reconciliation status, last trade age, book age and execution eligibility independently. Use an explicit unavailable state for unknown values. An observed zero is meaningful.
* Keep NIFTY Futures as the MVP contract. Sector and stock layers require independently authorized inputs and point-in-time constituent data. Do not infer them from the futures price. Upstox remains primary behind the existing adapters.

## Feature feasibility and evidence

| Display | Deterministic inputs and treatment | Availability |
|---|---|---|
| Terminal candles and indicators | Open-labelled OHLCV with interval, close and availability times. Require complete closed prefixes for derived studies. Reset VWAP at session open. Hide warm-up and zero-denominator values. | V1 emits OHLC. Project validated volume and `analytics/indicators.py` outputs separately. |
| Depth and liquidity | Show ordered prices and displayed quantities by side, spread in ticks using dated terms, and snapshots with explicit age quality. Historical heatmap requires licensed timestamped snapshots, gap masks and compatible price grids. | D5 view in `market_data/projection.py`. Five levels cannot identify hidden liquidity, cancellations or executed flow. |
| Order book imbalance | For identical disclosed level count on both sides use (sum bid units − sum ask units) / total displayed units. Reject invalid, asymmetric or empty inputs. Mark an unknown-age observation accordingly. | New backend statistic. Never use as a fill or freshness test. |
| Position and risk | Distinguish proposal levels from effective fill levels. Show planned and filled risk, margin, quantity and cost assumptions. Stop risk can be exceeded. For estimated unrealized gross use executable bid for long, ask for short, adequate units and validated exchange time. | Use `risk/` and `paper_trading/manual.py` valuation. Withhold the estimate if any check fails. Observation cannot create positions. |
| Breadth | Dated eligible universe, adjusted previous closes and synchronized prices. Report advancing, declining, unchanged and missing counts summing to universe size. Publish coverage and halt classifications. | Requires multi-instrument rights, reference data and coverage policy. |
| Relative strength and rotation | Align sector total-return or price series with a like-for-like benchmark. Compare returns over a disclosed approved horizon. Track change in relative return across comparable windows. | Requires sector series, calendar, adjustments, benchmark and horizon approval. |
| Regime | Versioned classification using only trailing features such as volatility and trend. Display training cutoff, feature coverage and unknown state. | Historical volatility available. Classifier, thresholds and validation pending. |
| Volume | Compare cumulative completed volume with matching elapsed session times on prior comparable dates. Separate shortened sessions, expiry and rolls. Exclude missing observations from baseline with counts. | Single-session totals feasible. Relative measures need deeper history and approved comparability rules. |
| QuantEdge Flow | Each edge needs source, destination, relation type, effective date, weight definition, units and evidence ID. Use membership counts for nested ribbons only if totals reconcile. Use networks for overlapping relationships, heatmaps for signed values and particles only as optional focus cues. | Synthetic only. No inference of capital transfers, cause, or investment recommendations. Provide keyboard-selectable rows and reduced motion. |

## Research, outcomes and attribution

**Strategy Lab.** Bind every run to immutable inputs, strategy version, effective contract terms, charges, fill model, roll policy, capital, data hashes and chronological evaluation split. Replay one approved configuration through `backtesting/engine.py` per sensitivity scenario because changed costs can alter eligibility. Show net expectancy per closed trade, profit factor, win rate, average win/loss magnitude ratio and sample sizes. Use unavailable for undefined ratios. Keep open and unresolved counts visible. Compare equivalent out-of-sample periods and expose rejected runs. `backtesting/accounting.py` computes maximum percentage drawdown from closed-trade net equity. A marked curve requires separate defensible marks.

**Edge Report.** Join by run, signal ID and linked trade ID. Show proposal → manual decision → execution disposition as separate milestones. `paper_trading/lifecycle.py` tracks human decisions. `backtesting/ledger.py` records submissions, blocks, fills, rejections, expiry, invalidation, ignored and unresolved outcomes. A block may be transient. Count unique signals once per cohort and retain reason timelines. A missed opportunity is a review cohort, never an extra fill. Separate human rejection from engine denial. Report decision minus availability and fill minus acceptance only when recorded on comparable clocks. Flag negative or missing intervals.

For filled trades use directional movement from actual entry over eligible observations while exposed. MFE is the largest favorable movement and MAE the largest adverse magnitude, each floored at zero. Report units and sample coverage. Exclude ambiguous partial bars or report bounds. Unfilled proposals require a separate explicitly approved counterfactual entry rule, horizon and costs. Never merge hypothetical excursions or returns with realized accounts.

**Trade Journal.** Filter by source, contract, session, strategy, direction and outcome. Drill into proposal, acceptance time, fills, exit reason, immutable risk and itemized charges. Verify gross less charges equals net. Tick and slippage effects already embedded in fills must not be deducted again. Label the P&L numerator for R and use filled risk as denominator. Require separate evidence, duplicate detection and correction history for manually recorded broker trades. No order or account integration.

**Copilot.** Supply only allowlisted facts tied to revision, record IDs and known-at time. Link every observation to its source panel. Reject unsupported values, mismatched revisions, future records and stale assertions. No trading tools, outbound journal access or generated numerical substitutes. Use deterministic explanation templates before considering model integration.

## Release tests after approval

1. Replay a truncated prefix and compare every visible metric with the same instant in a longer replay. Inject missing minutes, duplicate rows, revisions and a REST gap concealed by stream coverage. All incomplete prefixes must remain unverified.
2. Feed valid D5 with unknown exchange time. Require visible age uncertainty, no executable mark and zero execution eligibility. Repeat after disconnect, restart and stale heartbeat.
3. Exercise short and long positions, insufficient depth, reconciliation errors, zero volume, holiday sessions, changed lot sizes and rolls. Confirm null and zero remain distinguishable.
4. Reconcile unique signal counts, decisions, terminal events, charges, realized equity and journal totals after duplicate deliveries. Verify filtered cohorts cannot change the underlying stored facts.
5. Remove sector membership, leave one benchmark date absent and revise a Copilot source. Require explicit missing coverage or abstention. Verify animations cannot imply a trade, price update or transfer.
