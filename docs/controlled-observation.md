# Interactive Workspace V1 and supervised observation runbook

22 December 2026 IST. Approved scope is offline only. No active connection,
account lookup, real order or live paper decision is available here.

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

## Offline transport rehearsal

From the Git root run the focused fixtures. For the two probes use the
[isolated schema instructions](provider-verification.md) and point BINDINGS
to the directory containing MarketDataFeed_pb2.py and PROTO_DEPS to its
isolated dependencies. Neither generated code nor vendor data belongs in Git.

```sh
.venv/bin/python -m pytest -q tests/market_data/test_transport.py tests/market_data/test_observation.py
PYTHONPATH="src:${BINDINGS:?}:${PROTO_DEPS:?}" .venv/bin/python -B scripts/verify_depth_schema.py
PYTHONPATH="src:$BINDINGS:$PROTO_DEPS" .venv/bin/python -B scripts/verify_observation.py
```

RestrictedTransport reuses ReplayTransport for single-use grant checks and
sanitized failures. Its injected callbacks are trusted fixtures, not a security
sandbox. The observer emits counts, stream health, timing and reasons only.
OBSERVING means that a D5 update arrived. UNKNOWN is the only exchange freshness
result. No callbacks reach the strategy, journal or paper engine. The timeout
is required from the caller. A blocked iterator needs transport-level deadlines.
The path and query allowlist are assumptions to validate before real use.

## Controlled test checklist — separate approval required

- [ ] Record owner, approved date, session, duration, one verified NIFTY futures
  key, exact feed host, stop authority and permitted evidence retention. Resolve
  the observation items in the [approval packet](approval-packet.md).
- [ ] Independently review the still-missing concrete network adapters and
  isolated dependency hashes. Restrict egress to the [V3 grant](https://upstox.com/developer/api-documentation/get-market-data-feed-authorize-v3/)
  and approved TLS WebSocket. Require certificate and hostname checks, bounded
  reads, message limits, no redirects, no payload or URL logs and no order access.
  No real connection command exists in this build.
- [ ] Only after written authorization use an operator-provided short-lived
  credential in an isolated process. Do not put secrets in arguments, logs or Git.
  Check clock offset and expiry. Use one grant and one binary full subscription.
- [ ] Verify [V3](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/)
  segment status NORMAL_OPEN, no conflicting status overlays, one matching initial
  snapshot, then full_d5 updates. Check instrument identity, ordering, duplicate
  suppression and heartbeat behavior. Keep receipt and envelope ages separate.
  Without independently timestamped book evidence, never declare a quote fresh.
- [ ] Stop on schema, clock, entitlement or mapping mismatch, timeout, conflicting
  depth, disconnect, authorization failure or end of window. No silent retry.
  A separately approved reconnect needs a new grant, subscription and handshake.
  Test outage paths offline first. Historical reconciliation needs its own
  authorized endpoint and independent comparison of every completed minute.
- [ ] Close and revoke access. Retain permitted sanitized counts, reasons and
  timings only. Confirm zero journal mutations and zero paper or broker actions.
  Record failures and require a separate review before any further activation.
