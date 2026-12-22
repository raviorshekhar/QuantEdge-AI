"""Offline synthetic Upstox V3 binary probe. Requires externally generated bindings."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import MarketDataFeed_pb2 as pb

from quantedge.market_data.depth import decode_depth


def main():
    now = datetime(2026, 11, 18, 4, 1, tzinfo=timezone.utc)
    key = "NSE_FO|SYNTHETIC"
    msg = pb.FeedResponse(type=pb.live_feed, currentTs=int(now.timestamp() * 1000))
    item = msg.feeds[key]
    item.requestMode = pb.full_d5
    levels = item.fullFeed.marketFF.marketLevel.bidAskQuote
    for index in range(5):
        levels.add(bidP=100-index, askP=101+index, bidQ=20, askQ=10)

    def decode(at=now):
        return decode_depth(msg.SerializeToString(), pb.FeedResponse, instrument_key=key,
                            instrument_id="DEMO", received_at=at)

    book = decode()
    assert book.side(True) == (Decimal(101), 10)
    assert book.side(False) == (Decimal(100), 20)
    assert book.provider_at == now and book.exchange_at is None
    for case in ("initial", "future", "ltpc", "d30", "crossed", "unsorted", "wrong key"):
        old = msg.SerializeToString()
        if case == "initial":
            msg.type = pb.initial_feed
        elif case == "ltpc":
            msg.feeds[key].requestMode = pb.ltpc
            msg.feeds[key].ltpc.ltp = 100
        elif case == "d30":
            msg.feeds[key].requestMode = pb.full_d30
        elif case == "crossed":
            msg.feeds[key].fullFeed.marketFF.marketLevel.bidAskQuote[0].bidP = 102
        elif case == "unsorted":
            msg.feeds[key].fullFeed.marketFF.marketLevel.bidAskQuote[1].bidP = 101
        elif case == "wrong key":
            msg.feeds["NSE_FO|OTHER"].ltpc.ltp = 100
        try:
            decode(now - timedelta(seconds=1) if case == "future" else now)
        except ValueError:
            msg.ParseFromString(old)
        else:
            raise AssertionError("Unexpected acceptance of " + case)
    print("Synthetic D5 projection passed. Seven incompatible frames rejected.")


if __name__ == "__main__":
    main()
