# Dashboard V2 · implementation audit and delivery boundaries

Reviewed the local Product Blueprint v1.8 PDF (especially sections 4 and 12), the source tree at `8a8ea06`, [Workspace V1](../dashboard-v1.md), [reconciliation review](../reconciliation-review.md) and [approval packet](../approval-packet.md). Local main matched its tracking reference at inspection. An unrelated untracked .DS_Store was present. The designs are offline demonstrations. No connection, execution or migration is approved by this audit.

## Existing capabilities and gaps

Paths are relative to `src/quantedge/`.

| Area | Reuse | Gap or boundary |
|---|---|---|
| Market data | `instruments/`, `market_data/{quality,parquet_store,pipeline}.py`, provider adapters and contract verification | Keep NIFTY Futures as the paper instrument and Upstox as primary provider. Preserve distinct underlying, analysis and contract identifiers. One contract cannot establish cross-market breadth. |
| Terminal | `api/view.py` local SVG, zoom, pan, crosshair, overlays, keyboard controls and replay. `api/dashboard.py` local server and allowlisted snapshots | V1 embeds JS, CSS and markup in Python. Separate V2 assets only on approval. Retain V1 as fallback. Full snapshots and chart redraws need profiling before expanding to many series. |
| Observation | `api/{observe,observation,reconciliation}.py`, `market_data/{observation,projection,depth}.py` | Genuine D5 receipt documented. Continuous history remains unverified. Envelope, last trade and receipt times cannot establish exchange book age. The next test must keep ORB and execution disabled. |
| Strategy Lab | `strategies/orb/research.py`, `backtesting/{engine,ledger,accounting,costs}.py`, `risk/`, `api/history.py` | Research-only ORB, replay, effective-dated costs, sizing and realized drawdown exist. V1 exposes a demo summary. No general experiment browser or approved live strategy. |
| Edge Report | `backtesting/ledger.py`, `paper_trading/{lifecycle,replay,manual}.py` | Join proposal, decision, terminal disposition and fill by stable IDs. Existing display events lack the necessary links. Persist decision timestamps and reasons before aggregating latency or missed opportunities. Separate hypothetical outcomes from fills. |
| Journal | `paper_trading/journal.py` and replay reconstruction, V1 trade filters, cost and risk detail | Current workflow is session based. Require a separate provenance-tagged, manually recorded broker ledger, deduplication and reconciliation before any cross-source reporting. No account API required. |
| Intelligence and Flow | `analytics/{aggregation,indicators,session_statistics}.py` provides OHLCV, VWAP, ATR, historical volatility and session measures | No production breadth, relationship graph, regime classifier or explainable watchlist scoring pipeline. Show unavailable when inputs lack coverage. |
| Copilot | Existing deterministic facts and reason codes | No production retrieval or model integration. Begin with cited local explanations tied to snapshot revision, source, timestamp and algorithm version. Require abstention for missing evidence, no writes, no outbound private data. |

## Proposed interface after approval

Keep the modular monolith. Providers feed normalized observations, deterministic Python services derive facts and a read-only projection supplies the browser. Preserve loopback binding, private capabilities, same-origin controls, CSP, no-store headers and revision checks. Never put credentials, provider payloads or journals in static assets. Keep V1 endpoints unchanged. Start with a versioned read-only projection and compatibility fixtures. Never expose simulation actions in observation mode.

* **Market** — Include instrument, contract validity, session timezone, interval open, close, known-at time, source mode and individual freshness fields. V1 candle serialization omits volume. Add validated volume and Python-derived indicator series with null warm-up values. Map stale, disconnected and missing separately. Show no substitute values.
* **Research** — Return run ID, source hashes, strategy and economics versions, costs, slippage assumptions, point-in-time holdings, realized equity and drawdown. Distinguish realized and marked curves. Run sensitivity only over explicitly supplied scenarios. Reveal results only at their simulated availability time.
* **Edge** — Define excursion horizon, side, reference price, quantity, fees and ambiguous intrabar policy before MFE/MAE. Use proposal-to-decision and decision-to-fill as separate intervals. Report cohort counts and unresolved observations. A rejection is not a realized loss or gain.
* **Intelligence** — Breadth requires point-in-time membership, advances, declines, unchanged and missing coverage. Rotation and relative strength need aligned sector and benchmark histories, corporate actions and approved horizons. Regime needs a versioned past-only method. Liquidity and imbalance require consistent bid/ask sizes, levels and timestamp quality. D5 alone cannot reveal cancellations or actual capital movement. Volume comparisons require comparable sessions and roll handling. Require entitlements for every series.
* **Flow** — Bind each edge to a documented relationship, units and as-of time. Use membership links or computed associations with provenance. Do not infer money transfer or causal direction. Reserve synthetic examples for a visibly distinct offline mode.

## Parallel roadmap and estimates

Planning ranges are engineer-days for one experienced contributor per stream. They exclude provider response time, data procurement, approval delays and validation over multiple expiry cycles.

| Priority | Stream and scope | Estimate | Exit gate |
|---|---|---:|---|
| P0 | A · Recheck dated contract, exchange session, clock, isolated runtime, plan digest and supervisor. Rehearse session start, late first update, minute transition, stalled REST, gap and shutdown offline. | 2–4 | Separate authorization before supervised D5 and every required REST check, with evidence and clean cutoff. No retries added. |
| P0 | B · Isolated synthetic prototypes, accessibility and browser checks | 2–4 | Select design and frontend approach before production work. |
| P1 | Shared · Versioned read models and synthetic compatibility fixtures | 3–5 | V1 unchanged, schema tests, no future leakage or cross-mode state. |
| P1 | B · Terminal, replay, layouts, stale handling and responsive regression | 6–10 | Compare desktop/mobile behavior, keyboard navigation and measured render cost with V1. |
| P2 | A · Journal and Edge projections, provenance and excursion definitions | 5–9 | Reconcile counts to source events, preserve missing data and replay determinism. |
| P2 | B · Lab comparisons, journal and Edge views against accepted fixtures | 6–10 | Reconcile figures to Python results and test negative cases. |
| P3 | Independent discovery · Licensed universe, Flow and intelligence feasibility, cited Copilot evaluation | 5–9 | Evidence and privacy review before implementation estimates or new services. |

Track A owns provider, reconciliation and domain code. Track B owns isolated presentation assets and browser tests. Assign one owner to shared schemas. Keep design work independent of live testing.

**Separate paper gate.** Require verified dated contract specifications, calendars, margin and funding, approved risk limits, reconciled tariff evidence, slippage evidence, longer historical holdouts, verified fresh depth strictly after acceptance, sufficient size, expiry enforcement, outage policy and restart drills. Missing prerequisites prohibit live paper execution. Genuine observation does not confer execution authority. Broker order routing remains outside scope.
