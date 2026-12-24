# NIFTY Futures observation review · 23 December 2026

## Authorization and evidence

All times are IST. The operator replaced the 12:30–12:35 plan
(`efaedc0b5f39bb879278f41757d2be9a28e72de23fe7018632944b31d56121a8`)
by requesting “start at 12:00” and selecting “Approve noon observation”
against the replacement digest
`926139b8517f775b4d790319c71fde95f212b97528bedbed9e972424fd65c46e`.
Only begin and end changed. The earlier launcher stopped at 11:56:51.
The noon window was 12:00–12:05, with history enabled, one Full D5
instrument, no automatic retries, no ORB signals and no execution.
The first prompt ended before token entry. A subsequent attempt ended
with AUTH_REQUIRED at 12:00:50, without a proven cause. The user explicitly
requested another manual test within the same window. Neither plan is reusable.

The retest ran revision `7002eece553b61af9ebde4fb447e9ddffdf90304`.
Private evidence remains outside Git under `~/.quantedge/evidence-20261223/`.
SHA-256 values for the originals follow.

- `diagnostics-1200-retest.jsonl` — `a7558a38fcb844fc5ab52faa75773a6cb04442615348d2f9d7aed5383a1a7177`
- `session-1200-retest.py` — `def2c8219b8093666bdea3fefb4ae2accae7fbcd28e3b3c44b219de4bdd56084`

| Time | Evidence |
|---|---|
| 12:02:19.043–12:02:25.989 | Noon plan armed, local confirmation followed by private entry prompt |
| 12:03:09.024 | Digest revalidated, clock offset +3.734 ms with 92.778 ms uncertainty |
| 12:03:09.138–09.139 | Grant HTTP 200 and exact format and host checks passed |
| 12:03:10.227 | Snapshot observed |
| 12:03:10.763 | Intraday HTTP 200 at header check, before body validation |
| 12:03:11.235 | OBSERVING, D5_RECEIVED, five levels, 168 merged candles, history_complete false, HEALTH_STOP |
| 12:03:11.236 | Launch returned and process ended |

## What failed

The supervisor at lines 87–90 stopped an OBSERVING session only when
the source label included INCOMPLETE_HISTORY or HISTORY_UNAVAILABLE.
That establishes the stop condition. The 10-second timeout and window end
were not the supervisor's trigger. Last trade age was 10,438 ms, update
age 31 ms and envelope age 44 ms. None establishes exchange book freshness.

The diagnostic defect was lossy reporting. The supervisor saved a suffix
test and a merged REST plus stream count, discarding the reason and REST
coverage. The generic transport wrapper could turn candle mapping errors
into connection failures. There is no recorded GET_FAILED, response body,
request-start timestamp or list of REST opens. HTTP success cannot prove
successful mapping. The exact upstream cause is indeterminate.

At 12:03 IST the required one-minute opens run from 09:15 through 12:02
inclusive, 168 distinct intervals. The plan's session end was 15:45 and
the tighter observation cap was 12:05. The 12:03 candle was forming.
[Upstox intraday documentation](https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data/)
labels the interval start. The [stream](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/)
has a separate envelope clock. No provider publication grace period was
assumed. Synthetic fixtures reproduce the same old summary with the last
REST minute missing, an interior gap or unavailable history and stream
coverage. A complete REST response passes. None of these fixtures is a
recording or proof of a particular missing minute on 23 December.

## Corrective scope and next test

The worker now stops directly on failed reconciliation and records
structured outcomes independently of dashboard polling. No grace period,
new retries, forward filling or acceptance of partial REST data was added.
See the [operator runbook](controlled-observation.md) for evidence handling.
No change claims to repair an unidentified provider failure.

Before another test, prepare a new dated contract and clock check, isolated
runtime verification, exact plan digest and separate user authorization.
Use a reviewed launcher pinned to the new commit and plan, inspect structured
outcomes and retain the existing health stops. Never reuse the old launcher.
Require local confirmation and private token entry. Keep reconnection, ORB
signals and all execution off. Require D5, independent REST verification on
each scheduled check, no conflicting candles and a clean deadline stop for
acceptance. Preserve the first failure and stop if any gate fails.

## 24 December 2026 · latest minute absent from REST

The supervised 09:21–09:26 IST window superseded 09:30. Build `f84e162`
used plan `bc4423842f39652e38a271dedf273f07695c719847ebb20701c7b9a0f1404b93`.
No retries, execution or ORB signals. Preserve both sanitized files outside Git.

| IST | Verified evidence |
|---|---|
| 09:21:49.555559 | Initial request. Six expected and six eligible REST minutes. |
| 09:22:00.372972 | First check in the next minute started 372,972 microseconds after the boundary. |
| 09:22:00.423557 | HTTP 200 response checked. Seven merged minutes, six eligible REST minutes. Only 09:21–09:22 missing from REST. Latest REST open 09:20. No outside-session or unclosed rows. |
| 09:22:01.171 | Supervisor ended after INCOMPLETE_HISTORY. |

Diagnostics SHA-256 `8fa23bf6ef614b9d6bece846867664132d28910e71196a7465e27f41b18736de`.
Reconciliation SHA-256 `ac2c97e5e5cb7f2b05a61add28c152c24a823e95af91fa7403aa52164c548495`.

The worker spent its single GET immediately after rollover. The stream
covered a REST omission. The independent completeness check correctly
halted. One sample cannot establish provider publication latency, distinguish
a persistent omission from temporary lag or explain the previous day's incident.

The [revised schedule](controlled-observation.md) defers the initial GET
without sleeping or adding calls. The cutoff remains request start, before
TLS. The diagnostic request_offset_us measures that local offset only.
The transport checks again before sending. A missing minute after the
delay still halts immediately. The fixture uses a hypothetical 2000 ms
offset to exercise equality, recovery and persistent omission. This is
neither an SLA nor an approved live setting.

For a separately approved retest, record the new plan and build, check
the first and successive minute transitions, compare expected and eligible
counts, require complete coverage after each scheduled check and verify
shutdown at the deadline. Any unresolved prefix at shutdown is inconclusive.
Keep exchange book freshness unknown and all execution disabled.
