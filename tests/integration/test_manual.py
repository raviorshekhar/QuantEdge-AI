"""Synthetic depth and synthetic economics. No claim of executable market liquidity."""

from datetime import timedelta
from decimal import Decimal as D

import pytest

from quantedge.market_data.depth import Depth, decode_depth
from quantedge.paper_trading.manual import ManualReplay
from quantedge.paper_trading.replay import PaperReplay
from quantedge.paper_trading.journal import JournalConflict
from test_paper_replay import fixture

S = timedelta(seconds=1)


def setup(path, short=False, **kwargs):
    cfg, bars = fixture(short, **kwargs)
    run = ManualReplay.create(path, cfg, max_age=3*S)
    for b in bars[:16]:
        run.completed(b, b.close_time)
    at = bars[16].open_time + S
    run.decide("ACCEPT", at)
    return run, bars, at


def book(run, at, delay=0, **updates):
    data = dict(instrument_id=run.config.instrument_id, bid=D("25109"), ask=D("25110"),
                bid_qty=10, ask_qty=10, exchange_at=at, provider_at=at, received_at=at+delay*S)
    return Depth(**dict(data, **updates))


@pytest.mark.parametrize("short", [True, False])
def test_manual_frozen_and_recovered(tmp_path, short):
    path = tmp_path / "demo.db"
    run, bars, at = setup(path, short)
    assert run.status == "ACCEPTED"
    with pytest.raises(ValueError):
        run.simulated_open(D("25109"), at)
    run.depth(book(run, at))
    assert not run.position
    run.depth(book(run, at + S))
    assert run.position["entry_price"] == (25109 if short else 25110)
    assert run.acceptance_sizing.at == at
    assert run.position["risk"].plan == run.plan
    assert run.valuation(at + S)["unrealized"] == -20
    assert run.valuation(at + 4*S)["unrealized"] is None
    assert run.valuation(at + S)["source"] == ("Ask" if short else "Bid")
    run = ManualReplay(path)
    run.depth(book(run, at + S))
    extreme = bars[16].model_copy(update={"low": D(24000), "high": D(27000)})
    run.completed(extreme, extreme.close_time)
    assert run.position
    for b in bars[17:]:
        run.completed(b, b.close_time)
    assert run.trade.net_pnl == run.trade.gross_pnl - run.trade.charges
    assert not run.valuation(run.at)["fresh"]
    assert ManualReplay(path).trade == run.trade
    with pytest.raises(JournalConflict):
        PaperReplay(path)


@pytest.mark.parametrize("kw,reason", [
    ({"ask_qty": 9}, "INSUFFICIENT_DEPTH"),
    ({"delay": 3}, "INVALID_OR_STALE_DEPTH"),
    ({"ask": D("25110.01")}, "INVALID_OR_STALE_DEPTH"),
    ({"ask": D("26000")}, "INVALID_GAP"),
])
def test_no_retry(tmp_path, kw, reason):
    run, _, at = setup(tmp_path / "demo.db")
    run.depth(book(run, at+S, **kw))
    run.depth(book(run, at+6*S))
    assert run.reason == reason and run.position is None


@pytest.mark.parametrize("action", ["expiry", "invalidate", "missing"])
def test_no_resurrection(tmp_path, action):
    run, _, at = setup(tmp_path / "demo.db")
    if action == "invalidate":
        run.invalidate(at+S)
    if action == "missing":
        run.advance(run.signal.expires_at)
    run.depth(book(run, run.signal.expires_at))
    assert not run.position and run.status in ("EXPIRED", "INVALIDATED")


def test_depth_exit_after_fill(tmp_path):
    run, _, at = setup(tmp_path / "demo.db")
    run.depth(book(run, at+S))
    run.depth(book(run, at+2*S, bid=D("25090"), ask=D("25091")))
    assert run.trade.exit_price == D("25090")
    assert run.trade.exit_reason.value == "STOP_LOSS"


def test_cannot_expand_filled_risk(tmp_path):
    run, _, at = setup(tmp_path / "demo.db", budget=D(505))
    assert run.plan.quantity == 10
    run.depth(book(run, at+S, ask=D(25121)))
    assert run.reason == "FILLED_RISK_LIMIT" and not run.position


def test_reject_non_binary_depth():
    with pytest.raises(ValueError):
        decode_depth(b"", None, instrument_key="NSE_FO|test", instrument_id="test", received_at=None)


@pytest.mark.parametrize("method", ["quote", "clock"])
def test_missing_history_cannot_close_or_mark_exposure(tmp_path, method):
    path = tmp_path / "gap.db"
    run, _, at = setup(path)
    run.depth(book(run, at + S))
    if method == "quote":
        run.depth(book(run, at + 121*S, bid=D(25199), ask=D(25200)))
    else:
        run.advance(run.session.square_off)
    recovered = ManualReplay(path)
    assert recovered.position and recovered.unresolved and not recovered.trade
    assert recovered.health == "UNRESOLVED"
    assert recovered.valuation(recovered.at)["unrealized"] is None


def test_invalid_wire_never_retries(tmp_path):
    path = tmp_path / "malformed.db"
    run, _, at = setup(path)
    with pytest.raises(JournalConflict):
        run.depth_frame(b"", None, instrument_key="NSE_FO|fixture", received_at=at+S)
    recovered = ManualReplay(path)
    assert recovered.status == "CANCELLED"
    with pytest.raises(JournalConflict):
        recovered.depth(book(run, at+2*S))


def test_mapping_and_subscription(tmp_path):
    import json
    from quantedge.instruments.provider_mapping import InstrumentProviderMapping
    from quantedge.market_data.depth import subscription

    cfg, bars = fixture()
    key = "NSE_FO|TEST"
    mapping = InstrumentProviderMapping(
        mapping_id="demo", instrument_id=cfg.instrument_id, provider="UPSTOX",
        provider_instrument_id=key, provider_symbol="fixture", exchange="NSE",
        segment="NSE_FO", valid_from=bars[0].open_time.date(),
    )
    assert json.loads(subscription(key))["data"] == {"mode": "full", "instrumentKeys": [key]}
    with pytest.raises(ValueError):
        subscription("NSE_INDEX|NIFTY")
    with pytest.raises(ValueError):
        ManualReplay.create(tmp_path / "bad.db", cfg, max_age=S, mapping=mapping.model_copy(
            update={"instrument_id": "wrong"}))
    path = tmp_path / "valid.db"
    ManualReplay.create(path, cfg, max_age=S, mapping=mapping)
    run = ManualReplay(path)
    assert run.mapping == mapping
    with pytest.raises(JournalConflict):
        run.depth_frame(b"malformed", None, instrument_key=key, received_at=run.at)
    assert ManualReplay(path).health == "HISTORY_CONFLICT"


def test_new_envelope_cannot_refresh_an_old_or_untimed_book(tmp_path):
    run, _, at = setup(tmp_path / "envelope.db")
    run.depth(book(run, at+S, exchange_at=at))
    assert not run.position
    run.depth(book(run, at+2*S, exchange_at=None))
    assert not run.position and run.reason == "UNKNOWN_QUOTE_AGE"
    stale, _, at = setup(tmp_path / "stale.db")
    stale.depth(book(stale, at+4*S, exchange_at=at+S))
    assert not stale.position and stale.reason == "INVALID_OR_STALE_DEPTH"


def test_fresh_envelope_never_marks_or_exits_an_untimed_book(tmp_path):
    run, _, at = setup(tmp_path / "exit.db")
    run.depth(book(run, at+S))
    run.depth(book(run, at+2*S, exchange_at=None, bid=D(26000), ask=D(26001)))
    assert run.position and run.unresolved and not run.trade
    assert run.valuation(run.at)["unrealized"] is None


def test_mark_reports_exchange_time_even_when_provider_is_delayed(tmp_path):
    run, _, at = setup(tmp_path / "delayed.db")
    run.depth(book(run, at+S/2))
    run.depth(book(run, at+2*S, exchange_at=at+S))
    mark = run.valuation(run.at)
    assert mark["fresh"] and mark["as_of"] == at+S
