"""Synthetic V3 decoder → manual replay. No provider access or real orders."""
from types import SimpleNamespace as NS

import pytest

from quantedge.instruments.provider_mapping import InstrumentProviderMapping
from quantedge.paper_trading.manual import ManualReplay
from test_manual import S, book
from test_paper_replay import fixture


KEY = "NSE_FO|TEST"


def full_d5(at, bid):
    """Fresh envelope and fresh trade, sufficient depth, no exchange book clock."""
    class SyntheticFeedResponse:
        def ParseFromString(self, raw):
            assert raw == b"fixture"
            self.type = 1
            self.currentTs = int(at.timestamp()) * 1000
            quotes = [NS(bidP=bid-i, askP=bid+i+1, bidQ=10, askQ=10) for i in range(5)]
            market = NS(marketLevel=NS(bidAskQuote=quotes), ltpc=NS(ltt=self.currentTs, ltp=bid))
            full = NS(HasField=lambda name: name == "marketFF", marketFF=market)
            self.feeds = {KEY: NS(requestMode=1, fullFeed=full)}
    return SyntheticFeedResponse


@pytest.mark.parametrize("short", [False, True])
@pytest.mark.parametrize("opened", [False, True])
def test_fresh_v3_trade_and_envelope_cannot_authorize_execution_or_mark(tmp_path, short, opened):
    cfg, bars = fixture(short)
    mapping = InstrumentProviderMapping(
        mapping_id="fixture", instrument_id=cfg.instrument_id, provider="UPSTOX",
        provider_instrument_id=KEY, provider_symbol="fixture", exchange="NSE",
        segment="NSE_FO", valid_from=bars[0].open_time.date())
    path = tmp_path / "demo.db"
    run = ManualReplay.create(path, cfg, mapping=mapping, max_age=3*S)
    for bar in bars[:16]:
        run.completed(bar, bar.close_time)
    accepted = bars[16].open_time+S
    run.decide("ACCEPT", accepted)
    if opened:
        run.depth(book(run, accepted+S))  # Explicit synthetic exchange timestamp.
        assert run.position
    at = accepted + 2*S
    run.depth_frame(b"fixture", full_d5(at, 26000 if opened else 25109),
                    instrument_key=KEY, received_at=at)
    for state in (run, ManualReplay(path)):
        assert state.book.provider_at == state.book.received_at == at
        assert state.book.exchange_at is None and state.trade is None
        assert state.valuation(at)["unrealized"] is None
        if opened:
            assert state.unresolved and state.position
        else:
            assert state.status == "REJECTED" and state.reason == "UNKNOWN_QUOTE_AGE"
            assert not state.position
    recovered = ManualReplay(path)
    recovered.depth(book(recovered, at+S))
    assert not recovered.trade
    if opened:
        assert recovered.unresolved and recovered.valuation(at+S)["unrealized"] is None
    else:
        assert not recovered.position and recovered.status == "REJECTED"
