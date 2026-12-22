# QuantEdge AI · supervised paper pilot readiness

**Historical assessment of the legacy monitor.** For the current Interactive
Workspace V1 see [acceptance and screenshots](dashboard-v1.md), the
[operator runbook](controlled-observation.md) and [approval packet](approval-packet.md).
Legacy test counts and controls below describe the earlier checkpoint.

**21 December 2026 · GO for offline engineering. NO-GO for live paper operation.**

The local simulation can reproduce an approved research decision, record a
manual action and reconcile its accounting after restart. Human acceptance
cannot reliably coincide with the research opening print. No production
transport, entitlement verification, account evidence or live rule approval
was supplied. No real-order route exists.

## Baseline and independent acceptance

Main and the live remote matched 709aae40860e32b6fbf4af92ee45ea43d0d60502.
The initial working tree had three tracked and twelve untracked infrastructure
files. Sorted path and SHA-256 manifest digest
edca0daf101aa74aa6b2d91a637e45833b485378cc515e7dcd779a36748deacf.
No AGENTS.md was found. Blueprint v1.8 and the approved ORB research plan
remain authoritative. Six independent reviewers used that snapshot before
edits. Lines below identify the **original** reproductions under src/quantedge.

| Reviewer and severity | Evidence | Resolution |
|---|---|---|
| Architecture · High | paper_trading/replay.py 93–122 and 194–195. Redeliver one quote across a closed minute. Repeated transport transitions shared one key. | Compare immutable quote identity before applying bars. Distinguish outage kinds. Halt on conflicting prices and preserve causes. |
| QA · High | paper_trading/replay.py 74–84, 124–129, 152–182, 198–201. Expired acceptance, invalid inputs or duplicates allowed a clock reversal. Revised bars remained actionable after restart. | Persist receipt time even on errors and duplicates. Quarantine revisions and fill disagreements durably. Independent QA reran five additional backdating probes after fixing them. |
| Security · High | market_data/providers/upstox_stream.py 58–60, 97–118. Invalid renewal retained access. Exception details could disclose a signed URL. | Revoke first, isolate provider errors and preserve caller failures. Independent verification covered renewal and signed URI handling. No credentials accessed. |
| Security · Medium | paper_trading/journal.py 33–37, 57–63 and replay.py 131–133. Insecure local files and free-form reasons. | Reject shared permissions, symlink and hard-link targets. Restrict decision reasons. Use a trusted private directory. Production dependency pinning and audit remain pending. |
| Market data · High | market_data/live.py 162–181, 209–210, 252–255 and providers/upstox_stream.py 26–33. A pre-close request, closing heartbeat or expiry overlay could release incorrect state. | Require request provenance on the wire, wait for final history and block ambiguous expiry status. Fractional counts are rejected. See [protocol evidence](provider-verification.md). |
| Quant · High and Medium | backtesting/engine.py 203–217 and replay.py 238–241. Slippage moved a stop-boundary open back into valid geometry. Accounting accepted altered off-grid references and drawdown. | Require raw and filled geometry for economic runs, preserve legacy behavior, reconcile references and drawdown. Explicit timestamped invalidations available. Long and short boundary regressions passed. |
| UX · Medium | api/dashboard.py 123–126, 145–161, 201–218 and api/monitor.py 18–33. Mobile clipping and ambiguous planned vs filled risk. | Responsive rows and charts, charge legs, timestamps, estimated risk, realized P&L and exposed outage warnings. |

Residual engineering limits include single-session recovery and replay cost
linear in journal size for every dashboard refresh. Startup now reads a single
verified batch snapshot. Benchmark sustained authorized traffic before pilot.
The database is local and unencrypted. File integrity checks detect corruption
but cannot establish trust in an adversarial file or prevent rollback to an
older copy. Use one protected active file and one writer.

## Verification and startup

Python 3.12.16 on the project virtual environment. Baseline 570 passed.
After integration **622 passed**, including 71 targeted feed, paper, journal
and stress cases. No skipped or weakened tests. The full run required
loopback bind permission. Legacy comparison matched 512 combinations.
Previously verified 5,985 prefix comparisons over the 17 local dates.
No profitability or actual execution-quality inference follows.

- Chrome 159.0.8154.110 in an isolated profile. Tested 1380px desktop and
  390px mobile with synthetic data, including loading, empty, disconnected,
  error, pending, rejected, exposed, stale and closed states. The compact
  panels now fit 331px rather than overflowing at 490–979px.
  Screenshots show [desktop exposure](verification/open.png),
  [stale exposure](verification/stale.png), [settlement](verification/closed.png),
  [mobile exposure](verification/mobile-open.png) and [mobile settlement](verification/mobile-closed.png).
- The [wire probe](provider-verification.md) used the official generated
  V3 schema with synthetic binary messages. Normal status reached FRESH,
  the expiry conflict halted and four incompatible frames were rejected.
  Authentic recorded messages remain unavailable. No live handshake occurred.
- [Stress tests](../tests/integration/test_session_stress.py) use artificial
  385-minute long and 80-minute short sessions. They exercise reordered
  history, duplicates, missing bars, auth loss, resubscription, open-position
  restart and delayed final history. Exactly one entry and exit reconciled
  to the backtest and dashboard. Cutoff equality suppressed the setup.
  Other suites cover token expiry, atomic rollback, quarantine and late input.
- From the Git root run `.venv/bin/python -m pytest -q`, then
  `.venv/bin/python -m quantedge.api.monitor --sample`. Open the printed
  loopback URL. This ten-bar sample shows the chart only. Stop with Ctrl+C.
  For a private existing simulation use `--journal outputs/replay.sqlite`.
  [Operator guide](paper-mvp.md) covers creation, configuration and restart.
  No live switch or secret is required.

## Decision request · manual simulation only

Keep research ORB v1 unchanged. First 15 completed minutes, strict outside
close, opposite boundary stop, filled 2R target, one fill, one-minute
exclusive expiry, no retry. Historical equal-time next-open simulation
is optimistic. Explicit cancellation before a fill takes precedence.
The following separate manual policy is proposed for approval only.

1. Publish after the later of completed confirmation and verified receipt.
   Show the original expiry and record human acceptance or rejection.
   No new expiry on reconnect. Reject late, invalidated or missed setups.
2. Freeze whole-lot quantity using prior equity, intended levels, known dated
   margin, reserve, budget and estimated friction at acceptance. Require one
   flat account, unused capacity and verified dated calendar and economics.
   Never resize from an observed fill.
3. Use the first eligible fresh executable offer for buys or bid for sells
   strictly after acceptance and before the original expiry and cutoff.
   Require sufficient displayed size, valid tick geometry and a trustworthy
   source clock. Reject missing depth or a failed first opportunity without
   retry. LTPC alone is insufficient. Count spread once and require approved
   adverse residual slippage. Recheck risk and affordability without resizing.
4. Keep the opposite stop and recompute 2R from the simulated fill. Use only
   post-fill evidence, never the pre-entry part of that minute. Apply adverse
   gaps, stop-first ambiguity handling and mandatory dated liquidation.
   If evidence is unavailable, freeze entries and flag unresolved exposure.
   Do not manufacture an exit. Require human review and verified recovery.
5. Independently executed broker trades, if voluntarily supplied in redacted
   form, belong in a separate reconciliation record. Match by contract,
   side, time and quantity. Compare timing, price, charges and P&L differences
   without overwriting simulations or linking an order interface.

## Pilot gates in order

- [ ] Confirm the [dated evidence register](research/evidence-checklist.md),
  roll mapping, account constraints, fees, margin, calendar and price grid.
  Dated public circulars are available. Instrument and account evidence,
  executable depth, slippage calibration and multi-expiry holdouts are incomplete.
- [ ] Approve the manual policy, exposure reconciliation, clock tolerance,
  freshness limits and reconnect schedule. Implement and independently verify
  the separate manual workflow before enabling it.
- [ ] Confirm private single-user rights under the [Upstox policy](https://upstox.com/developer/api-documentation/api-usage-policy/).
  Do not share provider data or expose the dashboard externally. Review
  runtime dependencies, local credential boundary and restricted read-only client.
- [ ] Obtain separate authorization for the [controlled connectivity checklist](provider-verification.md).
  Verify real status, subscription, heartbeat, expiry, reconnection, clock
  ordering, depth and completed candle parity. Stop on any discrepancy.
- [ ] Rehearse disconnect and restart with an open position on authorized
  recordings. Require one NIFTY futures contract, one approved strategy,
  one simulated position, a named operator and independent ledger sign-off.
- [ ] Resolve every Critical or High issue and request final pilot activation
  separately. Stop on stale data, ambiguous state, evidence conflict or journal
  failure. No broker orders or credentials in chat, logs or Git.

The [research rationale and licensing record](research/mvp-evidence.md)
covers LEAN, Backtrader, execution modelling and ORB studies. Reuse the
deterministic risk and accounting path and transparent explanations.
No competitor implementation, Edge Report expansion or new optimizer was
introduced. Git history records the accepted checkpoint and its exact paths
with `git show --name-status --format=fuller HEAD`.
