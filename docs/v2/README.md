# QuantEdge AI · Workspace V2 design review

23 December 2026 · offline concept study · baseline 8a8ea06

**Recommendation.** Open on A for a NIFTY Futures session. Keep depth, position risk and data health near the chart. Give B its own space so motion never competes with price inspection. Use C's evidence-linked side panel in Lab, Edge and Journal. Keep V1 available throughout any future migration.

## Run the prototypes

From the Git root on macOS use the command below or open [index.html](../../prototypes/v2/index.html) directly in a modern browser. Keep the sibling scripts and stylesheet together. There is no server, installer, credential, model or market connection.

```sh
open prototypes/v2/index.html
```

The three concept tabs switch views within one local application. The sidebar exposes all seven workspaces. URLs use local fragments. Browser back and forward switch workspaces. Reload resets the prototype. The selector at top right simulates status only. The synthetic label remains visible even when previewing a healthy feed. Stale and unavailable states remove market content. No control submits a decision.

| Concept | Try it | Desktop | Mobile |
|---|---|---|---|
| [A · Terminal](../../prototypes/v2/index.html#terminal) | Zoom, drag, inspect candles, toggle SMA and levels, focus or expand the chart. Inspect a decision. | [Open](screens/terminal.png) | [Open](screens/terminal-mobile.png) |
| [B · Intelligence](../../prototypes/v2/index.html#flow) | Select Banking, follow its aliases, pause the ribbons, open Market detail. Links are simulated associations. | [Open](screens/flow.png) | [Open](screens/flow-mobile.png) |
| [C · Research](../../prototypes/v2/index.html#lab) | Compare equity and drawdown, reset, play, drag the sample cursor and choose a Copilot question. Follow the evidence link. | [Open](screens/lab.png) | [Open](screens/lab-mobile.png) |

All prices, studies, signals, timestamps, books, costs and examples are independent fictional UI fixtures. The chart and records are not reconciled against one another. The unit count is no contract specification. The illustrative curve is independent of the read-only strategy configuration. No claims about historical performance, current markets or available liquidity are made. The sample cursor illustrates replay interaction. Genuine historical replay remains in [V1](../dashboard-v1.md).

## Information architecture

| Surface | Primary question | Interaction and production boundary |
|---|---|---|
| Terminal | What is happening in this contract? | One-minute chart, overlay controls, depth, risk and recent decisions. Reuse V1 navigation and preserve independent transport, history and age gates. |
| Flow | Which entities are related? | Hover, tap or focus and activate a node. Escape clears selection. Desktop shows review groups. Narrow view keeps market, sector and alias layers. Production needs licensed membership and explicit association semantics. |
| Markets | What is the context? | Breadth, sector comparisons, volume and liquidity. Missing classification stays unclassified. No sector inference from the single futures instrument. |
| Strategy Lab | What differs across experiments? | Sample playback, curve selection, cost and fill scenario rows. Real configuration editing, historical run selection and sensitivity results need versioned backend projections. |
| Edge Report | What happened to each idea? | Filter all five dispositions, inspect reasons and latency. Show unavailable excursions when paths are absent. Never count missed signals as realized trades. |
| Trade Journal | What filled and at what cost? | Filter by direction and inspect gross, charges and net. Manual broker records have a separate empty state. No broker API or write operation. |
| AI Copilot | Which record supports the explanation? | Scripted questions link to source panels. Future model access requires separate grounding, privacy and abstention review. No generated calculation or instruction to trade. |

## Visual and accessibility rules

Use system typography, tabular figures, slate surfaces, restrained borders and 8–16 px spacing. Teal identifies terminal controls, blue identifies relationships and violet identifies research. Direction, status and selection have text or symbols in addition to color. Keep the synthetic warning amber. Preserve focus outlines, native controls, dialog dismissal and chart keyboard navigation. Arrow keys inspect, Shift plus arrows pans, plus and minus zoom, Home resets. Motion can be paused. Mobile records become labeled groups. Production acceptance still requires assistive technology, color contrast, touch target, physical device and sustained-load tests.

## Review evidence and scope

- [Architecture, module audit, phased effort and parallel gates](architecture.md)
- [Competitor matrix, licensing and technology decisions](research.md)
- [Backend requirements, definitions and release tests](data.md)
- [Prior connection incident and next test requirements](../reconciliation-review.md)

The architecture, engineering, UX, quantitative requirements, security and browser QA reviews ran independently. The design files are isolated from production. No tracked V1 file changed. The security review led to a persistent synthetic label inside fullscreen. Only local fixture templates enter the prototype. Treat Python responses and model content as untrusted in production. Use schema validation and text nodes, enforce local capabilities and keep mutation authorization separate.

### Reproduce the browser checks

Use the repository Python and installed macOS Chrome. The harness opens a disposable profile and uses the local Chrome debugging socket. It blocks web requests and writes six synthetic screenshots to this directory. It never starts QuantEdge services.

```sh
.venv/bin/python -B prototypes/v2/verify.py
PYTHONDONTWRITEBYTECODE=1 PYTEST_ADDOPTS="-p no:cacheprovider" .venv/bin/python -m pytest -q
```

Chrome verified 1440×1000 and 390×844 viewports, full-page captures, hash navigation, zoom, crosshair, node isolation, motion pause, cursor change, drawdown switching, playback progression, Copilot response, signal filtering, journal details and withdrawal of stale or unavailable market content. No page-width overflow, external page requests or browser errors were observed. A 12-frame sample per concept and viewport showed 17 ms rounded median frame intervals in this environment. This short check cannot establish sustained production throughput. The complete Python suite passed 802 tests.

## Single approval checkpoint

Approve or revise the combined A/B/C direction, the first slice of provider-independent read-only Python projections with a native JS/SVG terminal alongside V1, and the deferral of framework migration, broad universe feeds and model integration. Keep operational reliability rehearsals separate from frontend development. No change to trading permissions follows from a design decision. A genuine connection still needs its own dated preflight, plan and explicit authorization.
