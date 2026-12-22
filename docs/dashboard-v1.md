# QuantEdge AI · local workspace V1

Private, single-user paper simulation. Live data and broker execution are disabled.
Never forward the local port or share the launcher, session credentials or provider data.

## Start

From the Git root with the existing Python 3.12 environment, start one mode.

```sh
.venv/bin/python -m quantedge.api.monitor --demo
.venv/bin/python -m quantedge.api.monitor --history /private/path/session.parquet --date YYYY-MM-DD
.venv/bin/python -m quantedge.api.monitor --sample
```

The demo, history and journal commands print a private launcher file URL. Open that file
locally, then select **Open private QuantEdge workspace**. Use the launcher again
if loading the bare loopback URL denies access. The capability is removed
from the visible fragment immediately and held in same-origin tab session
storage for refresh. It is a temporary local simulation credential. Use a
trusted browser profile and close its tab on exit. Stop the server with Ctrl+C.
The sample is a read-only chart fixture with no decisions. The existing
`--journal` command is a read-only view of a compatible paper session.

Only one workspace process may own a state directory. A changed run or
journal blocks stale operations. Stop the previous process before recovery.
Preserve incompatible earlier journals and use a new private --state directory.

Synthetic demo state and historical progress are managed by the backend.
The private state directory defaults to `~/.quantedge/offline`. Use
`--state /private/path` to separate rehearsals. The browser remembers display
preferences and the current page per origin. A new port is a new origin.
No financial inputs, credentials or position records go into localStorage.

## Interactions

- **Workspace** · Start paused. Play advances the backend replay clock.
  Speed is a polling target, constrained by response time. Each demo tick
  advances a simulated second. A history tick reveals one more completed
  minute. Stepping and fast-forwarding can consume the original expiry.
  Playback pauses when the browser tab becomes hidden. Drag horizontally
  to pan after zooming. Use the wheel, zoom controls or keyboard and inspect
  candles by pointer, touch or arrow keys. The chart follows the latest
  bar unless panned. Fit session displays the revealed prefix.
- **Decisions** · Only the synthetic exercise allows decisions. Review
  the timer, proposed levels and risks, then select Accept or Reject.
  Acceptance alone does not guarantee a fill. The server controls time,
  depth, sizing and execution. The dashboard displays the backend valuation
  source and stops showing estimated unrealized P&L when the mark is stale.
  Recovery reopens current simulation evidence. Reset requires two clicks
  and is unavailable with an open position. Never repeat an unconfirmed
  decision before checking the backend state.
- **Journal** · Filter by side and exit reason or search for ID text.
  Open Trade details to inspect entry and exit costs, gross and net realized
  amounts. The current single-session experiment allows at most one trade.
- **Strategy** · Read the approved research hypothesis and jump back to
  inspect the active proposal. No parameter changes are enabled.
- **Backtesting** · In the demo, finish the replay to compare the server's
  research simulation with the manual exercise. The comparison is withheld
  until the end. Synthetic observations cannot establish performance.
  Historical mode reveals only authorized local prices. It cannot certify
  execution conditions or supply missing economics.
- **Settings** · Toggle overlays and compact chart height or choose a
  playback speed. These are presentation preferences only.

## Implementation decision

This iteration keeps the existing Python modular monolith and a small
same-origin interface. Browser code performs rendering and interaction.
Python calculates all trading values. All static assets are delivered
locally. There is no external chart service, CDN, npm installation,
third-party script, order route or independent financial implementation.
The following official references were evaluated for V1. None of the
candidate JavaScript packages or their transitive dependencies were adopted.

| Candidate | License and security implications | Decision |
|---|---|---|
| [React](https://github.com/facebook/react/blob/main/LICENSE) | MIT. Retain applicable copyright and permission notices. A migration adds runtime and renderer dependencies. | Reconsider when the number of coordinated components makes DOM updates hard to test. |
| [TypeScript](https://github.com/microsoft/TypeScript/blob/main/LICENSE.txt) | Apache 2.0. Review license and notice obligations for redistribution. Compiler and definition packages require build-time review. | API typing could reduce integration defects. Defer adding a compiler toolchain for this single view. |
| [Vite](https://github.com/vitejs/vite/blob/main/LICENSE) | MIT. Build plugins, dev-server access, package lifecycle scripts and bundled dependencies expand the audit scope. | Avoid a second local server and keep the protected loopback origin as the sole request boundary. |
| [TradingView Lightweight Charts](https://tradingview.github.io/lightweight-charts/docs) | [Apache 2.0](https://github.com/tradingview/lightweight-charts) with attribution and NOTICE requirements including the TradingView link. A financial charting library confers no data rights. | Use original SVG with browser-native events for a single session. Benchmark larger histories before revisiting. |

Before any adoption, pin an exact release, inspect its license and notices
and those of its dependency tree, verify integrity and advisories, review
build scripts, test offline behavior and CSP compatibility and deliver
audited local assets. This evaluation is not clearance for a future package.

[TradingView Bar Replay](https://www.tradingview.com/support/solutions/43000474024-how-do-i-turn-bar-replay-on/)
informed transport controls and adjustable replay speed. [Kite Marketwatch](https://kite.trade/docs/kite/marketwatch/)
informed compact quote context. The workspace uses its own layout, labels,
icon paths, palette, SVG and chart interaction code. No third-party branding,
assets, source or trading functionality was copied.

## Security, operations and evidence · 21 December 2026

The [OWASP CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
informed strict origin checks and explicit authorization headers. The
[Python HTTP server](https://docs.python.org/3.12/library/http.server.html)
is used on IPv4 loopback in a trusted local profile. It is unsuitable
for deployment as a multi-user or public service.

Only interactive demo and history use the temporary per-process private
capability. The launcher is owner-only, and the fragment never enters HTTP
request paths. The page immediately removes the fragment. Use one operator,
one process and one tab per state directory. Session storage is readable
to same-origin scripts. Keep browser extensions and local users trusted.
Legacy journal and sample views remain read-only and loopback-only.

The server validates the host, origin, request type, size, command, revision
and signal identity. No order size, price, timestamp or financial settings
are accepted from the browser. Repeated requests with a stale revision fail.
A lock serializes commands. No action can activate a live mode. The synthetic
clock only moves on explicit user actions or active playback. The initial
16 bars include the first proposal, so the user can decide immediately.
Reset retains the prior simulation's SQLite file. Keep local data private.
The historical mode requires a continuous, single-contract IST day and
persists a cursor bound to its content. It reveals completed rows only.
It cannot identify missing leading or trailing bars without a verified
calendar. Never treat an observed playback span as approved trading hours.

### Browser acceptance

Headless Chrome with an isolated profile exercised the private launcher
and the actual HTTP API. Verified navigation, 5× speed, play and pause,
step, reset confirmation, reject, accept, countdown, position and risk,
reload, journal recovery, stale valuation, zoom from 47 to 33 candles,
crosshair OHLC changes, drag pan, latest, finish, filter and clear, trade
detail and matching backend net P&L. Browser widths were 1,380 and 390 px.
A separate 80-row synthetic historical file resumed at row 34 after a
process restart, finished at 80 and reset to one. No real quotes appear
in the screenshots. A private backend-only check also replayed the local
2 and 8 November files through 385 and 80 rows, respectively.

[Setup](verification/workspace/pending.png) · [Open](verification/workspace/position.png) ·
[Mobile](verification/workspace/mobile-position.png) · [Zoom and pan](verification/workspace/pan.png) ·
[Stale](verification/workspace/stale.png) · [Rejection](verification/workspace/rejected.png) ·
[Completed](verification/workspace/finished.png) · [Trade detail](verification/workspace/journal.png) ·
[Mobile journal](verification/workspace/mobile-journal.png) · [Strategy](verification/workspace/strategy.png) ·
[Backtest](verification/workspace/backtesting.png) · [Settings](verification/workspace/settings.png) ·
[History player using synthetic input](verification/workspace/historical-synthetic.png).

### Dependency review

The shared development environment passed pip check. A read-only scan of
the [PyPI release metadata](https://docs.pypi.org/api/json/) for 41 installed
public packages returned active advisory records for filelock 4.2.12.
It is outside the application runtime dependency tree. The shared environment
was left unchanged. Investigate or isolate the unrelated tools that depend
on it before relying on that environment for sensitive work.

The [runtime version list](../requirements-runtime.txt) reflects the 14
direct and transitive application dependencies on this Python 3.12 macOS
snapshot. Installed those exact public wheels in a disposable environment.
pip check and a synthetic accept, finish and recover smoke test passed
without filelock. The version list is platform-specific, without artifact
hashes. Recheck advisories, provenance and hashes before deployment.
No JavaScript packages or runtime dependencies were added.

See [manual execution](manual-execution.md) for the offline limits, depth
protocol and separate connectivity authorization. [Financial evidence](research/evidence-update.md)
remains incomplete. Synthetic fixture numbers are not approved settings.
