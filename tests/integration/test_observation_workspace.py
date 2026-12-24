"""Synthetic only. No live sockets or credentials."""

from dataclasses import replace
from datetime import timedelta, timezone
from decimal import Decimal
import json
from threading import Event, Thread
from types import SimpleNamespace

import httpx
import pytest

from quantedge.api.dashboard import _serialize, make_server
from quantedge.api.reconciliation import Outcome, private_recorder
from quantedge.market_data.providers.network import InvalidIntradayPayload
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


@pytest.mark.parametrize("omitted", [(167,), (82,), (0, 167), None, ()])
def test_noon_retest_ambiguity_and_rest_only_coverage(omitted):
    # Synthetic 12:03:10 IST. Multiple causes match exactly the old summary.
    now = START + 168*MINUTE + 10*SECOND
    app = desk(lambda: now, True)
    app.cutoff = None
    app.update(update(now, range(168) if omitted is None else omitted))
    if omitted is None:
        app.history_unavailable(now)
    else:
        response = replace(history(168), requested_at=now)
        for i in reversed(omitted):
            response.response["data"]["candles"].pop(i)
        app.reconcile(response)
    data = json.loads(_serialize(app.read()))
    assert (data["health"]["status"], data["recovery"], len(data["depth"]),
            len(data["candles"])) == ("OBSERVING", "D5_RECEIVED", 5, 168)
    assert not data["signals"] and not data["health"]["execution_eligible"]
    check = data["reconciliation"]
    assert check["complete"] == data["source"].endswith("REST reconciled") == (omitted == ())
    assert check["merged"] == 168
    if omitted is None:
        assert check["outcome"] == "HISTORY_UNAVAILABLE" and check["missing"] is None
    else:
        assert check["expected"] == 168 and check["rest_eligible"] == 168 - len(omitted)
        assert check["missing"] == len(omitted)
        if omitted:
            assert check["outcome"] == "INCOMPLETE_HISTORY"
            assert check["first_missing"] == (START + omitted[0]*MINUTE).isoformat()
            assert check["last_missing"] == (START + omitted[-1]*MINUTE).isoformat()
        else:
            assert check["outcome"] == "VERIFIED"


@pytest.mark.parametrize("early", [True, False])
def test_request_boundary_not_response_time_and_ist_rows(early):
    app = desk(lambda: AT + SECOND, True)
    response = replace(history(17), requested_at=AT - timedelta(microseconds=int(early)))
    rows = response.response["data"]["candles"]
    rows[0][5] = 0
    rows[0][0] = START.astimezone(timezone(timedelta(hours=5, minutes=30))).isoformat()
    rows.extend([[at.isoformat(), *rows[0][1:]] for at in (START-MINUTE, END)])
    rows.reverse()
    result = app.reconcile(response)
    assert result.outcome == Outcome.VERIFIED
    assert result.expected == result.rest_eligible == 16 - int(early)
    assert result.not_closed == 1 + int(early) and result.outside_session == 2
    assert result.latest_rest_open == AT - (1 + int(early))*MINUTE
    check = json.loads(_serialize(app.read()))["reconciliation"]
    assert check["current_expected"] == 16 and check["complete"] is not early
    assert ("REST pending" in app.read()["source"]) == early


@pytest.mark.parametrize("error", [Outcome.OFF_GRID, Outcome.DUPLICATE, Outcome.NO_VOLUME,
                                  Outcome.REVISION, Outcome.INVALID, Outcome.BINDING])
def test_invalid_batch_clears_prior_success(error):
    app = desk(history=True)
    app.reconcile(history())
    response = history()
    rows = response.response["data"]["candles"]
    if error == Outcome.OFF_GRID:
        rows[0][0] = (START+SECOND).isoformat()
    elif error == Outcome.DUPLICATE:
        rows.append(rows[0])
    elif error == Outcome.NO_VOLUME:
        rows[0][5] = None
    elif error == Outcome.REVISION:
        rows[0][5] += 1
    elif error == Outcome.INVALID:
        rows.append(["sensitive-fixture"])
    else:
        response = replace(response, requested_at=AT+SECOND)
    with pytest.raises(ValueError):
        app.reconcile(response)
    data = _serialize(app.read())
    assert b"sensitive-fixture" not in data
    check = json.loads(data)["reconciliation"]
    assert check["outcome"] == error and not check["complete"] and app.verified == 0
    assert len(app.bars) == 16


@pytest.mark.parametrize("error,expected", [
    (ConnectionError, Outcome.UNAVAILABLE), (TimeoutError, Outcome.TIMEOUT),
    (InvalidIntradayPayload, Outcome.INVALID), (PermissionError, Outcome.DENIED),
    (None, Outcome.INCOMPLETE)])
def test_worker_stops_without_dashboard_or_retry(tmp_path, error, expected):
    from quantedge.api.observe import observe
    plan = SimpleNamespace(begin=START, end=END, history=True, session_start=START,
                           retries=1, retry_seconds=0)
    calls = []

    def run(transport):
        yield update()
        pytest.fail("Worker continued past failed history")

    def fetch(transport):
        calls.append("get")
        if error:
            raise error("sensitive-fixture")
        return history(0)

    folder = tmp_path / "checks"
    app = desk(history=True)
    with private_recorder(folder) as app.record:
        observe(plan, app, SimpleNamespace(run=run), SimpleNamespace(revoke=lambda: calls.append("stop")),
                Event(), lambda: AT, history=fetch)
    assert calls == ["get", "stop"]
    file, = folder.iterdir()
    assert file.stat().st_mode & 0o777 == 0o600 and folder.stat().st_mode & 0o777 == 0o700
    assert "sensitive-fixture" not in file.read_text()
    assert json.loads(file.read_text())["outcome"] == expected
    data = json.loads(_serialize(app.read()))
    assert not data["depth"] and not data["signals"] and not data["reconciliation"]["complete"]
    assert data["health"]["status"] == ("AUTH_REQUIRED" if error == PermissionError else "HALTED")


def test_evidence_failure_never_inherits_verified_status(tmp_path):
    folder = tmp_path / "unsafe"
    folder.symlink_to(tmp_path)
    with pytest.raises(OSError):
        with private_recorder(folder):
            pytest.fail("Accepted symlink")
    app = desk(history=True)
    app.reconcile(history())

    def deny(check):
        raise PermissionError("sensitive-fixture")

    app.record = deny
    with pytest.raises(RuntimeError, match="Evidence write failed"):
        app.reconcile(history())
    data = _serialize(app.read())
    assert b"sensitive-fixture" not in data and app.verified == 0
    assert json.loads(data)["reconciliation"]["outcome"] == "EVIDENCE_WRITE_FAILED"


@pytest.mark.parametrize("timeout", [False, True])
def test_worker_discards_response_at_window_end(timeout):
    from quantedge.api.observe import observe
    plan = SimpleNamespace(begin=START, end=END, history=True, session_start=START, retries=0)
    times = [AT]
    app = desk(lambda: times[0], True)
    wire = SimpleNamespace(revoke=Event().set)

    def fetch(transport):
        times[0] = END
        if timeout:
            raise TimeoutError
        return history()

    observe(plan, app, SimpleNamespace(run=lambda _: iter([update()])), wire,
            Event(), lambda: times[0], history=fetch)
    assert app.read()["health"]["status"] == "CLOSED" and app.last_check is None


@pytest.mark.parametrize("delay_ms,missing", [(0, True), (2000, False), (2000, True)])
def test_minute_publication_race(delay_ms, missing):
    """Dec 24 timing and counts only. Synthetic prices and hypothetical publication."""
    from quantedge.api.observe import observe
    boundary = START + 7*MINUTE
    first = boundary - timedelta(seconds=10, microseconds=444441)
    early = boundary + timedelta(microseconds=372972)
    due = boundary + 2*SECOND
    now = [first]
    app = desk(lambda: now[0], True)
    checks, calls = [], []
    app.record = checks.append
    plan = SimpleNamespace(begin=START, end=END, history=True, session_start=START,
                           retries=0, history_delay_ms=delay_ms)
    wire = SimpleNamespace(revoke=lambda: calls.append("stop"))

    def run(_):
        yield update(first, range(6))
        assert app.read()["reconciliation"]["complete"]
        now[0] = early
        yield update(early, [6])
        assert delay_ms and calls == [first]
        pending = json.loads(_serialize(app.read()))
        assert pending["reconciliation"]["current_merged"] == 7
        assert not pending["reconciliation"]["complete"]
        assert pending["health"]["execution_eligible"] is False
        assert pending["depth"] and not pending["signals"]
        now[0] = due - timedelta(microseconds=1)
        yield update(now[0], [])
        assert calls == [first]
        now[0] = due
        yield update(due, [])
        assert not missing
        now[0] += SECOND
        yield update(now[0], [])

    def fetch(_):
        at = now[0]
        calls.append(at)
        now[0] += timedelta(microseconds=50585)
        return replace(history(6 if at < due or missing else 7), requested_at=at)

    observe(plan, app, SimpleNamespace(run=run), wire, Event(), lambda: now[0], history=fetch)
    assert calls == [first, due if delay_ms else early, "stop"]
    initial, final = checks
    assert initial.outcome == Outcome.VERIFIED and initial.expected == 6
    assert final.expected == final.merged == 7
    assert final.fields()["request_offset_us"] == (delay_ms * 1000 if delay_ms else 372972)
    if missing:
        assert final.first_missing == boundary - MINUTE and final.missing == 1
        assert final.outcome == Outcome.INCOMPLETE and not app.read()["depth"]
        assert app.read()["health"]["status"] == "HALTED"
    else:
        assert app.status == "OBSERVING"
        assert final.outcome == Outcome.VERIFIED and final.rest_eligible == 7
        assert app.read()["reconciliation"]["complete"]


def test_delayed_worker_dispatch_rollover_and_stop(monkeypatch):
    from quantedge.api import observe
    now = [AT]
    app = desk(lambda: now[0], True)
    stop = Event()
    slots = []
    plan = SimpleNamespace(session_start=START, begin=AT, end=AT+MINUTE+3*SECOND,
                           retries=0, history=True, history_delay_ms=2000)

    def fetch(_, *, window):
        slots.append(window)
        if len(slots) == 1:
            now[0] = AT+MINUTE
            raise observe.HistoryWindowElapsed
        return replace(history(17), requested_at=now[0])

    def run(_):
        for at in [AT, AT+2*SECOND, AT+MINUTE, AT+MINUTE+2*SECOND]:
            now[0] = at
            yield update(at, range((at-START)//MINUTE))
        stop.set()
        yield update(now[0], [])

    monkeypatch.setattr(observe, "fetch_intraday", fetch)
    revoked = Event()
    observe.observe(plan, app, SimpleNamespace(run=run), SimpleNamespace(revoke=revoked.set),
                    stop, lambda: now[0])
    assert slots == [(AT+2*SECOND, AT+MINUTE), (AT+MINUTE+2*SECOND, plan.end)]
    assert revoked.is_set() and app.verified == 17 and app.status == "OBSERVING"


@pytest.mark.parametrize("finish", ["stop", "deadline", "stale"])
def test_pending_delay_never_blocks_health_or_shutdown(finish):
    from quantedge.api.observe import observe
    now = [AT]
    app = desk(lambda: now[0], True)
    stop, revoked = Event(), Event()
    plan = SimpleNamespace(session_start=START, begin=AT, end=AT+MINUTE, retries=0,
                           history=True, history_delay_ms=10000)

    def run(_):
        yield update()
        now[0] = AT+5*SECOND
        data = app.read()
        assert data["health"]["status"] == "STALE" and not data["depth"]
        assert not data["reconciliation"]["complete"] and not data.get("signals")
        if finish == "stop":
            stop.set()
        elif finish == "deadline":
            now[0] = plan.end
        else:
            yield Observation("STALE", "STREAM_TIMEOUT", now[0])
            return
        yield update(now[0], [])

    observe(plan, app, SimpleNamespace(run=run), SimpleNamespace(revoke=revoked.set), stop,
            lambda: now[0], history=lambda _: pytest.fail("No GET while pending"))
    assert revoked.is_set() and app.last_check is None
    assert app.status == ("STALE" if finish == "stale" else "OBSERVING")
