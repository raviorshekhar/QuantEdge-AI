# Market evidence and numerical approval packet

**22 December 2026 IST · Both decisions pending.** Public evidence reviewed on
21–22 December. No account access, verified entitlement or real-feed measurements.
All figures below are reference evidence only. No financial defaults are approved.

## A · Supervised read-only observation

Only section A needs approval for an observation test. Missing margins, tariffs,
historical datasets and proof of executable quote age do not block private
observation. Use the [runbook](controlled-observation.md) after explicit approval.
Record the following in a private review record. Leave secrets out of this record.

| Required before connection | Evidence or decision to supply |
|---|---|
| Owner and scope | Approver, operator, date, reviewed build and isolated environment. Authorize a single NIFTY futures instrument, private loopback display and sanitized diagnostics only. Name the operator responsible for stopping the test. |
| Dated identity | Both original source names, as-of date, SHA-256 hashes, matched rows, symbol, full key, exact IST expiry, exchange token, lot in units and price tick in rupees. Manually sign off the match below. Hashing alone cannot validate a match. |
| Access | Confirm active account, market-data API and NSE F&O access, available WebSocket capacity and private-use rights. Confirm actual full D5 entitlement during the test. Reject downgraded data. |
| Window | IST trading date, regular session boundaries, special or expiry restrictions, approved start and hard end, credential expiry, maximum clock error and evidence of clock synchronization. Avoid auction and uncertain expiry periods. |
| Network policy | Verified exact WebSocket host, TLS trust, byte cap, connect/read and stream-silence deadlines, permitted retry count, delay and total duration. Specify units and the stop action. Never copy a placeholder hostname or follow an unapproved redirect. |
| Optional candles and research | Explicitly permit or decline same-key [intraday minute GET](https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data/), including request frequency within provider limits. For ORB specify verified session open and research cutoff. Missing contiguous opening candles prevent a research signal. |
| Privacy and stop | Record retention scope, duration and deletion owner. Keep credentials, signed URLs, feed data and private screenshots out of logs and Git. Stop on authorization, clock, schema or identity failure. Confirm no paper mutations. |

Approval wording to complete privately — “I authorize only the supervised
read-only observation described in record ___ for build ___ and window ___ IST.
One-key intraday GET is permitted / excluded. Stop at the earliest applicable
limit. No paper execution, broker orders or subsequent sessions are authorized.”

Prefer the [Upstox Analytics Token](https://upstox.com/developer/api-documentation/analytics-token/)
for least privilege. Upstox lists WebSocket and Historical Data without a
static IP, permits GET only and excludes order operations. After approval the
operator checks Developer Apps → Analytics and the displayed expiry. The
credential can last a year. Apply the earlier approved local end regardless.
[Generating a replacement revokes the previous token](https://upstox.com/developer/api-documentation/announcements/analytics-token/).
Coordinate ownership before generating or revoking anything. Never share the
token or paste it into chat. Actual availability and D5 access remain unverified.
Do not fall back to a broader credential if the grant fails.

Each [V3 authorization](https://upstox.com/developer/api-documentation/get-market-data-feed-authorize-v3/)
returns a single-use socket URL. A reconnect within approved bounds requires
a new grant, subscription and status/snapshot handshake. No silent renewal.

### Contract and entitlement checks

- [NSE NIFTY futures terms](https://www.nseindia.com/products-services/equity-derivatives-nifty50) use FUTIDX, NIFTY and a monthly expiry on the last Tuesday, adjusted to the prior trading day for a holiday. [2026 holidays](https://nsearchives.nseindia.com/content/circulars/FAOP71777.pdf) support 29 December as the calendar candidate. The existing November file covers one internal contract. Neither its identifier nor a calendar calculation establishes today's provider key.
- Obtain the [NSE contract master](https://www.nseindia.com/all-reports-derivatives) named NSE_FO_contract_ddmmyyyy.csv.gz for each relevant date and the [Upstox beginning-of-day NSE JSON](https://upstox.com/developer/api-documentation/instruments/). Match NSE_FO, future, underlying index and exact local expiry to exactly one active contract. Require NSE FUTIDX NIFTY and Upstox NSE_FO FUT on the NIFTY index. Reject options and other underlyings. Verify trading symbol, daily exchange token, lot, price-tick conversion and quantity units. Retain the full instrument_key with dates and source hashes. Reject ambiguous or expired mapping. Exchange tokens can be reused. Never infer November terms from December data.
- [NSE 70616](https://nsearchives.nseindia.com/content/circulars/FAOP70616.pdf) documents transition to 65. The earlier local review found 6,172 positive volumes and 6,240 positive open-interest values divisible by 65. Multiple price grids fit. For November verify the official October month-end index close, for December use November month-end, plus amendments to [NSE 67135](https://nsearchives.nseindia.com/content/circulars/FAOP67135.pdf). The cited tick schedule is ₹0.05 through 15,000 index points, ₹0.10 above 15,000 through 30,000 and ₹0.20 above 30,000. Cross-check units against the dated NSE row before converting the Upstox numeric tick. Neither lot nor tick is certified for a particular session. Recheck [NSE 77753](https://nsearchives.nseindia.com/content/circulars/FAOP77753.pdf) and later changes before selecting the regular session.
- [Upstox V3](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/) lists five-level full under normal limits and full_d30 under Plus. Confirm account and segment rights and successful exact-key full_d5 delivery after separate authorization. [API policy](https://upstox.com/developer/api-documentation/api-usage-policy/) limits storage and virtual trading to the entitled person's private use. Do not expose the feed to other users or redistribute it.

### Local contract verification

The private plan's `contract` object requires exactly these keys. Record the
original compressed files from the same trading date and compute
`shasum -a 256 /absolute/path/to/file.gz` on each. Do not use a sample key.

| Fields | Required values |
|---|---|
| `as_of`, `expiry` | Approved IST session and contract expiry dates, both YYYY-MM-DD strings. No automatic roll. |
| `nse_path`, `upstox_path` | Absolute paths to the original regular local files NSE contract CSV.gz and Upstox NSE.json.gz respectively. No symlinks. |
| `nse_sha256`, `upstox_sha256` | Distinct lowercase SHA-256 strings of the compressed files. |
| `key`, `symbol` | Exact Upstox instrument_key (NSE_FO followed by a pipe and decimal exchange token) and trading_symbol. |
| `lot`, `provider_units_per_rupee` | Positive JSON integers. Enter the matched quantity per lot and independently confirmed number of raw Upstox tick units per rupee. |
| `tick_rupees` | Positive decimal **string** in rupees. Its product with provider_units_per_rupee must exactly equal the raw provider tick. |
| `nse_reviewed` | Boolean true only after manual review of both source dates and the exact NSE row, underlying, token, expiry, symbol, quantity and price units above. |

The verifier checks both gzip files and hashes, parses Upstox BOD and
restricts the mapping to the approved date. NSE row content and source dates
are operator attestations. The program cannot establish their authenticity
from a digest alone. Each input is limited to 64 MiB compressed and 256 MiB
decompressed. Missing evidence or an ambiguous match blocks connection.

### What freshness can be established

The D5 quote carries price and size for each side. currentTs dates the message and ltt dates the last trade. Neither is a quote-event timestamp. Display transport age, local receipt age and last-trade age separately. Keep exchange quote freshness unknown even when the book changes. Heartbeats, snapshots and a recent envelope do not establish freshness. A timestamped exchange book update or independently verified equivalent bound to the exact instrument, price levels and sizes is required to prove a post-acceptance executable quote. Validate clock offset, continuity, status and session before testing approved freshness thresholds. Otherwise keep observations indicative only, with no eligibility, mark or paper fill.

The [V3 field definitions](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/)
describe message timing and trade timing separately. The
[REST full quote](https://upstox.com/developer/api-documentation/get-full-market-quote/)
reports feed update time. Polling it cannot certify D5 event time. No public
provider assurance was found tying those times to the exchange book event.
No support request was sent. Before execution, obtain written clarification
on the timestamp origin, clock precision, sequencing, coalescing, replay and
whether a specific field bounds the age of every displayed price and size.
If unavailable, require an independently authorized, timestamped book source.

During the test measure elapsed time since the last **distinct** valid update
with a monotonic clock. Compare synchronized receipt UTC with provider message
time and trade time separately. Flag future values, clock steps, gaps and
disconnections. A heartbeat establishes transport activity only. A recent
trade does not refresh both sides. Never backfill a quote timestamp. Minute
GET timestamps are interval starts. Check completed intervals only, with a
request begun after the close, and suppress research output on unresolved gaps.

These checks draw on [NautilusTrader event and initialization times](https://nautilustrader.io/docs/nightly/api_reference/model/data/)
and [LEAN stale and same-time fill exclusions](https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/trade-fills/supported-models/equity-model).
Adopt independent clocks and strict ordering. Do not import equity fill
assumptions or time thresholds into NSE futures. Reference only, no code or
dependencies copied ([NautilusTrader LGPL-3.0](https://github.com/nautechsystems/nautilus_trader),
[LEAN Apache-2.0](https://github.com/QuantConnect/Lean)).

### Operator handoff

For observation authorize **section A only**, recording the build and SHA-256
of the completed [private plan](controlled-observation.md). Confirm that the
single timeout is acceptable for all specified transport and display uses,
the drift limit is approved, and history access is explicitly included or
excluded. Read-only observation does not require approval of section B.

## B · Financial paper execution — separate future approval

In addition to A, certify point value per unit, all applicable terms below,
the permitted strategy version, entry window, signal lifetime, daily trade cap,
manual acceptance policy and failure handling. Preserve the original plan and
require adequate displayed quantity strictly after human acceptance. Keep B
disabled even if every observation test passes.

1. **Contract and calendar** — nominate the contract and roll rule, approved continuous session, special and expiry overrides, entry cutoff, final liquidation time and action on missing close. Recheck the December schedule under [NSE 77753](https://nsearchives.nseindia.com/content/circulars/FAOP77753.pdf). Do not extrapolate November hours.
2. **Funding and limits** — supply starting equity, reserve, position-sizing mode, whole-lot cap, per-trade and session risk budgets and any exposure limits. Obtain broker margin snapshots and their known-at times, product, side, size, intraday changes, offsets and validation lifetime. [NSE Clearing](https://www.nseclearing.in/risk-management/equity-derivatives/margins) describes clearing requirements, not an account's available collateral.
3. **Cost reconciliation** — [NSE levies](https://www.nseindia.com/static/invest/first-time-investor-sebi-turnover-fees-stt-other-levies) and [Upstox detailed table](https://upstox.com/brokerage-charges/) agree on seller futures STT of 0.05% from 1 April 2026 and buyer stamp duty of 0.002%. The broker lists standard futures brokerage capped at the lower of ₹20 and 0.05% per executed order, and NSE transaction charges of 0.00183% each side from 1 March 2026. Obtain applicable plan dates, all exchange and regulatory lines, GST base, IPFT, caps, rounding and allocation. Reconcile both sides against redacted contract notes or certified examples. Block unsupported aggregation.
4. **Execution and outages** — approve limits on exchange depth age, receipt latency, clock uncertainty, spread, depth coverage, residual slippage, heartbeat silence, stale-data detection and bounded reconnect pacing. Calibrate against authorized timestamped evidence across sizes, directions, expiry cycles and regimes. Spread is reflected once through executable sides. Never infer a missed fill or exit during an uncertain interval.
5. **Historical coverage** — obtain entitled [expired futures candles](https://upstox.com/developer/api-documentation/get-expired-historical-candle-data/) across independent expiry cycles. Freeze chronological holdout and rejection criteria before measuring performance. The November sample cannot validate fill quality or profitability.

Record approved units, effective dates, source hashes, reviewer and approval
date for each financial input. Nothing in A transfers financial approval.
