"""The relationship demo has no trading, provider or historical data inputs."""

import pytest
from test_v2_server import local

from quantedge.api.demo import Demo
from quantedge.api.flow import synthetic_flow


def test_two_windows_one_known_cohort():
    result = synthetic_flow()
    assert result["mode"] == "SYNTHETIC_ONLY" and result["version"] == "flow/1"
    assert result == synthetic_flow()
    five, ten = result["windows"]["5"], result["windows"]["10"]
    assert five["sectors"] == ten["sectors"]
    assert five["directions"] == ten["directions"] == {"Up": 5, "Down": 2, "Flat": 2}
    assert five["benchmark_momentum"] == "3.92" and ten["benchmark_momentum"] == "6.00"
    assert five["members"][0]["daily"] == "2.78"
    assert five["members"][0]["relative"] == "2.81"
    assert ten["members"][0]["relative"] == "5.00"
    for window in (five, ten):
        assert len({m["name"] for m in window["members"]}) == 9
        assert all(m["reason"] is None for m in window["members"])
        assert len(window["sectors"]) == 4
        assert sum(s["eligible"] for s in window["sectors"]) == 9
        assert sum(s["up"] for s in window["sectors"]) == 5


def test_demo_route_private_and_independent(tmp_path):
    demo = Demo(tmp_path)
    initial = demo.read()
    with local(demo.read, demo=demo, v2=True) as (client, origin, key):
        assert client.get("/flow").status_code == 403
        client.headers["Authorization"] = "Bearer " + key
        assert client.get("/flow", headers={"Origin": "https://example.org"}).status_code == 403
        assert client.post("/flow", headers={"Origin": origin}).status_code == 404
        response = client.get("/flow")
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json() == synthetic_flow()
        assert key not in response.text and demo.path.stem not in response.text
        assert demo.read() == initial
        assert "flow" not in client.get("/snapshot").json()
        demo.apply("STEP", demo.revision, demo.run.signal.signal_id)
        assert client.get("/flow").json() == response.json()


@pytest.mark.parametrize("options", [dict(), dict(v2=True), dict(observation_v2=True, private=True)])
def test_other_servers_never_offer_synthetic_relationships(options):
    with local(lambda: {}, **options) as (client, _, key):
        if key:
            client.headers["Authorization"] = "Bearer " + key
        assert client.get("/flow").status_code == 404
        if not options.get("v2"):
            assert client.get("/flow_chart.js").status_code == 404
