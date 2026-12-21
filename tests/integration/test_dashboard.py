"""Local HTTP only. Uses synthetic session fixtures, no external calls."""

from threading import Thread

import httpx
from test_paper_replay import proposal

from quantedge.api.dashboard import make_server
from quantedge.api.monitor import snapshot
from quantedge.paper_trading.replay import PaperReplay


def test_dashboard_reads_recovered_state_only(tmp_path):
    path = tmp_path / "paper.db"
    run, bars = proposal(path)
    def read():
        return dict(snapshot(PaperReplay(path)), unexpected="never expose")
    with make_server(read, 0) as server:
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{server.server_port}",
                              trust_env=False) as client:
                assert "Live disabled" in client.get("/").text
                assert "function chart" in client.get("/app.js").text
                assert client.get("/app.css").status_code == 200
                assert client.get("/snapshot", headers={"Host": "evil.invalid"}).status_code == 403
                assert client.get("/snapshot", headers={"Origin": "null"}).status_code == 403
                assert client.post("/snapshot").status_code >= 400
                response = client.get("/snapshot")
                assert response.headers["cache-control"] == "no-store"
                data = response.json()
                assert "never expose" not in response.text
                assert data["opening_range"] and len(data["candles"]) == 16
                assert data["signals"][0]["status"] == "PENDING"
                assert data["health"]["fresh"] is False
                run.decide("ACCEPT", bars[16].open_time)
                run.simulated_open(bars[16].open, bars[16].open_time)
                assert client.get("/snapshot").json()["position"]["risk"]
                for bar in bars[16:]:
                    run.completed(bar, bar.close_time)
                closed = client.get("/snapshot").json()
                assert closed["position"] is None
                assert closed["trades"][0]["net"] == str(run.trade.net_pnl)
                path.rename(tmp_path / "moved.db")
                assert client.get("/snapshot").status_code == 503
        finally:
            server.shutdown()
            thread.join()


def test_exposure_charges_and_stale_price(tmp_path):
    from quantedge.market_data.live import FeedHealth, FeedSnapshot

    run, bars = proposal(tmp_path / "risk.db")
    at = bars[16].open_time
    run.decide("ACCEPT", at)
    run.simulated_open(bars[16].open, at)
    run.observe(FeedSnapshot(run.config.instrument_id, FeedHealth.STALE, "STALE",
                             None, (), at, at), at)
    view = snapshot(run)
    assert view["health"]["price"] is None
    pos = view["position"]
    assert pos["entry"] != view["signals"][0]["entry"]
    assert pos["target"] != view["signals"][0]["target"]
    assert pos["planned"] != pos["risk"]
    assert pos["estimate"] == pos["risk"] + pos["costs"]
    assert pos["margin"] == run.position["decision"].margin
    for bar in bars[16:]:
        run.completed(bar, bar.close_time)
    row, = snapshot(run)["trades"]
    assert row["opened"] == at < row["closed"]
    assert row["opening_fee"] + row["closing_fee"] == row["charges"]
    assert row["net"] == row["gross"] - row["charges"]
