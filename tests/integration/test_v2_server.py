"""Version and security boundaries for the local offline workspace."""

from contextlib import contextmanager
from threading import Thread

import httpx

from quantedge.api.dashboard import make_server
from quantedge.api.demo import Demo


@contextmanager
def local(read, **options):
    with make_server(read, 0, **options) as server:
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}"
            with httpx.Client(base_url=url, trust_env=False) as client:
                yield client, url, server.capability
        finally:
            server.shutdown()
            thread.join()


def test_offline_assets_and_v1_are_isolated(tmp_path):
    demo = Demo(tmp_path)
    with local(demo.read, demo=demo) as (client, _, key):
        client.headers["Authorization"] = "Bearer " + key
        assert client.get("/shell.js").status_code == 404
        assert client.get("/app.js").status_code == 200
        assert "schema_version" not in client.get("/snapshot").json()
    with local(demo.read, v2=True) as (client, _, key):
        assert key and client.get("/snapshot").status_code == 403
        for path in ("/", "/shell.js", "/shell.css"):
            resp = client.get(path)
            assert resp.status_code == 200 and key not in resp.text
            assert "unsafe-inline" not in resp.headers["Content-Security-Policy"]
            assert "frame-ancestors 'none'" in resp.headers["Content-Security-Policy"]
            assert resp.headers["Cache-Control"] == "no-store"
        for path in ("/app.js", "/shell.js?test", "/%2e%2e/.env", "/snapshot?key=invalid"):
            assert client.get(path).status_code == 404
        assert client.post("/action").status_code == 404


def test_v2_protected_actions_and_revision(tmp_path):
    demo = Demo(tmp_path)
    with local(demo.read, demo=demo, v2=True) as (client, origin, key):
        client.headers["Authorization"] = "Bearer " + key
        assert client.get("/snapshot", headers={"Host": "wrong"}).status_code == 403
        assert client.get("/snapshot", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
        response = client.get("/snapshot")
        assert key not in response.text
        d = response.json()
        assert d["schema_version"] == 2 and d["mode"] == "demo"
        action = dict(action="ACCEPT", revision=d["revision"], signal_id=d["signals"][0]["signal_id"])
        assert client.post("/action", json=action).status_code == 403
        client.headers["Origin"] = origin
        assert client.post("/action", headers={"Authorization": "Bearer wrong"}, json=action).status_code == 403
        assert client.post("/action", json=dict(action, price=0)).status_code == 400
        assert client.post("/action", json=dict(action, action="ORDER")).status_code == 400
        assert demo.revision == 0
        filled = client.post("/action", json=action).json()
        assert filled["schema_version"] == 2 and len(filled["depth"]) == 1
        assert filled["position"] and filled["health"]["execution_eligible"] is False
        assert client.post("/action", json=action).status_code == 409
        assert demo.revision == 1


def test_observation_never_exposed_as_offline_v2():
    with local(lambda: dict(observation=True, source="hidden-data"), v2=True) as (client, _, key):
        response = client.get("/snapshot", headers={"Authorization": "Bearer " + key})
        assert response.status_code == 503 and "hidden-data" not in response.text


def test_v2_historical_replay_never_exposes_demo_actions(tmp_path):
    from quantedge.api.demo import START, _bar
    from quantedge.api.history import History
    from quantedge.market_data.parquet_store import write_candles

    path = tmp_path / "synthetic.parquet"
    write_candles([_bar(i) for i in range(16)], path)
    replay = History(path, START.date(), tmp_path)
    with local(replay.read, demo=replay, v2=True) as (client, origin, key):
        client.headers.update({"Authorization": "Bearer " + key, "Origin": origin})
        for asset in ("chart.js", "replay.js", "panels.js", "panels.css"):
            assert client.get("/" + asset).status_code == 200
        state = client.get("/snapshot").json()
        assert len(state["candles"]) == 1
        action = dict(revision=state["revision"], signal_id=None, action="ACCEPT")
        assert client.post("/action", json=action).status_code == 400
        assert client.post("/action", json=dict(action, action="REJECT")).status_code == 400
        final = client.post("/action", json=dict(action, action="FINISH")).json()
        assert len(final["series"]["15m"]) == 1
        assert not final["signals"] and not final["trades"] and not final["depth"]
        assert final["capital"] is final["net"] is final["opening_range"] is None


def test_v2_failed_refresh_never_returns_prior_snapshot(tmp_path):
    demo = Demo(tmp_path)
    first = demo.read()
    with local(lambda: first, v2=True) as (client, _, key):
        client.headers["Authorization"] = "Bearer " + key
        assert client.get("/snapshot").status_code == 200
        first["candles"].append(first["candles"][-1])
        failed = client.get("/snapshot")
        assert failed.status_code == 503 and failed.text == "Snapshot unavailable"
        assert failed.headers["Cache-Control"] == "no-store"
