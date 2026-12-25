# Workspace V2 · offline production milestones

## Phase 1 · opt-in shell and display boundary

Use the existing Python 3.12 environment and installed QuantEdge runtime from the repository root. No Node service or remote assets are needed.

```sh
.venv/bin/python -m quantedge.api.monitor --v2 --demo --state "$HOME/.quantedge/v2-demo"
```

Open the temporary file URL printed in your terminal and choose **Open private QuantEdge workspace**. Do not share that file or its URL. Keep the server bound to loopback. Stop with Ctrl+C. Omit `--v2` for the [V1 fallback](../dashboard-v1.md). Separate state folders isolate sessions. Never open the same state folder in two processes. The existing observation launcher remains independent.

The V2 server opts into a fixed package manifest and a versioned allowlist. It always requires a capability for snapshot and controller requests. It retains the V1 origin, CSP, revision, action and signal ID checks. UI-only preferences and the temporary local capability remain scoped to the browser tab and origin. This is for a trusted local profile.

Both successful GET /snapshot and POST /action return schema_version 2 for this launcher. Modes are demo, history, sample and journal. No observation mode is accepted. The series map uses complete 1m, 5m and 15m groups anchored to the first visible source minute. An imported slice may start after market open. Only the backend may verify an opening range. All prices and currency amounts retain Decimal strings. Missing values stay null. Exposure and outcomes remain simulated.

Phase 1 passed 24 focused and 817 complete tests. Independent Chrome checks used a temporary synthetic session at desktop and mobile viewport sizes. They covered all routes, navigation, desktop resizing and accessible control names. Security review found no Critical or High issues. See the [data contracts](data.md) for future projections.

## Phase 2 · integrated trading terminal

The private server is the source of truth. The browser draws the returned series, marks, range and proposal or filled levels. It cannot submit a price, quantity, clock, risk setting, arbitrary path or broker instruction. The history and demo controllers accept only their existing action sets. Use the same local launcher procedure for these additional modes.

```sh
.venv/bin/python -m quantedge.api.monitor --v2 --sample
.venv/bin/python -m quantedge.api.monitor --v2 --history "$PARQUET_PATH" --date "$IST_DATE" --state "$HOME/.quantedge/v2-history"
.venv/bin/python -m quantedge.api.monitor --v2 --journal "$PAPER_REPLAY_PATH"
```

Supply an existing validated single-contract minute file and YYYY-MM-DD IST date for history. Journal mode expects a compatible PaperReplay journal. Use the original demo state directory with `--demo` to resume a manual simulation. Live credentials have no role in these commands.

1. Start the synthetic demo. The clock starts paused on a pending signal. Inspect ORB and proposed levels. Select 1m, 5m or 15m. Only complete intervals appear. Use the wheel or +/- to zoom, drag or Shift+arrows to pan, arrows to inspect and Home to reset the viewport. The opening band identifies the window retrospectively after confirmation. Price levels never extend backward over pre-availability bars.
2. Accept or reject only inside the simulated decision panel. Acceptance records the human choice. The existing engine applies subsequent synthetic book evidence. Demo depth has one level. The panel can render five levels when supplied. The separate observation tool remains unchanged and is not a V2 data source. REST status is explicitly inapplicable offline.
3. Advance one simulated second or one minute, fast-forward 30 minutes or finish the session. A historical tick advances one completed minute. Playback speed is a target constrained by response time. Navigation and hidden tabs pause playback. Advancing can expire pending signals. Stale books withdraw depth and unrealized valuation. The screen retains position risk where supported.
4. Inspect the closed trade in Journal, recorded events in Edge Report and independent demo comparison in Strategy Lab. The backend's research model uses optimistic next-open fills. Never interpret synthetic results as market evidence. Flow and Markets state available coverage. Copilot links to records only. See [the next-phase handoff](next-phases.md).
5. Reset requires two clicks and is blocked with an open position. Recover reopens the controller's saved state. A failed action is never automatically retried. Refresh and inspect recorded decisions before any further action. Reopen the private launcher if access expires. The backend retains exclusive state ownership.

### Verification

Run from the Git root. Chrome verification uses installed macOS Google Chrome, local loopback, disposable profiles, synthetic SQLite and Parquet inputs and local browser debugging pipes. It regenerates only synthetic screenshots.

```sh
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q
PYTHONPATH=src .venv/bin/python -B scripts/verify_workspace_v2.py
```

| View | Desktop | Mobile viewport |
|---|---|---|
| Pending signal | [Open](../verification/v2/pending.png) | [Open](../verification/v2/pending-mobile.png) |
| Simulated position | [Open](../verification/v2/position.png) | [Open](../verification/v2/position-mobile.png) |
| Closed trade | [Open](../verification/v2/journal.png) | [Open](../verification/v2/journal-mobile.png) |

A local 12-read sample measured median controller read plus serialization at 0.71 ms pending, 0.69 ms immediately after acceptance and 16.59 ms after all 385 demo bars. The last response was 134,727 bytes including the V1-compatible candle list. These measurements exclude rendering and transport. Profile longer sessions before increasing polling cadence or adding series.

Phase 2 passed 73 targeted and 819 total tests. The documented CLI was checked with disposable demo and sample launches, access denial without a capability, 0600 launcher permissions and removal on exit. Chrome checks at 1440×1000 and emulated 390×844 verified navigation, control names, collapse, desktop resizing, ORB toggle, timeframes, keyboard crosshair, zoom, acceptance and rejection, mark withdrawal, expiry, reset, playback, research summary, journal inspection and synthetic Parquet recovery. A separate browser fixture exercised all five displayed depth rows and their removal on staleness without changing replay inputs. No external page requests or script errors were observed. Independent review identified a background-read collision with actions. Controls now lock during reads and writes. Final review found no remaining blocking issue. These checks do not certify full accessibility compliance, physical devices or live feed readiness.

## Phases 3–5 · first offline slice

See the [analysis milestone](parallel-milestone.md) for the implemented subset and remaining gates.

## Blueprint v1.8 Phase 4 · unified session plan

Use a single workspace entry point with an explicit mode and a fresh local capability per session. A future mode chooser may request a new process, never upgrade the current server. End the active session, dispose its chart, in-flight requests, capability and client cache, then open the independently authorized launcher. Share presentation components and typed display fields only. V1 remains available. Today the two launchers are separate and the paper route stays absent.

| Mode | Permitted source and actions | Boundary |
|---|---|---|
| Offline Replay | Existing private V2 replay, research analytics and simulated fixture decisions | One local state lease, no provider or account connections |
| Live Observation | Approved, supervised, time-limited V2 trial with REST-verified chart and indicative depth | GET-only observation server, no replay controls, LLM, mutations or paper state |
| Paper Trading | Future independently authorized session with fresh post-acceptance book evidence, approved economics and journal recovery | Locked. No shared capability, observation-to-paper promotion or broker path |

Before shipping a common launcher, test that an old capability fails in the next mode, switching clears visible data, a failed switch stays disconnected, and paper controls cannot be mounted through URL changes or a replay action. See [five-minute gates](../observation-reliability.md).
