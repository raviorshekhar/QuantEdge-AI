"""Offline backend projection. Exercise real controllers with synthetic fixtures only."""

from datetime import timedelta
from decimal import Decimal
import json

import pytest

from quantedge.api.dashboard import _serialize
from quantedge.api.demo import Demo, MINUTE, START, _bar
from quantedge.api.display_v2 import serialize
from quantedge.api.history import History
from quantedge.api.monitor import snapshot
from quantedge.market_data.parquet_store import write_candles


def test_versioned_projection_keeps_private_fields_out_and_v1_unchanged(tmp_path):
    demo = Demo(tmp_path)
    source = demo.read()
    source["private"] = source["health"]["private"] = source["opening_range"]["private"] = "NEVER_SHOW"
    v1 = _serialize(source)
    body = serialize(source)
    assert _serialize(source) == v1
    assert b"NEVER_SHOW" not in body
    assert not {"schema_version", "capital", "series", "initial_capital", "display_depth"} & json.loads(v1).keys()
    assert json.loads(v1)["opening_range"] == {"high": "25114", "low": "25098"}
    result = json.loads(body)
    assert result["mode"] == "demo" and result["schema_version"] == 2
    assert result["opening_range"] == dict(start=START.isoformat(), end=(START+15*MINUTE).isoformat(),
                                          high="25114", low="25098")
    assert result["capital"] == dict(initial="10000", currency="INR", margin=None)
    assert not result["health"]["execution_eligible"]
    assert result["depth"] == [] and result["valuation"] is None
    assert serialize(source) == body


def test_simulated_marks_and_margin_withdraw_stale_evidence(tmp_path):
    demo = Demo(tmp_path)
    signal = demo.run.signal.signal_id
    active = demo.apply("ACCEPT", 0, signal)
    active["display_depth"][0]["private"] = "NEVER_SHOW"
    result = json.loads(serialize(active))
    assert result["depth"] == [dict(bid="25124", ask="25124.25", bid_qty=20, ask_qty=20)]
    assert result["position"]["margin"] == result["capital"]["margin"] == "100"
    assert result["valuation"]["source"] == "Bid"
    assert Decimal(result["valuation"]["unrealized"]) == active["valuation"]["unrealized"]
    recovery = json.loads(serialize(dict(active, recovery="Recovery required")))
    assert not recovery["health"]["fresh"] and not recovery["depth"]
    assert recovery["bid"] is recovery["ask"] is recovery["valuation"] is None
    for _ in range(5):
        stale = demo.apply("TICK", demo.revision, signal)
    result = json.loads(serialize(stale))
    assert result["bid"] is result["ask"] is result["valuation"] is None and not result["depth"]
    assert result["position"] is not None
    finished = json.loads(serialize(demo.apply("FINISH", demo.revision, signal)))
    assert finished["capital"]["margin"] is None
    assert finished["trades"][0]["net"] == finished["net"]


def test_historical_timeframes_only_include_completed_minutes(tmp_path):
    path = tmp_path / "session.parquet"
    bars = [_bar(i) for i in range(17)]
    write_candles(bars, path)
    history = History(path, START.date(), tmp_path)
    for count in range(1, len(bars)+1):
        raw = history.read() if count == 1 else history.apply("STEP", history.revision, None)
        data = json.loads(serialize(raw))
        assert data["mode"] == "history"
        assert data["capital"] is data["opening_range"] is None
        assert data["candles"] == data["series"]["1m"]
        for size in (1, 5, 15):
            series = data["series"][f"{size}m"]
            assert len(series) == count // size
            if not series:
                continue
            block = history.bars[(len(series)-1)*size:len(series)*size]
            assert series[-1] == dict(
                timestamp=block[0].open_time.isoformat(), instrument_id=block[0].instrument_id,
                open=str(block[0].open), close=str(block[-1].close),
                high=str(max(b.high for b in block)), low=str(min(b.low for b in block)),
                volume=sum(b.volume for b in block),
            )
    reset = json.loads(serialize(history.apply("RESET", history.revision, None)))
    assert not reset["series"]["5m"] and len(reset["candles"]) == 1


def test_sample_does_not_invent_missing_volume_or_economics():
    candles = [_bar(i).model_dump(mode="json") for i in range(5)]
    candles[0]["volume"] = None
    candles[1]["volume"] = 0
    result = json.loads(serialize(dict(health={"status": "SAMPLE"}, candles=candles)))
    assert result["mode"] == "sample" and result["capital"] is None
    assert result["series"]["5m"][0]["volume"] is None
    assert result["candles"][1]["volume"] == 0


def test_journal_uses_receipt_clock_and_rejects_early_projection(tmp_path):
    data = snapshot(Demo(tmp_path).run)
    assert json.loads(serialize(data))["mode"] == "journal"
    data["health"]["last_received"] -= timedelta(microseconds=1)
    with pytest.raises(ValueError, match="Unconfirmed"):
        serialize(data)


@pytest.mark.parametrize("issue", ["duplicate", "gap", "instrument", "minute", "range", "mixed", "live"])
def test_invalid_inputs_are_never_published(tmp_path, issue):
    data = Demo(tmp_path).read()
    rows = data["candles"]
    if issue == "duplicate":
        rows.insert(1, rows[0])
    elif issue == "gap":
        del rows[3]
    elif issue == "instrument":
        rows[-1]["instrument_id"] = "OTHER"
    elif issue == "minute":
        rows[0]["timestamp"] = (START+timedelta(seconds=1)).isoformat()
    elif issue == "range":
        data["opening_range"]["high"] += 1
    elif issue == "mixed":
        data["historical"] = True
    else:
        data["observation"] = True
    with pytest.raises(ValueError):
        serialize(data)
