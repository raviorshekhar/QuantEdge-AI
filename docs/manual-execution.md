# Manual paper execution · offline policy and verification

## Decision boundary

The previously approved research replay remains available. It can model a
fill at the opening instant after confirmation. The new ManualReplay uses
the original proposal and a separate manual journal format. It cannot call
simulated_open to claim a past opening price. No live transport, account
authentication or real orders are enabled.

- Require a single dated session and explicit economics. The deployment owner
  must independently verify contract, lot, tick, margin, costs and funds.
  A schema-valid configuration alone does not establish provenance.
  The demo uses isolated numbers for DEMO-FUT-SYNTHETIC. They have no
  authority as settings for NIFTY, historical evaluation or a real account.
- Use only completed candles, persist actual receipt and keep expiry anchored
  to the original confirmation. Late, missing and conflicting evidence
  cannot reset the clock. Freeze the acceptance plan, size and collateral
  evidence. The fill checks the same quantity against current terms, equity,
  estimated stop costs, reserve, margin, risk budget and daily allowance.
  Never resize to fit a later price. Signal invalidation is prospective.
- The first eligible depth update must have a provider time strictly after
  acceptance and arrive before both original expiry and cutoff. Reject
  age equal to or beyond the supplied limit. Require positive tick-aligned
  uncrossed top prices and enough displayed units at the ask for buys or
  bid for sells. Ignore duplicates without refreshing their age. Cancel
  or reject the opportunity on outages, stale data, invalid geometry or
  insufficient size. Do not sweep multiple levels, retry or assume fills
  at the last traded price. Spread is already reflected in the reference.
  Only the explicit residual slippage and adverse tick rules adjust it.
- Keep the opposite boundary stop and compute a 2R target from the fill.
  Ignore the entire fill-minute OHLC because its highs or lows may predate
  acceptance. Later fresh executable observations can trigger exits.
  Subsequent complete bars reuse conservative stop-first backtest exits
  and scheduled close. This is an offline approximation with no queue
  priority, partial-fill model or guarantee of continuous depth coverage.
  An unresolved gap or missing final observation freezes exposure. Do not
  resume it on fresh quotes alone. Reconcile externally before any pilot.
- Mark long positions at the fresh bid and short positions at the fresh ask.
  Unrealized amounts are gross estimates for the displayed size. Suppress
  them on stale or unresolved evidence. Realized net deducts charges once.
  Stops cannot guarantee a maximum loss.
- Maintain separate evidence for any independently executed manual broker
  trade. Match contract, direction, quantity and times before comparing price,
  gross return, charges and net P&L. Never overwrite simulated events. No
  broker record was supplied or imported. There is no order interface.

## Depth protocol and approvals

Reviewed 21 December 2026. [Upstox V3 feed and subscription limits](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/)
list full mode with five levels under normal feed limits and full_d30
under Plus. Account eligibility and segment entitlements are unverified.
Only D5 is supported. [API usage policy](https://upstox.com/developer/api-documentation/api-usage-policy/)
restricts provider data to private use. Never expose the dashboard or
redistribute data. No provider data or generated bindings are bundled.

The [official Protobuf schema](https://assets.upstox.com/feed/market-data-feed/v3/MarketDataFeed.proto)
used for the [previous protocol check](provider-verification.md) defines
requestMode full_d5 and the fullFeed.marketFF.marketLevel.bidAskQuote
path. The subscription helper produces a binary full request for one key.
For actual Protobuf replay pass a dated InstrumentProviderMapping at
creation. The journal binds it to the session and internal contract.
The injected raw frame adapter expects a live_feed update for exactly
that key. Reject initial snapshots, incompatible modes, invalid books or
a provider timestamp later than receipt. The feed envelope currentTs is
message timing only. LTPC.ltt dates a trade. Neither proves quote freshness.
Raw D5 leaves exchange_at unknown, so it cannot authorize a fill, mark or
exit. Synthetic fixtures explicitly supply exchange_at. A real source would
need independent verification tied to the exact book before eligibility. The typed depth interface is
for controlled offline fixtures. No automatic switch from LTPC is allowed.

After generating the external bindings as described in the protocol guide,
run the following from the repository root with those directories on the
module path.

```sh
PYTHONPATH="src:$BINDINGS:$PROTO_DEPS" .venv/bin/python -B scripts/verify_depth_schema.py
```

The official schema accepted a synthetic five-level book. Seven negative
cases failed closed, including an initial snapshot, future timestamp,
LTPC, D30, crossed book, invalid top priority and an extra key.

### Controlled read-only test · requires separate authorization

1. Confirm current private entitlement, permitted D5 mode, connection and
   subscription limits and clock synchronization. Obtain dated contract
   mapping, unit scale, normal-session and expiry status before subscribing.
2. Review an isolated read-only client, TLS validation and local secret
   handling. Use a fresh single-use grant per connection. Do not print or
   persist tokens or signed URLs. No credentials in chat.
3. Validate market status, initial snapshot suppression, continuous trading
   state and underlying quantity units. Establish actual book freshness,
   time ordering and latency against a trusted clock. Check the CAS and
   expiry overlays. Halt on ambiguity.
4. Confirm request provenance and closed one-minute OHLCV through session
   end. Demonstrate disconnect, expiry, resubscription, clock recovery and
   duplicate suppression. Reconcile every gap before allowing new signals.
5. Compare sanitized diagnostics and repeat on authorized recordings first.
   Test realistic depth and partial liquidity. Review outstanding numerical
   assumptions, durable unresolved-exposure handling and operational alerts.
   Live activation requires separate approval. No pilot is authorized.
