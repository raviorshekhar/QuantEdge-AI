"""Synthetic observation-only boundary. No provider or user data."""
from dataclasses import replace
import json
from types import SimpleNamespace

import pytest

from quantedge.api.dashboard import make_server
from quantedge.api.observation import ObservationDesk
from quantedge.api.observation_v2 import serialize
from test_observation_workspace import START, END, SECOND, AT, MINUTE, MAPPING, history, update
from test_v2_server import local


@pytest.fixture
def feed():
    now = [AT + SECOND]
    app = ObservationDesk(mapping=MAPPING, start=START, end=END, cutoff=None, timeout=5*SECOND,
                          clock=lambda: now[0], history=True, synthetic=True, pending_timeout=90*SECOND)
    app.update(update(now[0]))
    app.reconcile(replace(history(15), requested_at=now[0]))
    return app, now


def test_excludes_pending_minute_until_next_rest_batch(feed):
    app, now = feed
    d = json.loads(serialize(app.read()))
    assert d["mode"] == "synthetic_observation" and d["schema_version"] == 2
    assert d["observation"] and d["health"]["quote_age"] == "UNKNOWN"
    assert d["health"]["execution_eligible"] is False and len(d["depth"]) == 5
    assert d["reconciliation"]["outcome"] == "PENDING_HISTORY"
    assert d["reconciliation"]["current_merged"] == 16
    assert [len(d["series"][k]) for k in ("1m", "5m", "15m")] == [15, 3, 1]
    assert not set(d).intersection({"candles", "signals", "position", "opening_range", "capital", "trades"})
    now[0] += MINUTE
    app.update(update(now[0], [16]))
    app.reconcile(replace(history(17), requested_at=now[0]))
    verified = json.loads(serialize(app.read()))
    assert verified["reconciliation"]["complete"] and len(verified["series"]["1m"]) == 17
    now[0] += MINUTE
    app.update(update(now[0], [17]))
    waiting = json.loads(serialize(app.read()))
    assert not waiting["reconciliation"]["complete"] and len(waiting["series"]["1m"]) == 17


@pytest.mark.parametrize("elapsed,status", [(5, "STALE"), (89, "HALTED")])
def test_observation_withdraws_stale_book_and_price(feed, elapsed, status):
    app, now = feed
    now[0] += elapsed*SECOND
    d = json.loads(serialize(app.read()))
    assert d["health"]["status"] == status and d["health"]["price"] is None
    assert not d["depth"] and not d["reconciliation"]["complete"]
    if status == "HALTED":
        assert d["reconciliation"]["outcome"] == "HISTORY_OVERDUE"
        assert not d["series"]["1m"]


@pytest.mark.parametrize("changes", [
    {"missing": 0}, {"expected": 15}, {"complete": True}, {"current_merged": 17},
    {"rest_eligible": 16}, {"pending_deadline": AT.isoformat()}, {"verified_through": None},
    {"pending_open": AT.isoformat()}, {"current_expected": 15},
])
def test_contradictory_coverage_fails_closed(feed, changes):
    raw = feed[0].read()
    raw["reconciliation"].update(changes)
    with pytest.raises(ValueError):
        serialize(raw)


def test_private_read_only_manifest_and_endpoints(feed):
    read = feed[0].read
    for options in [{}, dict(private=True, v2=True), dict(private=True, demo=SimpleNamespace())]:
        with pytest.raises(ValueError):
            make_server(read, 0, observation_v2=True, **options)
    with local(read, private=True, observation_v2=True) as (client, origin, key):
        assert client.get("/snapshot").status_code == 403
        client.headers.update({"Authorization": "Bearer "+key, "Origin": origin})
        response = client.get("/snapshot")
        assert response.status_code == 200 and key not in response.text
        assert response.headers["Cache-Control"] == "no-store"
        assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
        assert client.get("/snapshot", headers={"Origin": "https://example.invalid"}).status_code == 403
        for name in ("chart.js", "observation.js", "observation.css"):
            assert client.get("/"+name).status_code == 200
        for name in ("app.js", "shell.js", "replay.js", "lab.js", "reports.js"):
            assert client.get("/"+name).status_code == 404
        for route in ("/action", "/study", "/ask"):
            assert client.post(route, json={}).status_code == 404


def test_reject_actionable_or_mixed_snapshot(feed):
    raw = feed[0].read()
    for changes in (dict(position={"secret": 123}), dict(signals=[{}]), dict(observation=False),
                    dict(demo=True), dict(health=dict(raw["health"], execution_eligible=True))):
        with pytest.raises(ValueError):
            serialize(dict(raw, **changes))
