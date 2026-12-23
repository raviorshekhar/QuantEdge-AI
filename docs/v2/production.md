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
