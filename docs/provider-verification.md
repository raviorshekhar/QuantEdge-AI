# Upstox V3 verification · 21 December 2026

This LTPC probe measures trade-stream timing only. FRESH here says nothing
about executable bid or ask age. See the [D5 observation checklist](controlled-observation.md)
for the current offline transport and the limits on genuine quote verification.

**Offline verification only.** No account was accessed. No authentic recorded
wire capture was available. The local historical Parquet data cannot validate
socket ordering, authentication or latency.

## Sources and decisions

- [Upstox V3 feed](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/)
  and [official schema](https://assets.upstox.com/feed/market-data-feed/v3/MarketDataFeed.proto).
  The adapter subscribes in binary LTPC mode for one explicitly supplied
  provider key. Ignore snapshot prices. A heartbeat alone cannot refresh a
  trade. Discard older events. Halt on a conflicting price for the latest
  trade timestamp. The expiry-day overlay can override a broad segment open.
  Pending dated mapping and session verification, halt whenever that overlay
  is present for NSE_FO. This can also block non-expiring contracts.
  Pre-open and auction trading are outside the supported pilot.
- [Single-use authorization](https://upstox.com/developer/api-documentation/get-market-data-feed-authorize-v3/).
  Require a new secure grant per reconnect. Expiry, invalid renewal or
  revocation invalidates the authorization generation. Provider exception
  text and signed URLs stay outside the journal and monitor.
- [Intraday V3](https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data/).
  Use the provider one-minute OHLCV series. Sampled LTPC updates cannot
  reconstruct every trade. The transport must supply IntradayHistory with
  the original key, interval and request start. A request begun before the
  latest required close cannot finalize the candle even when delivered later.
  Require a full prefix and reject conflicting revisions. A final heartbeat
  waits for confirmed history. Without it the close remains unresolved.
- [API usage terms](https://upstox.com/developer/api-documentation/api-usage-policy/).
  Keep any subsequently authorized data private to the entitled individual.
  Documentation and schema served as references. No provider schema, generated
  bindings or vendor data were added to Git. The isolated Python tools use
  grpcio-tools (Apache 2.0) and protobuf (BSD-3-Clause). Neither is a runtime
  dependency. Recheck terms before retaining or redistributing any artifacts.

## Reproduce the isolated schema probe

Use Python 3.12 with the project installed. In a private temporary directory
outside the checkout, download the linked schema as MarketDataFeed.proto.
Compare SHA-256 to the verified artifact
`f6c32e37320edb95ed1fe1f67ebeeb6f6a96d4edf5cabe9dd1cecb6a4f0e1e53`.
Investigate a changed hash before trusting new results. Install grpcio-tools
1.86.1 and protobuf 7.37.1 into an isolated target. With that target on
PYTHONPATH, run `python -m grpc_tools.protoc -I. --python_out=. MarketDataFeed.proto`.
Run this synthetic probe from that directory.

```python
from datetime import datetime, timedelta, timezone
import MarketDataFeed_pb2 as pb
from quantedge.market_data.live import UpstoxLiveFeed
from quantedge.market_data.providers.upstox_stream import decode_frame

at = datetime(2026, 11, 18, 3, 45, tzinfo=timezone.utc)
stamp = int(at.timestamp() * 1000)
key = "NSE_FO|SYNTHETIC"
for overlay in (False, True):
    feed = UpstoxLiveFeed(instrument_id="synthetic", instrument_key=key,
                          session_start=at, session_end=at + timedelta(minutes=20),
                          stale_after=timedelta(seconds=5))
    feed.connected(at)
    feed.reconcile([], at)
    for kind in (pb.market_info, pb.initial_feed, pb.live_feed):
        msg = pb.FeedResponse(type=kind, currentTs=stamp)
        if kind == pb.market_info:
            msg.marketInfo.segmentStatus["NSE_FO"] = pb.NORMAL_OPEN
            if overlay:
                msg.marketInfo.expiringIndexStatus["NSE_FO"].status = "SYNTHETIC_CLOSED"
        else:
            msg.feeds[key].ltpc.ltt = stamp
            msg.feeds[key].ltpc.ltp = 100
        feed.on_message(decode_frame(msg.SerializeToString(), pb.FeedResponse), at)
    assert feed.snapshot(at).health.value == ("HALTED" if overlay else "FRESH")

for raw in (b"", b"\xff", pb.FeedResponse(type=99).SerializeToString(),
            pb.FeedResponse(type=pb.live_feed, feeds={
                key: pb.Feed(fullFeed=pb.FullFeed())}).SerializeToString()):
    try:
        decode_frame(raw, pb.FeedResponse)
    except ValueError:
        continue
    raise AssertionError("Unexpected compatible message")
```

Both synthetic status paths passed. Four incompatible inputs were rejected.
Separately run `.venv/bin/python -m pytest -q tests/market_data/test_live.py`
from the checkout. These tests use injected sockets and synthetic fixtures.

## Controlled verification pending separate authorization

1. Confirm personal entitlement, dated key, expiry, calendar, API rate limits,
   clock synchronization, stale threshold and bounded reconnect schedule.
2. After approval, use a separately reviewed market-data-only transport.
   Keep credential material in the authorized local secret boundary. Disable
   payload logging and verify TLS, grant expiry and restricted endpoint use.
3. Subscribe to the one approved key. Record sanitized status counts, schema
   version, timestamp ordering, unknown quote age and ping/pong behavior. Verify a
   stale trade stays stale through heartbeats. Verify expiry and disconnect
   clear eligibility and reconnect uses a new grant and subscription.
4. Reconcile every completed minute against independently requested history,
   including the final minute. Test missing bars, duplicates and delayed
   responses. Stop on ambiguous session state, conflicting evidence or
   unresolved exposure. Retain only permitted local evidence.
5. Disconnect, revoke credentials and review results. The transport smoke test
   does not authorize live paper activation or any broker order.
