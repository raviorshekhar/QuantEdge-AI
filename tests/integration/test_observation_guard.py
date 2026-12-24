"""Synthetic supervisor checks over the real loopback serializer."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from quantedge.api.observation_guard import inspect_snapshot
from test_observation_v2 import feed
from test_observation_workspace import AT, MAPPING, MINUTE, SECOND, START, history, update
from test_v2_server import local


def settings(now):
    return dict(plan=SimpleNamespace(begin=AT, end=AT+5*MINUTE, session_start=START, retries=0,
                                    observation_v2=True, history=True, orb_cutoff=None,
                                    timeout_seconds=5, history_pending_timeout_ms=90000),
                mapping=MAPPING, now=now, synthetic=True)


def test_private_monitor_pending_then_catchup_and_stale_stop(feed, monkeypatch):
    app, now = feed
    # Advance both fixture clocks together. Local server startup is not feed time.
    initial = app.last_update
    monkeypatch.setattr("quantedge.api.observation.monotonic",
                        lambda: initial + (now[0] - AT - SECOND).total_seconds())
    with local(app.read, private=True, observation_v2=True) as (client, origin, key):
        client.headers.update({"Authorization": "Bearer "+key, "Origin": origin})
        pending = client.get("/snapshot").json()
        result = inspect_snapshot(pending, **settings(now[0]))
        assert result == dict(status="OBSERVING", history_outcome="PENDING_HISTORY",
                              history_complete=False, depth_levels=5, verified_minutes=15, merged_minutes=16)
        with pytest.raises(ValueError):
            inspect_snapshot(pending, **dict(settings(now[0]), synthetic=False))
        now[0] += MINUTE
        app.update(update(now[0], [16]))
        app.reconcile(replace(history(17), requested_at=now[0]))
        result = inspect_snapshot(client.get("/snapshot").json(), **settings(now[0]))
        assert result["history_complete"] and result["verified_minutes"] == 17
        now[0] += 5*SECOND
        with pytest.raises(ValueError):
            inspect_snapshot(client.get("/snapshot").json(), **settings(now[0]))


@pytest.mark.parametrize("fault", ["wrong_contract", "wrong_bar", "mixed", "tamper", "expired",
                                  "actionable", "disabled", "late", "overdue", "depth"])
def test_untrusted_projection_is_never_logged(feed, fault):
    import json
    from quantedge.api.observation_v2 import serialize
    app, now = feed
    state = settings(now[0])
    data = json.loads(serialize(app.read()))
    if fault == "wrong_contract":
        data["contract"] = "private-fixture"
    elif fault == "wrong_bar":
        data["series"]["1m"][0]["instrument_id"] = "private-fixture"
    elif fault == "mixed":
        data["orders"] = ["private-fixture"]
    elif fault == "tamper":
        data["reconciliation"]["pending_deadline"] = (AT+91*SECOND).isoformat()
    elif fault == "expired":
        state["now"] = state["plan"].end
    elif fault == "actionable":
        data["health"]["execution_eligible"] = True
    elif fault == "disabled":
        state["plan"].history_pending_timeout_ms = None
    elif fault == "late":
        state["now"] += 5*SECOND
    elif fault == "overdue":
        data["now"] = (AT+89*SECOND).isoformat()
        data["reconciliation"]["current_expected"] = 17
        state["now"] = AT+90*SECOND
    else:
        data["depth"].pop()
    with pytest.raises(ValueError, match="^Observation gate failed$"):
        inspect_snapshot(data, **state)


@pytest.mark.parametrize("fault", ["malformed", "initial", "count", "future", "old"])
def test_contradictory_status_is_rejected(feed, fault):
    import json
    from quantedge.api.observation_v2 import serialize
    app, now = feed
    data = json.loads(serialize(app.read()))
    check = data["reconciliation"]
    if fault == "malformed":
        data["depth"][1] = {}
    elif fault == "initial":
        check.update(outcome=None, checked_at=None)
        data["series"]["1m"] = []
    elif fault == "count":
        check["missing"] = True
    elif fault == "future":
        check["checked_at"] = (AT-SECOND).isoformat()
    else:
        check.update(outcome="VERIFIED", pending_open=None, pending_deadline=None,
                     missing=0, first_missing=None, expected=15, current_expected=17)
        now[0] += MINUTE
        data["now"] = now[0].isoformat()
    with pytest.raises(ValueError):
        inspect_snapshot(data, **settings(now[0]))


def test_loopback_server_never_requires_reverse_dns(monkeypatch):
    import socket
    from quantedge.api.dashboard import make_server

    monkeypatch.setattr(socket, "getfqdn", lambda *_: pytest.fail("Unexpected hostname lookup"))
    with make_server(lambda: {}, 0, private=True, observation_v2=True) as server:
        assert server.server_name == "127.0.0.1"
        assert server.server_port == server.socket.getsockname()[1] > 0
        assert server.capability
