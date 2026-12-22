"""Synthetic only. No live sockets or credentials."""

from decimal import Decimal
from threading import Event, Thread
from types import SimpleNamespace

import httpx
import pytest

from quantedge.api.dashboard import make_server
from quantedge.api.demo import ID, MINUTE, START, END, SECOND, _bar
from quantedge.api.observation import ObservationDesk
from quantedge.market_data.live import IntradayHistory
from quantedge.market_data.observation import Observation
from quantedge.market_data.projection import MarketView


AT = START + 16*MINUTE
MAPPING = SimpleNamespace(instrument_id=ID, provider_symbol="Synthetic futures",
                          provider_instrument_id="NSE_FO|DEMO")


def desk(clock=lambda: AT, history=False):
    return ObservationDesk(mapping=MAPPING, start=START, end=END, cutoff=END,
                           timeout=5*SECOND, clock=clock, history=history, synthetic=True)


def update(at=AT, bars=range(16), price=25120):
    levels = tuple((Decimal(price-i-1), 10, Decimal(price+i+1), 15) for i in range(5))
    view = MarketView(Decimal(price), at, levels, tuple(_bar(i) for i in bars))
    return Observation("OBSERVING", "D5_RECEIVED", at, at, 1, market=view)


def history(count=16, key=MAPPING.provider_instrument_id):
    rows = []
    for i in range(count):
        b = _bar(i)
        rows.append([b.open_time.isoformat(), b.open, b.high, b.low, b.close, b.volume, 0])
    return IntradayHistory(key, "1m", AT, dict(status="success", data={"candles": rows}))


def test_observed_only_http():
    app = desk()
    app.update(update())
    with make_server(app.read, 0, private=True) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{server.server_port}", trust_env=False) as client:
                assert client.get("/snapshot").status_code == 403
                client.headers["Authorization"] = "Bearer " + server.capability
                snapshot = client.get("/snapshot").json()
                assert snapshot["observation"] and not snapshot["demo"]
                assert snapshot["position"] is None and not snapshot["trades"]
                assert not snapshot["health"]["execution_eligible"]
                assert snapshot["health"]["quote_age"] == "UNKNOWN"
                assert len(snapshot["depth"]) == 5 and snapshot["bid"] == "25119"
                assert snapshot["signals"][0]["status"] == "OBSERVED"
                assert client.post("/action", json={"action": "ACCEPT"}).status_code == 404
        finally:
            server.shutdown()
            worker.join()


def test_clock_silence_withholds_indications_and_signals():
    now = [AT]
    app = desk(lambda: now[0])
    app.update(update())
    original = app.read()["signals"]
    now[0] += 5*SECOND
    data = app.read()
    assert data["health"]["status"] == "STALE"
    assert not data["depth"] and not data.get("signals") and not data["health"]["price"]
    app.update(update(now[0], []))
    assert app.read()["signals"] == original
    app.update(Observation("DISCONNECTED", "END_OF_STREAM", now[0]))
    assert not app.read()["depth"]


def test_reconcile_only_closed_complete_prefix():
    app = desk(history=True)
    app.update(update(bars=[15]))
    assert not app.read().get("opening_range")
    with pytest.raises(ValueError):
        app.reconcile(history(key="wrong"))
    app.reconcile(history(14))
    assert not app.read().get("signals")
    app.reconcile(history(17))
    data = app.read()
    assert len(data["candles"]) == 16 and data["signals"][0]["direction"] == "LONG"
    revised = history()
    revised.response["data"]["candles"][0][5] += 1
    with pytest.raises(ValueError):
        app.reconcile(revised)


def test_recovery_limits_and_auth_stop():
    from quantedge.api.observe import observe
    plan = SimpleNamespace(begin=START, end=END, history=True, session_start=START,
                           retries=1, retry_seconds=0)
    calls = []
    wire = SimpleNamespace(revoke=lambda: calls.append("revoke"))

    def run(transport):
        calls.append("subscribe")
        yield update()
        yield Observation("DISCONNECTED", "END_OF_STREAM", AT)

    def fetch(transport):
        calls.append("get")
        return history()

    app = desk(history=True)
    args = (plan, app, SimpleNamespace(run=run), wire, Event(), lambda: AT)
    observe(*args, history=fetch)
    assert calls == ["subscribe", "get", "subscribe", "revoke"]
    assert not app.read()["depth"]
    calls.clear()

    def unauthorized(transport):
        raise PermissionError

    observe(*args, history=unauthorized)
    assert calls == ["subscribe", "revoke"]
    assert app.read()["health"]["status"] == "AUTH_REQUIRED"


def test_heartbeat_does_not_rejuvenate_depth_when_wall_clock_stalls(monkeypatch):
    from quantedge.api import observation
    tick = [0]
    monkeypatch.setattr(observation, "monotonic", lambda: tick[0])
    app = desk()
    app.update(update())
    tick[0] = 5
    app.update(Observation("OBSERVING", "HEARTBEAT", AT, AT))
    assert app.read()["health"]["status"] == "STALE"
    assert app.read()["health"]["update_age_ms"] == 5000
    assert not app.read()["depth"]


def test_launch_connects_only_via_private_read_only_server(monkeypatch):
    from quantedge.api import observe
    start = AT
    monkeypatch.setattr(observe, "datetime", SimpleNamespace(now=lambda zone: AT))
    plan = SimpleNamespace(session_start=start, begin=start, end=start+2*MINUTE,
                           timeout_seconds=5, max_bytes=1024, history=False,
                           orb_cutoff=None, host="fixture.upstox.com", clock_tolerance_ms=1000)
    mapping = SimpleNamespace(**vars(MAPPING), provider="UPSTOX", segment="NSE_FO", exchange="NSE",
                              valid_from=start.date(), valid_to=None)
    calls = []

    def build(**kwargs):
        assert kwargs["expires_at"] == plan.end and not kwargs["allow_history"]
        return SimpleNamespace(revoke=lambda: calls.append("revoked"))

    def local(read, port, **kwargs):
        assert kwargs["private"] and not kwargs.get("controller")
        assert not kwargs["finished"]() and read()["observation"] and port == 0
        assert not read()["health"]["execution_eligible"]
        calls.append("local")

    monkeypatch.setattr(observe, "build_transport", build)
    monkeypatch.setattr(observe, "serve_local", local)
    observe.launch(plan, mapping, object, None)
    assert calls == ["local", "revoked"]


def test_network_clock_fails_closed_before_server_poll(monkeypatch):
    from quantedge.api import observe
    tick = [0]
    monkeypatch.setattr(observe, "datetime", SimpleNamespace(now=lambda zone: AT))
    monkeypatch.setattr(observe, "monotonic", lambda: tick[0])
    plan = SimpleNamespace(session_start=AT, begin=AT, end=AT+MINUTE, timeout_seconds=5,
                           max_bytes=1024, history=False, orb_cutoff=None,
                           host="fixture.upstox.com", clock_tolerance_ms=100)
    mapping = SimpleNamespace(**vars(MAPPING), provider="UPSTOX", segment="NSE_FO", exchange="NSE",
                              valid_from=AT.date(), valid_to=None)
    clocks = []

    def build(**kwargs):
        clocks.append(kwargs["clock"])
        return SimpleNamespace(revoke=lambda: None)

    def local(read, port, **kwargs):
        assert clocks[0]() == AT
        tick[0] = 0.1
        with pytest.raises(PermissionError):
            clocks[0]()
        tick[0] = 0
        assert kwargs["finished"]()

    monkeypatch.setattr(observe, "build_transport", build)
    monkeypatch.setattr(observe, "serve_local", local)
    observe.launch(plan, mapping, object, None)
