"""Single-session offline reports. No market connections."""
from datetime import timedelta
from decimal import Decimal
import json

import pytest
from test_paper_replay import fixture
from test_v2_server import local

from quantedge.api.demo import Demo, MINUTE, START, _bar
from quantedge.api.display_v2 import serialize
from quantedge.api.monitor import snapshot
from quantedge.api.reports import _excursions, _forward
from quantedge.paper_trading.replay import PaperReplay


def advance(demo, action):
    return json.loads(serialize(demo.apply(action, demo.revision, demo.run.signal.signal_id)))


def test_expiry_and_forward_visibility(tmp_path):
    demo = Demo(tmp_path)
    event = advance(demo, "STEP")["report"]["edge"]
    assert event["counts"]["expired"] == 1 and event["decision"] is None
    assert event["measured"] == 0 and event["latency_us"] is None
    for _ in range(4):
        updated = advance(demo, "STEP")["report"]
    assert updated["edge"]["measured"] == 1
    assert updated["edge"]["forward"][0]["points"] == "6"
    assert updated["edge"]["context"] == event["context"]
    assert updated["excursions"] is None
    final = advance(demo, "FINISH")["report"]
    assert final["edge"]["measured"] == 4 and not final["closed"]
    assert final["edge"]["forward"][0] == updated["edge"]["forward"][0]


def test_forward_short_direction_gap_and_volume():
    bars = [_bar(i) for i in range(21)]
    anchor = bars[15].close_time
    assert _forward(bars, anchor, "SHORT")[0]["points"] == "-6"
    for invalid in [bars[:16]+bars[17:], bars[:-1]+[bars[-1].model_copy(update={"volume":0})]]:
        assert _forward(invalid, anchor, "LONG")[0]["points"] is None


def test_recovered_journal_delayed_proposal_cannot_gain_an_anchor(tmp_path):
    cfg, bars = fixture()
    path = tmp_path/"late.db"
    run = PaperReplay.create(path, cfg)
    for bar in bars[:15]:
        run.completed(bar, bar.close_time)
    run.completed(bars[15], bars[16].close_time)
    def edge():
        restored = PaperReplay(path)
        raw = dict(snapshot(restored), events=restored.recovered_events())
        return json.loads(serialize(raw))["report"]["edge"]
    before = edge()
    run.completed(bars[16], bars[16].close_time)
    after = edge()
    assert before["context"] == after["context"]
    assert after["context"]["coverage"] == 16
    assert after["withheld"] and not after["forward"]


def test_actual_risk_and_excursion_bounds(tmp_path):
    demo = Demo(tmp_path)
    advance(demo, "TICK")
    initial = advance(demo, "ACCEPT")["report"]
    assert initial["edge"]["latency_us"] == "1000000"
    assert initial["excursions"]["mfe"] is None
    assert initial["edge"]["counts"]["accepted"] == 1
    final = advance(demo, "FINISH")["report"]
    trade = demo.run.trade
    assert Decimal(final["journal"]["net_r"]) == trade.realized_net_r
    assert Decimal(final["journal"]["filled"]) == trade.accounting.risk.filled_risk_amount
    assert final["excursions"]["bars"] == 368
    assert final["excursions"]["from_time"] == (START+17*MINUTE).isoformat()


def test_short_intrabar_exit_excludes_ambiguous_extremes():
    bars = [_bar(i) for i in range(3)]
    trade = dict(opened=(START+timedelta(seconds=1)).isoformat(), closed=bars[-1].close_time.isoformat(),
                 entry=str(bars[1].open), direction="SHORT", reason="STOP_LOSS")
    row = _excursions(bars, trade, bars[-1].close_time)
    assert row["bars"] == 1
    assert Decimal(row["mfe"]) == bars[1].open-bars[1].low
    assert Decimal(row["mae"]) == bars[1].high-bars[1].open


def test_decision_and_rejection_reason(tmp_path):
    row = advance(Demo(tmp_path), "REJECT")["report"]["edge"]
    assert row["rejection_reasons"] == {"manual":1}
    assert row["counts"]["rejected"] == 1 and row["latency_us"] == "0"


@pytest.mark.parametrize("bad", ["STALE","AUTH_REQUIRED","SYNCING","HISTORY_CONFLICT","UNKNOWN"])
def test_unverified_data_is_not_a_zero(tmp_path, bad):
    d = Demo(tmp_path).read()
    d["health"]["status"] = bad
    r = json.loads(serialize(d))["report"]
    assert r["unavailable"] and r["closed"] is None and r["regime"] is None


def test_only_current_local_evidence_can_be_queried(tmp_path):
    demo = Demo(tmp_path)
    with local(demo.read, demo=demo, v2=True) as (client, origin, key):
        assert client.post("/ask",json={}).status_code == 403
        client.headers["Authorization"] = "Bearer "+key
        current = client.get("/snapshot").json()
        payload = dict(evidence_id=current["evidence_id"], question="What happened to the signal?")
        assert client.post("/ask",json=payload).status_code == 403
        client.headers["Origin"] = origin
        reply = client.post("/ask",json=payload)
        assert reply.status_code == 200 and "PENDING" in reply.json()["result"]["answer"]
        assert key not in reply.text
        for invalid in [dict(payload,net=100),dict(payload,question=["net"]),dict(payload,question="x"*501)]:
            assert client.post("/ask",json=invalid).status_code==400
        assert client.post("/study",json=dict(evidence_id=payload["evidence_id"],buy="1",sell="1",slippage="1")).status_code==400
        final = advance(demo,"FINISH")
        assert client.post("/ask",json=payload).status_code==409
        comparison = client.post("/study",json=dict(evidence_id=final["evidence_id"],buy="2",sell="3",slippage="1"))
        assert comparison.json()["result"]["baseline"]["net"]==final["backtest"]["net"]
        assert client.get("/snapshot").json()==final
    with local(demo.read, demo=demo) as (client, origin, key):
        for path in ("/ask","/study"):
            assert client.post(path,json={}).status_code==404
