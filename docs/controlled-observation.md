# Interactive Workspace V1 and supervised observation runbook

22 December 2026 IST. Authenticated testing requires separate approval. The CLI defaults to offline
plan verification. The observation process cannot make paper decisions or route orders.

## Local startup

Use a trusted macOS account, Python 3.12 (tested on 3.12.16), local filesystem
with advisory locks, loopback access and a private JavaScript-enabled browser.
Use the existing checkout and editable environment for development.

```sh
cd /Users/ravishekhar/Projects/QuantEdge-AI/QuantEdge-AI
.venv/bin/python -m pip check
.venv/bin/python -m quantedge.api.monitor --demo
```

Open the printed file URL locally and click **Open private QuantEdge workspace**.
Never share the launcher, tab or port. The demo alone offers synthetic decisions.
Stop with Ctrl+C and close the tab. Relaunch to resume from ~/.quantedge/offline
or supply --state with a separate owner-only 0700 directory. Run one process per
state directory. If recovery fails, preserve the original, stop all writers and
inspect a private copy. Never reset to conceal a conflict or infer a missed fill.

For a separate runtime without development tools, install these pins from an
approved package source before going offline. The environment path must be new.
The pins omit the development filelock package with reported advisories.
Dependency consistency checks do not replace vulnerability and artifact review.

```sh
python3.12 -m venv "$HOME/.quantedge/runtime-v1"
"$HOME/.quantedge/runtime-v1/bin/python" -m pip install -r requirements-runtime.txt
"$HOME/.quantedge/runtime-v1/bin/python" -m pip check
PYTHONPATH=src "$HOME/.quantedge/runtime-v1/bin/python" -m quantedge.api.monitor --demo
```

For historical playback only, the following local private file was checked for
385 contiguous rows on the selected date. This does not certify market hours,
contract terms or completeness against an exchange calendar. Data is excluded from Git.

```sh
.venv/bin/python -m quantedge.api.monitor --history data/market_data/upstox/NSE-FUT-NIFTY-20261229_1m_2026-11-02_2026-11-25_validated.parquet --date 2026-11-02
```

The [legacy monitor](paper-mvp.md) uses --sample for the chart fixture or
--journal for a compatible existing replay. Neither supports decisions.

## Before requesting connectivity

1. Complete section A of the [approval packet](approval-packet.md). Paper
   economics, longer historical research and execution-grade quotes are separate.
2. Follow the [locked installation and three offline probes](observation-dependencies.md).
   Use a trusted private macOS arm64 terminal, Python 3.12, local time sync and
   owner-only directories. Never forward the HTTP port or share the launcher.
3. Prepare the reviewed JSON file outside Git at
   `$HOME/.quantedge/observation-plan.json`. Protect it with mode 0600. Keep
   both dated gzip files outside Git. The following is a field template only.
   Replace every placeholder, using JSON numbers and booleans where indicated.
   Never include credentials. The complete contract field definitions and
   dual-master attestation are in section A.

```json
{
  "contract": {
    "as_of": "<YYYY-MM-DD>", "expiry": "<YYYY-MM-DD>",
    "key": "<full approved NSE_FO key>", "symbol": "<exact symbol>",
    "upstox_path": "<absolute gzip path>", "upstox_sha256": "<lowercase digest>",
    "nse_path": "<absolute gzip path>", "nse_sha256": "<lowercase digest>",
    "nse_reviewed": false, "lot": "<integer>",
    "provider_units_per_rupee": "<integer>", "tick_rupees": "<decimal string>"
  },
  "session_start": "<YYYY-MM-DDTHH:MM:00+05:30>",
  "session_end": "<YYYY-MM-DDTHH:MM:00+05:30>",
  "begin": "<approved IST timestamp with +05:30>",
  "end": "<exclusive IST stop with +05:30>",
  "token_expiry": "<attested offset-aware expiry>",
  "orb_cutoff": null,
  "host": "<approved exact WebSocket hostname>",
  "timeout_seconds": "<positive number>",
  "clock_tolerance_ms": "<positive number>",
  "max_bytes": "<positive integer>",
  "retries": "<nonnegative integer>",
  "retry_seconds": "<positive number>",
  "history": false
}
```

Set nse_reviewed true only after actual sign-off. A null orb_cutoff disables
signals while retaining opening levels. To display research observations set
an approved same-session IST minute cutoff strictly after the first possible
confirmation. The shared timeout bounds I/O, envelope and update silence and
labels old trades. It is not a quote-age threshold. The clock tolerance limits
wall versus monotonic elapsed drift. Verify absolute clock accuracy separately.
The byte cap covers individual binary payloads and each REST body. Review the
WebSocket host with Upstox before approval. Documentation examples are invalid.

4. Run **offline** validation. Read the printed contract and plan SHA-256.
   Compare to the independently reviewed record. This command neither requests
   a credential nor connects. Keep the approved digest separate from the file.

```sh
cd /Users/ravishekhar/Projects/QuantEdge-AI/QuantEdge-AI
unset PYTHONHOME
export PYTHONNOUSERSITE=1 PYTHONPATH="src:$HOME/.quantedge/schema-v1"
PY="$HOME/.quantedge/observer-v1/bin/python"
PLAN="$HOME/.quantedge/observation-plan.json"
"$PY" -B -m quantedge.api.observe --plan "$PLAN"
```

## Controlled session — only after written authorization

- [ ] Confirm build, contract, host, credential expiry, time sync, subscription
  and data-use rights. Authorize the exact plan digest. Changes require a new
  review. A digest binds file contents, it cannot verify the approver.
- [ ] Use the operator's [Analytics Token](https://upstox.com/developer/api-documentation/analytics-token/)
  from Developer Apps. Verify it is read-only. Do not replace a token in use.
  No token introspection or account endpoint is called. The program cannot
  independently attest token scope. Keep all credentials out of chat, shell
  arguments, environment, screenshots and Git.
- [ ] In the same terminal, during the approved window only, run the following.
  Replace the placeholder with the previously approved digest. Type OBSERVE
  when prompted and enter the token at the hidden prompt.

```sh
"$PY" -B -m quantedge.api.observe --plan "$PLAN" --connect-approved '<approved SHA-256>'
```

- [ ] Open the printed private file URL locally, then select the workspace
  link. Verify Observation only, Execution disabled, one exact contract and
  normal market status. Check five-level mode, available quantities, receipt,
  envelope and last-trade timing against the authorized provider display.
  Confirm no decision controls. Do not capture private market screenshots.
- [ ] Observe clock drift, duplicate handling, update and trade age, heartbeat
  silence and price withdrawal on disconnect. The browser polls every second.
  The backend withholds depth and signals on stale or uncertain status.
  Stop on wrong identity, ambiguous market status, mismatched book, gaps,
  clock anomalies or auth failure. A reconnect requires a fresh one-use grant
  and status/snapshot handshake. It consumes the approved retry budget only
  on disconnect or stale stream. Never retry by broadening host or mode.
- [ ] Stop with Ctrl+C and close the browser tab. The isolated process also
  ends at the earlier wall or monotonic window limit or drift breach. Check
  process termination independently. DNS and OS scheduling can delay cleanup.
  Review credential revocation with its owner. Retain only preapproved sanitized
  test results. No journal or raw feed is written. Report the first failed gate
  before any repeat run.

## Transport and interpretation

The [grant](https://upstox.com/developer/api-documentation/get-market-data-feed-authorize-v3/)
uses one fixed HTTPS GET. The signed single-use WSS URI must match the reviewed
host and exact path/query pattern. No redirects, proxies, automatic credential
renewal or additional subscriptions. The [Sans-I/O parser](https://websockets.readthedocs.io/en/stable/reference/sansio/client.html)
handles binary frames and protocol ping/pong with local TLS ownership.
Unsupported text, fragmentation or schema changes fail closed. Disconnected
transport and malformed-message failures can require operator diagnosis.
The browser receives selected data fields only. Execution eligibility is always false.

Provider [full D5](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/)
I1 timestamps are interpreted as minute opens, subject to genuine feed validation.
Only intervals completed by envelope time are projected. No prices are carried
forward into invented candles. Missing intervals are not drawn as empty bars.
Stream-only charts may be partial. The research engine requires a complete
prefix from session open. Signals are retrospective close-confirmed research
annotations, never actionable recommendations.

If explicitly enabled, the [intraday GET](https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data/)
uses the identical key and one-minute interval. For the next diagnostic after
the [24 December incident](reconciliation-review.md#24-december-2026--latest-minute-absent-from-rest),
include an explicitly approved positive `history_delay_ms` in the private plan
and obtain new approval for the digest and build. This integer must be below
60000 and leave an eligible request within the window. Legacy plans omit it
or specify zero for immediate dispatch. Never reuse an expired plan.

The worker continues processing depth. It schedules at most one GET per
elapsed session minute on the first accepted market update at or after the
offset from the minute boundary. Late starts beyond the offset qualify
immediately. Heartbeats do not trigger a request. If TLS setup runs past
the current slot, skip the unsent GET. The next eligible minute checks
the full prefix. During pending coverage require `complete=false` even
when the last completed check shows VERIFIED. No new retry is authorized.
The GET runs on the same worker as the socket so slow requests may cause staleness. Only bars
closed by request start count. By default the worker immediately halts and
revokes the transport on unavailable, incomplete, conflicting or invalid
history. The optional [bounded observation policy](observation-reliability.md)
allows one narrowly defined pending interval with an approved deadline.
It does not wait for dashboard polling or retry a failed history check. No calls occur beyond the test window
to retrieve a final bar. An outage or missing last update may leave it absent.

## History diagnostics

With history enabled the launcher creates a private 0600 JSONL file under
`~/.quantedge/reconciliation/` (0700). Check storage permissions before
connecting. The recorder writes timestamps, outcome codes, counts, elapsed
microseconds and bounded numeric cache age when supplied.
A storage failure blocks verification. There is no raw response capture.
A response or failure at or after the window end can be discarded without
a final record. Keep the separate sanitized supervisor timeline.

Use the private snapshot's `reconciliation` object. Compare `expected` and
`rest_eligible` at request start, then `missing`, first and last missing
opens and rejected-row times when available. Null means unknown. `merged`
includes stream bars and cannot establish REST completeness. A VERIFIED
request can have `complete=false` if another minute closed while the request
was in flight. Hold the new minute pending the next scheduled check.
See the [noon incident review](reconciliation-review.md).

## Synthetic browser evidence

Headless Chrome with a private loopback fixture verified changing prices,
five levels, observation-only labels, navigation and stale withdrawal.
These screenshots use synthetic prices and quantities only.

[Desktop](verification/observation/observing.png) ·
[Mobile](verification/observation/mobile-observing.png) ·
[Stale](verification/observation/observation-stale.png)
