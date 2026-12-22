# Market evidence and numerical approval packet

**21 December 2026 IST · Private observation only, pending authorization.** No account was accessed. The following public documents were reviewed on this date. The figures document evidence, never runtime defaults. No authenticated quote, entitlement, subscription or broker tariff was verified.

## Market data constraints

- [NSE NIFTY futures terms](https://www.nseindia.com/products-services/equity-derivatives-nifty50) use FUTIDX, NIFTY and a monthly expiry on the last Tuesday, adjusted to the prior trading day for a holiday. [2026 holidays](https://nsearchives.nseindia.com/content/circulars/FAOP71777.pdf) support 29 December as the calendar candidate. The existing November file covers one internal contract. Neither its identifier nor a calendar calculation establishes today's provider key.
- Obtain the [NSE contract master](https://www.nseindia.com/all-reports-derivatives) named NSE_FO_contract_ddmmyyyy.csv.gz for each relevant date and the [Upstox beginning-of-day NSE JSON](https://upstox.com/developer/api-documentation/instruments/). Match NSE_FO, future, underlying index and exact local expiry to exactly one active contract. Verify trading symbol, strike absence, daily exchange token, lot, price-tick conversion, point value and quantity units. Retain the full instrument_key with dates and source hashes. Reject ambiguous or expired mapping. Exchange tokens can be reused. Never infer November terms from December data.
- [NSE 70616](https://nsearchives.nseindia.com/content/circulars/FAOP70616.pdf) documents transition to 65. The earlier local review found 6,172 positive volumes and 6,240 positive open-interest values divisible by 65. Multiple price grids fit. For November verify the official October month-end index close, for December use November month-end, plus amendments to [NSE 67135](https://nsearchives.nseindia.com/content/circulars/FAOP67135.pdf). Neither lot nor tick is certified for a particular session.
- [Upstox V3](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/) lists five-level full under normal limits and full_d30 under Plus. Confirm account and segment rights and successful exact-key full_d5 delivery after separate authorization. [API policy](https://upstox.com/developer/api-documentation/api-usage-policy/) limits storage and virtual trading to the entitled person's private use. Do not expose the feed to other users or redistribute it.
- The D5 quote carries price and size for each side. currentTs dates the message and ltt dates the last trade. Neither is a quote-event timestamp. Display transport age, local receipt age and last-trade age separately. Keep exchange quote freshness unknown even when the book changes. Heartbeats, snapshots and a recent envelope do not establish freshness. A timestamped exchange book update or independently verified equivalent bound to the exact instrument, price levels and sizes is required to prove a post-acceptance executable quote. Validate clock offset, continuity, status and session before testing approved freshness thresholds. Otherwise keep observations indicative only, with no eligibility, mark or paper fill.

## Financial approvals still required

1. **Contract and calendar** — nominate the contract and roll rule, approved continuous session, special and expiry overrides, entry cutoff, final liquidation time and action on missing close. Recheck the December schedule under [NSE 77753](https://nsearchives.nseindia.com/content/circulars/FAOP77753.pdf). Do not extrapolate November hours.
2. **Funding and limits** — supply starting equity, reserve, position-sizing mode, whole-lot cap, per-trade and session risk budgets and any exposure limits. Obtain broker margin snapshots and their known-at times, product, side, size, intraday changes, offsets and validation lifetime. [NSE Clearing](https://www.nseclearing.in/risk-management/equity-derivatives/margins) describes clearing requirements, not an account's available collateral.
3. **Cost reconciliation** — [NSE levies](https://www.nseindia.com/static/invest/first-time-investor-sebi-turnover-fees-stt-other-levies) and [Upstox detailed table](https://upstox.com/brokerage-charges/) agree on seller futures STT of 0.05% from 1 April 2026 and buyer stamp duty of 0.002%. The broker lists standard futures brokerage capped at the lower of ₹20 and 0.05% per executed order, and NSE transaction charges of 0.00183% each side from 1 March 2026. Obtain applicable plan dates, all exchange and regulatory lines, GST base, IPFT, caps, rounding and allocation. Reconcile both sides against redacted contract notes or certified examples. Block unsupported aggregation.
4. **Execution and outages** — approve limits on exchange depth age, receipt latency, clock uncertainty, spread, depth coverage, residual slippage, heartbeat silence, stale-data detection and bounded reconnect pacing. Calibrate against authorized timestamped evidence across sizes, directions, expiry cycles and regimes. Spread is reflected once through executable sides. Never infer a missed fill or exit during an uncertain interval.
5. **Historical coverage** — obtain entitled [expired futures candles](https://upstox.com/developer/api-documentation/get-expired-historical-candle-data/) across independent expiry cycles. Freeze chronological holdout and rejection criteria before measuring performance. The November sample cannot validate fill quality or profitability.

## Approval record · 22 December 2026 IST

All numerical values remain pending. Record the value, units, valid interval,
evidence reference and hash, reviewer and approval date for each item above.
Recheck sources on the actual test date. No dated master pair, verified live
entitlement, applicable account tariff or margin snapshot was established.

- **Observation only** requires verified mapping, session and entitlement,
  host and duration, clock tolerance, transport and stream deadlines, message
  limits, retry policy, retention and separate explicit connectivity permission.
- **Paper operation** additionally requires the full economics above, an independent
  quote-time source, approved execution and risk limits, and strategy approval
  including entry window, expiry, quantity and daily trade cap. Research-only
  rules and synthetic settings do not transfer. Observation approval grants
  no trading permission.
