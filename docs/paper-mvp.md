# Offline paper infrastructure · operator and review guide

**Legacy monitoring modes only.** For Interactive Workspace V1, use
[the current startup guide](controlled-observation.md). Synthetic decisions
are available in --demo. Historical playback is separate and read-only.

Live activation is disabled. The local server provides a read-only view. No login,
credential lookup, external connection or order routing is required.

## Start and stop

From the Git root with the existing editable Python 3.12 environment, run

```sh
.venv/bin/python -m quantedge.api.monitor --sample
```

Open the printed http://127.0.0.1 address. The OS assigns a loopback port.
Use Ctrl+C to stop. The ten-row CSV is a chart fixture. It cannot complete
the 15-minute range and has no trading results. No dashboard JavaScript,
styles, fonts or chart data come from external services.

For a previously created simulation, supply the exact existing local file.

```sh
.venv/bin/python -m quantedge.api.monitor --journal outputs/replay.sqlite
```

Open the private launcher file URL and follow its local link.
The example file is not shipped. Keep each journal in a private directory
outside Git or under ignored outputs. No journal is created by the monitor.
Only run on a trusted single-user machine. Loopback isolation and Host checks
do not authenticate other local users. Never proxy the server onto a network.
The display polls every three seconds and shows the last 60 completed bars (30 on compact screens),
a recorded price or completed close, proposed signal levels, effective position
levels, original filled price risk and **realized** gross and net amounts.
There is no mark-to-market valuation. Feed timestamps are historical.
The monitor never treats a recording as current. No decision POSTs are supported.

## Replay protocol

Use [the end-to-end fixtures](../tests/integration/test_paper_replay.py)
for an executable example with deliberately artificial financial inputs.
The setup below assumes an already validated single-session BacktestConfig,
a private unused path and explicit time-stamped observations.

```python
from quantedge.paper_trading.replay import PaperReplay

paper = PaperReplay.create(path, config)   # once per new simulation
paper.observe(feed.snapshot(received), received)
# Only when an explicit manual action was recorded on a pending signal
paper.decide("ACCEPT", decision_time)
# Only for an independently recorded, contemporaneous opening observation
paper.simulated_open(open_price, opening_time)
# On restart, reuse the same file
recovered = PaperReplay(path)
```

Pass the actual receipt time. Never synthesize simultaneous acceptance from
a later action. The accepted historical hypothesis allows only an opening
observation exactly at confirmation close. Delayed setup availability
cancels the attempt or expires it at one minute. A rejected decision requires
a bounded reason code such as manual, risk, liquidity or data. Explicit
invalidation must precede a fill. A later cancellation cannot reverse it. A last traded price, heartbeat or acceptance alone never opens
a position. No paper order is transmitted anywhere.

One session, one contract, one proposal and at most one fill per simulation.
Use the existing dated economics, adverse rounding and exclusive cutoff.
The opening reference must match the next completed bar. Reuse the backtest
stop-first exit, target, gap and mandatory final close calculations.
Commission lines, initial collateral, risk, references and realized P&L are
recorded with the fills. A stop scenario cannot guarantee maximum loss.

See [provider verification](provider-verification.md) for wire checks and remaining gates.

## Provider boundary

- The [Upstox authentication guide](https://upstox.com/developer/api-documentation/authentication/)
  and [V3 authorization contract](https://upstox.com/developer/api-documentation/get-market-data-feed-authorize-v3/)
  inform the injected expiring authorization lifecycle. Each reconnect requests
  a fresh single-use grant. Reject reuse, insecure endpoints and expired grants.
  No token loader, OAuth login, persistent signed URI or production dialer ships.
- [V3 protocol](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/)
  informs the binary subscription, generated FeedResponse interface, segment
  status, initial snapshot and later LTPC handling. The recorded socket supplies
  decoded control pings and bounded read timeouts. It is responsible for pong
  responses. Retry delays must be supplied explicitly. Disconnect clears
  freshness. A snapshot never updates the tradable quote. Older events and identical duplicates are ignored. Conflicting prices
  at the latest timestamp halt the feed pending review. No order-book or execution-quality claim follows from this stream.
- [Intraday V3](https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data/)
  supplies authoritative OHLCV through the existing Upstox mapper. Do not
  approximate candles by aggregating sampled last prices. Inject a matching
  session prefix on startup, every minute and reconnect. Include the final
  completed minute before closing. Ignore forming bars. Require a contiguous
  minute grid, reject conflicting duplicates and quarantine revised history.
  Receipt is the earliest availability time. A REST response needs an external
  validated binding to the requested provider key. No automatic download.
- ReplayTransport, replay_connections and UpstoxLiveFeed are tested with
  synthetic grants, sockets and schema doubles. No live credential, generated
  provider package or external socket was used. Validate the current official
  schema against authorized recordings, SDK license/version, provider limits,
  time synchronization, disconnects, market transitions and final-bar
  publication before proposing live activation. The real run entry point raises
  PermissionError. Provider references are documentation only. No vendor code
  or feed entitlement is bundled.

## Recovery and failure procedures

[SQLite atomic commit](https://www.sqlite.org/atomiccommit.html) and
[BEGIN IMMEDIATE](https://www.sqlite.org/lang_transaction.html) support a
single local writer. SQLite is public domain. Python's
[sqlite3](https://docs.python.org/3/library/sqlite3.html) is PSF-licensed.
The adapter stores each observation, derived audit events and recovery cursor
in one durable transaction. No second database or message broker is needed.
The event history reconstructs position and realized balances without a mutable
position cache on disk. Unique keys prevent duplicate writes. An ordered digest
detects accidental corruption, without defending against a malicious file owner.
Do not move, duplicate or replace the active file. A fresh file is a new
simulation and cannot deduplicate against a different file.

1. Stop intake on stale data. Cancel any pending opportunity. Keep exposure
   visible. Never manufacture a quote, interpolated stop or square-off.
2. Reopen the existing file. Verify the sequence, checkpoint and replayed
   outputs including original terms. An unexpected mismatch, missing file,
   rejected write or revised opening observation requires investigation.
   Stop that writer. Preserve evidence. Never truncate or reset the account.
3. Reconcile the complete prefix before continuing. The offline simulator can
   reconstruct confirmed exits during an outage with their later receipt times.
   They are retrospective simulations. Missing bars leave the position unresolved.
   Live outage exits and corrections need separate approval.
4. Compare entries, quantities, costs, stop/target levels and resulting net P&L.
   [LEAN reconciliation](https://www.quantconnect.com/docs/v2/writing-algorithms/live-trading/reconciliation)
   informed the independent comparison with backtesting. No LEAN source was
   copied or dependency installed. See the [evidence review](research/mvp-evidence.md).

## Consolidated readiness decisions

- Verify [historical inputs](research/evidence-checklist.md), entitlements,
  contract selection, dated session boundaries, capital, reserve and budgets.
- Approve a feasible manual paper execution rule, including acceptance latency,
  eligible price after acceptance, expiry and adverse fills. Do not carry
  optimistic zero-latency research fills into a human workflow.
- Approve freshness thresholds, clock tolerance, retry schedule, outage
  treatment and reconciliation ownership for open positions.
- Approve the production market-data integration and controlled read-only
  connection test separately. No live activation follows from passing offline tests.
