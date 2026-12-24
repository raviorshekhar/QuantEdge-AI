# NIFTY Futures · intraday reconciliation investigation

24 December 2026 · NSE_FO|58875 · observation only · all times IST

**Finding.** Two valid HTTP responses lacked exactly the newest required minute. The worker treats every incomplete independent prefix as terminal. That explains both shutdowns. The first missing minute appeared in a later independent response. The evidence does not establish why either original response was incomplete or when the provider first made the candles available.

## Evidence timeline

| Build | Local request start | HTTP 200 headers observed | Reconciliation entered | Elapsed | REST eligible / required | Latest REST open | Merged | Result |
|---|---|---|---|---:|---:|---|---:|---|
| f84e162 | 09:21:49.555559 | 09:21:49.605 | 09:21:49.607844 | 52.285 ms | 6/6 | 09:20 | 6 | Verified |
| f84e162 | 09:22:00.372972 | 09:22:00.421 | 09:22:00.423557 | 50.585 ms | 6/7 | 09:20 | 7 | 09:21 missing |
| 1da2e02 | 09:30:21.476433 | 09:30:21.526 | 09:30:21.527949 | 51.516 ms | 14/15 | 09:28 | 15 | 09:29 missing |

Times are client measurements. The request stamp precedes DNS/TLS. HTTP status is logged after header parsing with millisecond precision. The check clock is sampled after reading and initial parsing, before the desk maps and compares candles. Exact wire send, last byte, server generation and publication times were not recorded. Elapsed includes client work. Preconnection clock offset and uncertainty were +2.639 ±91.891 ms and +2.545 ±90.830 ms. Neither explains a whole missing interval.

The later response covered every open from 09:15 through 09:28 inclusive, proving eventual visibility of 09:21 on this endpoint. No second sample establishes recovery for 09:29. The successful check 49.555559 seconds after a different close cannot establish a safe wait or latency distribution.

## Provider semantics and reference checks

- [Upstox Intraday V3](https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data/) describes current-day candles and timestamps at interval start. The code uses GET /v3/historical-candle/intraday/{key}/minutes/1. [Historical V3](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/) is a date-range interface. A success status alone provides no proof of contiguous coverage.
- No numerical publication deadline, guaranteed immediate completeness or latest-minute finality was found in the reviewed public V3 references. [Older intraday documentation](https://upstox.com/developer/api-documentation/get-intra-day-candle-data/) explicitly mentions CDN lag. This is a plausible mechanism, without evidence of a particular V3 cache hit or TTL. [RFC 9111 section 5.1](https://www.rfc-editor.org/rfc/rfc9111.html#section-5.1) explains why even an absent Age field would not prove origin contact.
- [Feed V3](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/) describes I1 and its interval timestamp. The code assumes an open label and requires the close by envelope time. The interval description alone does not establish finality. Neither feed receipt nor REST coverage proves exchange book freshness.
- The [NSE equity derivatives schedule](https://www.nseindia.in/static/market-data/market-timings) lists 09:15–15:45. Both plans use those bounds. Neither failure is near session close. IST is UTC+05:30, so 04:00:21.476433 UTC is 09:30:21.476433 IST.

## Code audit

- market_data/providers/upstox.py and market_data/models.py parse aware ISO timestamps, normalize to UTC and add one minute to obtain close. Sorting does not truncate the last row. market_data/projection.py filters incomplete I1 rows separately.
- api/observation.py counts whole minutes since session start at request start. The 09:29 bar covers [09:29, 09:30). A response crossing a minute cannot move the cutoff forward. Both failed checks recorded zero outside-session and zero still-forming rows. No eligible duplicate, off-grid timestamp, missing volume or conflicting OHLCV was flagged. Open interest is excluded from revision comparison. Raw payloads were intentionally unavailable for a separate content audit.
- The merged view can include stream bars. Only the current REST batch can satisfy coverage. In both cases the newest minute was present in the merged view. Treating its count as independent confirmation would hide the gap.
- api/observe.py uses the first eligible market update and one GET per minute. The approved two-second offset on the later build was a minimum. The first request began 21.476433 seconds after the boundary. Neither a network timeout nor expiry of the five-minute window caused either stop. There is no pending state for an incomplete response. The worker halted and revoked access, and the supervisor ended at 09:22:01.171 and 09:30:22.166. Both plans had retries disabled.
- market_data/providers/network.py has no application response cache on this path. The logs cannot separate upstream aggregation, delayed publication, edge caching, feed differences or a persistent provider omission for 09:29.

## Proposed reliability change · requires approval

Preserve the current halt policy until a new policy is approved. Avoid another fixed-delay increase. Ask Upstox whether V3 includes each just-closed minute, how it handles no-trade minutes and revisions, the I1 label convention, its publication target and any cache TTL or freshness headers. Do not send credentials, signed URLs or market payloads.

For an approved observation-only diagnostic, consider keeping exactly one new trailing omission pending only when all earlier minutes agree and the stream has that interval. Show depth only while independently fresh under existing display checks. Mark coverage incomplete, label the last verified close, withhold all unverified analytics and keep execution disabled. Recheck using the next normally scheduled full-prefix GET, with no extra requests. The outstanding minute must be present and agree before advancing. Never renew its deadline on a new omission, reconnect or late response. Require a separate approved absolute time bound enforced even during silence. Halt on overdue, interior, multiple, invalid or conflicting gaps, missing evidence, auth failure or stale transport. End the session on time and classify any pending coverage as inconclusive.

For future authorized tests record local pre-send, headers, final byte and validation stamps, monotonic durations, normalized numeric Age and parsed Date when present, and per-minute first absent and first seen times. Exclude raw headers, authorization data and payloads. Report interval bounds for first visibility and unresolved cases separately. Test rolling suffix gaps, deadline equality, stalled feeds, stop during request, revisions, duplicate rows, no-trade ambiguity and half-open session edges before enabling a new diagnostic.

## QA and preservation

Both detached builds were clean. SHA-256 verified for both original plans, supervisors, diagnostics and history files. A memory-only replay on each pinned build used recorded times and counts with synthetic OHLCV and fake transport. All three HistoryCheck records matched field for field and both workers halted and revoked. This tests local behavior only. The full suite passed 883 tests. No authenticated call or runtime policy change was made.

| Evidence | SHA-256 |
|---|---|
| 09:21 diagnostics | 8fa23bf6ef614b9d6bece846867664132d28910e71196a7465e27f41b18736de |
| 09:21 reconciliation | ac2c97e5e5cb7f2b05a61add28c152c24a823e95af91fa7403aa52164c548495 |
| 09:30 diagnostics | 37337d261999b7864aadf6d1844e36e81cb12325c3a564a806fda3da035ebf52 |
| 09:30 reconciliation | 082fbbcd53306e989a0022069334765218ddfa47c29ba23b2858c03e5d3d904a |
