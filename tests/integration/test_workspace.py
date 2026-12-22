"""Synthetic interactive browser contracts. No provider access or real prices."""

from concurrent.futures import ThreadPoolExecutor
from threading import Thread

import httpx
import pytest

from quantedge.api.dashboard import make_server
from quantedge.api.demo import COUNT, START, Demo, _bar
from quantedge.api.history import History
from quantedge.market_data.parquet_store import write_candles


def apply(demo, action):
    return demo.apply(action, demo.revision, demo.run.signal.signal_id)


def test_workspace_valuation_and_replay(tmp_path):
    demo = Demo(tmp_path)
    assert demo.read()["remaining"] == 60 and "backtest" not in demo.read()
    first = apply(demo, "ACCEPT")
    assert first["position"] and first["valuation"]["fresh"]
    assert first["valuation"]["source"] == "Bid"
    assert apply(demo, "RESET") is None
    for _ in range(5):
        stale = apply(demo, "TICK")
    assert stale["valuation"]["unrealized"] is None and stale["bid"] is None
    for _ in range(3):
        updated = apply(demo, "TICK")
    assert updated["valuation"]["fresh"]
    assert updated["valuation"]["unrealized"] != first["valuation"]["unrealized"]
    recovered = Demo(tmp_path)
    assert recovered.run.position == demo.run.position
    assert recovered.run.at == demo.run.at
    final = apply(recovered, "FINISH")
    assert len(final["candles"]) == COUNT and final["backtest"]["trades"] == 1
    assert final["trades"][0]["gross"] - final["trades"][0]["charges"] == final["net"]
    assert apply(recovered, "RELOAD")["trades"] == final["trades"]


def test_playback_speed_does_not_change_fill(tmp_path):
    runs = []
    for name in ("fast", "finish"):
        folder = tmp_path / name
        folder.mkdir()
        demo = Demo(folder)
        apply(demo, "ACCEPT")
        if name == "fast":
            for _ in range(6):
                apply(demo, "FAST")
        runs.append(apply(demo, "FINISH"))
    assert runs[0]["trades"] == runs[1]["trades"]
    assert runs[0]["backtest"] == runs[1]["backtest"]


def test_expired_opportunity_never_reopens(tmp_path):
    demo = Demo(tmp_path)
    assert apply(demo, "STEP")["signals"][0]["status"] == "EXPIRED"
    assert apply(demo, "ACCEPT") is None
    assert apply(demo, "RESET")["signals"][0]["status"] == "PENDING"
    assert apply(demo, "REJECT")["signals"][0]["status"] == "REJECTED"
    assert apply(demo, "FINISH")["trades"] == []


def test_decision_concurrent_replay_is_idempotent(tmp_path):
    demo = Demo(tmp_path)
    signal = demo.run.signal.signal_id
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: demo.apply("ACCEPT", 0, signal), range(2)))
    assert results.count(None) == 1
    assert [e["type"] for e in demo.read()["events"]].count("ENTRY_FILL") == 1


def test_history_strict_prefix_and_restart(tmp_path):
    path = tmp_path / "history.parquet"
    write_candles([_bar(i) for i in range(80)], path)
    replay = History(path, START.date(), tmp_path)
    assert len(replay.read()["candles"]) == 1
    assert replay.apply("ACCEPT", 0, None) is None
    assert len(replay.apply("STEP", 0, None)["candles"]) == 2
    assert replay.apply("FINISH", 0, None) is None
    assert replay.apply("FAST", 1, None)["historical"]
    resumed = History(path, START.date(), tmp_path)
    assert len(resumed.read()["candles"]) == 32
    assert len(resumed.apply("FINISH", 0, None)["candles"]) == 80
    assert len(resumed.apply("RESET", 1, None)["candles"]) == 1
    assert "net" not in resumed.read()
    bad = tmp_path / "missing.parquet"
    write_candles([_bar(0), _bar(2)], bad)
    with pytest.raises(ValueError):
        History(bad, START.date(), tmp_path)


def test_mutation_security(tmp_path):
    demo = Demo(tmp_path)
    with make_server(demo.read, 0, demo=demo) as server:
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}"
            with httpx.Client(base_url=url, trust_env=False) as client:
                action = dict(action="ACCEPT", revision=0, signal_id=demo.run.signal.signal_id)
                assert client.get("/snapshot").status_code == 403
                assert client.post("/action", json=action).status_code == 403
                client.headers["Authorization"] = "Bearer " + server.capability
                assert client.post("/action", json=action).status_code == 403
                client.headers["Origin"] = url
                for h in ({"Host": "evil.invalid"}, {"Origin": "null"},
                          {"Sec-Fetch-Site": "cross-site"}, {"Authorization": "Bearer fake"}):
                    assert client.post("/action", json=action, headers=h).status_code == 403
                for args in ({"price": "100"}, {"quantity": 10}, {"revision": False},
                             {"action": "LIVE"}, {"timestamp": "now"}, {"revision": "1" * 520}):
                    assert client.post("/action", json={**action, **args}).status_code == 400
                assert client.post("/action", content="{}").status_code == 400
                assert client.post("/action", json={**action, "signal_id": "wrong"}).status_code == 409
                assert demo.revision == 0 and not demo.run.position
                response = client.post("/action", json=action)
                assert response.status_code == 200 and response.json()["position"]
                assert server.capability not in response.text
                assert client.post("/action", json=action).status_code == 409
        finally:
            server.shutdown()
            thread.join()


def test_second_process_and_stale_reset_blocked(tmp_path):
    from quantedge.api.monitor import state_owner
    from quantedge.paper_trading.journal import JournalConflict

    with state_owner(tmp_path):
        with pytest.raises(SystemExit, match="already in use"), state_owner(tmp_path):
            pytest.fail("acquired duplicate lease")
    with state_owner(tmp_path):
        first = Demo(tmp_path)
        stale = Demo(tmp_path)
        apply(first, "ACCEPT")
        with pytest.raises(JournalConflict):
            stale.read()
        with pytest.raises(JournalConflict):
            apply(stale, "RESET")
        assert Demo(tmp_path).run.position == first.run.position
