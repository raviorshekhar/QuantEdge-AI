"""Offline end-to-end fixture with externally generated V3 bindings."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json

import MarketDataFeed_pb2 as pb

from quantedge.instruments.provider_mapping import InstrumentProviderMapping
from quantedge.market_data.observation import Observer
from quantedge.market_data.providers.transport import RestrictedTransport


def main():
    now = datetime(2026, 11, 18, 4, 1, tzinfo=timezone.utc)
    stamp = int(now.timestamp() * 1000)
    key = "NSE_FO|SYNTHETIC"
    mapping = InstrumentProviderMapping(
        mapping_id="fixture", instrument_id="fixture", provider="UPSTOX",
        provider_instrument_id=key, provider_symbol="fixture", exchange="NSE",
        segment="NSE_FO", valid_from=now.date())
    status = pb.FeedResponse(type=pb.market_info, currentTs=stamp)
    status.marketInfo.segmentStatus["NSE_FO"] = pb.NORMAL_OPEN
    book = pb.FeedResponse(type=pb.initial_feed, currentTs=stamp)
    item = book.feeds[key]
    item.requestMode = pb.full_d5
    for i in range(5):
        item.fullFeed.marketFF.marketLevel.bidAskQuote.add(
            bidP=100-i, askP=101+i, bidQ=20, askQ=10)
    snapshot = book.SerializeToString()
    book.type = pb.live_feed
    update = book.SerializeToString()

    def grant(**kwargs):
        uri = ("wss://fixture.upstox.com/market-data-feeder/v3/upstox-developer-api/feeds"
               "?requestId=synthetic&code=fixture")
        return {"status": "success", "data": {"authorized_redirect_uri": uri}}

    class Fixture:
        def send_binary(self, data):
            assert json.loads(data)["data"] == {"mode": "full", "instrumentKeys": [key]}

        def __iter__(self):
            for frame in (status.SerializeToString(), snapshot, update, update):
                yield "binary", frame

    @contextmanager
    def socket(*args, **kwargs):
        yield Fixture()

    duration = timedelta(seconds=5)
    transport = RestrictedTransport(instrument_key=key, allowed_host="fixture.upstox.com",
                                    timeout=duration, clock=lambda: now, authorize=grant,
                                    socket=socket)
    transport.renew(now + duration)
    observer = Observer(mapping=mapping, start=now, end=now+duration, timeout=duration,
                        clock=lambda: now, response_factory=pb.FeedResponse)
    rows = list(observer.run(transport))
    assert [r.reason for r in rows] == [
        "STATUS_RECEIVED", "SNAPSHOT_RECEIVED", "D5_RECEIVED", "DUPLICATE", "END_OF_STREAM"]
    assert rows[-1].updates == 1 and all(r.freshness == "UNKNOWN" for r in rows)
    print("Synthetic V3 observation passed. Exchange quote freshness remains unknown.")


if __name__ == "__main__":
    main()
