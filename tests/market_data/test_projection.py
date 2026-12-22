"""Synthetic observations only."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

import pytest

from quantedge.market_data.projection import project_market


START = datetime(2026, 11, 18, 4, tzinfo=timezone.utc)
STAMP = int(START.timestamp()*1000)
MINUTE = timedelta(minutes=1)


def bar(**updates):
    return NS(**dict(dict(interval="I1", ts=STAMP, open=99, high=102, low=97, close=101,
                          vol=8), **updates))


def project(*bars, stamp=START+MINUTE, level=None, trade=None):
    levels = [NS(bidP=100, askP=101, bidQ=5, askQ=4)]
    if level:
        levels.append(level)
    market = NS(marketLevel=NS(bidAskQuote=levels), marketOHLC=NS(ohlc=bars), ltpc=trade)
    return project_market(market, instrument_id="fixture", start=START, stamp=stamp)


def test_publish_only_elapsed_in_session_provider_minutes():
    assert not project(bar(), stamp=START+MINUTE-timedelta(milliseconds=1)).candles
    result = project(bar(), bar(), bar(ts=STAMP+60000), bar(ts=STAMP-60000), bar(interval="1d"))
    assert len(result.candles) == 1
    assert result.candles[0].close_time == START+MINUTE
    assert result.candles[0].volume == 8
    assert not project().candles


@pytest.mark.parametrize("invalid", [
    bar(ts=STAMP+1), bar(ts=STAMP+120000), bar(low=999), bar(vol=-1), bar(close=100),
])
def test_bad_labels_ohlc_and_conflicts_fail(invalid):
    with pytest.raises(ValueError):
        project(bar(), invalid)


@pytest.mark.parametrize("level", [
    NS(bidP=100, bidQ=5, askP=102, askQ=4),
    NS(bidP=99, bidQ=5, askP=102, askQ=-1),
    NS(bidP=99, bidQ=5, askP=float("nan"), askQ=4),
])
def test_bad_deeper_levels_fail(level):
    with pytest.raises(ValueError):
        project(level=level)


def test_independent_last_trade_clock():
    assert project(trade=NS(ltt=STAMP-1, ltp=99)).price is None
    view = project(trade=NS(ltt=STAMP, ltp=100))
    assert view.price == 100 and view.trade_at == START
    with pytest.raises(ValueError):
        project(trade=NS(ltt=STAMP+60001, ltp=100))
