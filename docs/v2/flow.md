# QuantEdge Flow · offline relationships

Open the [private V2 demo](production.md) and select Flow. Four sectors and nine fictional aliases share an invented daily calendar and a separate DEMO benchmark. The dataset stays fixed as the intraday replay advances. Select Banking, choose BNK 01, compare five and ten sessions, then clear the selection. Try the direction filters or press Enter on a node. Escape clears chart selection. Pause freezes decorative motion. The table works without animation.

[Desktop](../verification/v2/flow.png) · [Mobile](../verification/v2/flow-mobile.png)

## What each mark means

- Each hub ribbon groups members by sector. Its width at the hub scales with eligible count. Colour encodes sector identity. Each alias connects to its latest daily direction. Up, flat and down compare the last two closes, before rounding. No link measures fund transfers, order flow or causation.
- Sector breadth is 100 × number strictly up / members with both closes. Flat members stay in the denominator. No eligible members means unavailable.
- Momentum is 100 × (last / first − 1) over the selected window. Relative strength subtracts the benchmark window return in percentage points. Correlation is Pearson’s r on aligned daily simple returns. A positive daily move can coexist with negative momentum or relative weakness.
- Two closes support one return. Three synchronized closes with varying returns permit a correlation calculation, but two return pairs necessarily give ±1. Even the demo’s five and ten returns are descriptive only. No projected performance, triggers or ORB settings derive from this view.

## Implementation and safety

The approved local prototype supplied the SVG design. The [existing reference review](README.md) and [data contract](data.md) guided the grouping and legend. Up, Flat and Down replace subjective alert groups. Python calculates the metrics. JavaScript handles selection, animation and presentation. No third-party charting code or new dependency was added.

The server creates flow/1 on demand from src/quantedge/api/flow.py. Its source digest covers the fictional calendar, membership, prices, benchmark and version. GET /flow requires the existing private capability and a V2 Demo controller. The data is independent of the replay evidence hash, journal and observation server. Switching to Flow pauses playback. The standalone file contains the same precomputed fixture and client with network access disabled.

## Smallest genuine pilot to consider

Use a private, explicitly named basket first. A useful two-sector pilot can use two members per sector and one separate broad price benchmark. This permits mixed breadth within each sector. Eleven synchronized closes for each of the five series support both demo windows, or 55 close observations. Matching the full demo layout takes nine members plus benchmark, or 110 observations. These are minimum input counts for the proposed examples. A basket cannot establish whole-sector or index breadth.

Before acquisition, establish stable IDs and dated symbol mapping, membership and sector classification known at each cutoff, completed-session calendar and timezone, close availability and revision times, currency, comparable split and corporate-action treatment, consistent price or total-return basis, usage rights and source hashes. Do not combine a rolling futures contract with cash constituents without an approved roll and basis methodology. No tick history, depth feed or volume is required for these close-only measures.

The provider-independent engine in src/quantedge/analytics/relationships.py accepts a fixed point-in-time cohort and supplied ordered session dates. A future adapter must enforce these upstream requirements. Rebuild membership at every historical cutoff. Omit missing closes, never forward-fill. Missing observations withhold affected metrics and zero variance withholds correlation. A genuine UI must explicitly show exclusions, missing values, unknown directions and freshness before release.

## Cost and authorization

Public documentation reviewed on 25 December 2026. No credentials, instruments, price files or paid services were requested.

- [Upstox plan limits](https://upstox.com/developer/api-documentation/rate-limiting/) describe a free standard plan covering historical API requests. [Historical V3](https://upstox.com/developer/api-documentation/announcements/enhanced-historical-candle-data-apis-v3/) supports daily candles. Incremental API cost could be ₹0 for eligible privately used series. Confirm actual equity and benchmark coverage, adjustment policy, account entitlement and permitted retention first.
- [NSE Indices](https://niftyindices.com/offerings/data-subscription) offers ongoing and historical constituent products. Obtain a written quote for any missing dated classifications, index membership history and usage rights. No verified all-in price is available. Review [NSE data terms](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_DataUsageandSharingPolicy.pdf) before storage or display. Separate licensing may be needed for wider distribution.
- Keep genuine acquisition and any spend behind separate authorization. This feature does not change NIFTY Futures, Upstox primary selection, observation readiness or paper execution.
