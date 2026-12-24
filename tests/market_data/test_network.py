"""Fake HTTPS and TLS only. Never open a real connection."""

from datetime import datetime, timedelta, timezone
from email.message import Message
import json
import ssl

from pydantic import SecretStr
import pytest

from quantedge.market_data.providers import network

NOW = datetime(2026, 11, 18, 4, tzinfo=timezone.utc)
HOST = "fixture.upstox.com"
KEY = "NSE_FO|FIXTURE"
URL = f"wss://{HOST}/market-data-feeder/v3/upstox-developer-api/feeds?requestId=demo&code=synthetic"
GRANT = {"status": "success", "data": {"authorized_redirect_uri": URL}}
HISTORY = {"status": "success", "data": {"candles": []}}


def build(**kwargs):
    params = dict(instrument_key=KEY, allowed_host=HOST, timeout=timedelta(seconds=3),
                  clock=lambda: NOW, token=SecretStr("fixture"), expires_at=NOW+timedelta(minutes=1),
                  max_bytes=2048)
    return network.build_transport(**(params | kwargs))


@pytest.fixture
def endpoint(monkeypatch):
    calls = []

    class Fake:
        status = 200
        data = GRANT
        headers = Message()
        headers["Content-Type"] = "application/json"

        def __init__(self, host, timeout, context):
            assert host == "api.upstox.com" and 0 < timeout <= 3
            assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
            assert context.keylog_filename is None

        def set_debuglevel(self, level):
            assert level == 0

        def connect(self):
            self.sock = self

        def settimeout(self, value):
            assert 0 < value <= 3

        def request(self, method, path, headers):
            assert method == "GET" and headers["Authorization"] == "Bearer fixture"
            calls.append(path)

        def getresponse(self):
            return self

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def getheader(self, name, default):
            return self.headers.get(name, default)

        def isclosed(self):
            return getattr(self, "done", False)

        def read1(self, size):
            self.done = True
            return json.dumps(self.data).encode()[:size]

        def close(self):
            calls.append("closed")

    monkeypatch.setattr(network, "HTTPSConnection", Fake)
    monkeypatch.setattr(network.socket, "create_connection", lambda *a, **k: pytest.fail("dial"))
    return Fake, calls


@pytest.mark.parametrize("change", [
    dict(token=SecretStr("")), dict(token=SecretStr("x\nfoo")), dict(max_bytes=0),
    dict(instrument_key="NSE_EQ|ABC"), dict(allow_history="true"),
    dict(allowed_host="external.example"), dict(expires_at=NOW),
])
def test_settings_fail_before_io(endpoint, change):
    with pytest.raises((ValueError, PermissionError)):
        build(**change)
    assert not endpoint[1]


@pytest.mark.parametrize("status", [301, 302, 401, 403, 429, 500])
def test_authorization_failures_no_redirect_or_retry(endpoint, status):
    fake, calls = endpoint
    fake.status = status
    with pytest.raises(PermissionError), build().observe():
        pytest.fail("Unexpected stream")
    assert calls == ["/v3/feed/market-data-feed/authorize", "closed"]


def test_no_unapproved_socket(endpoint):
    fake, _ = endpoint
    fake.data = dict(status="success", data=dict(authorized_redirect_uri=URL.replace(HOST, "other.upstox.com")))
    with pytest.raises(PermissionError), build().observe():
        pytest.fail("Unexpected stream")


def test_history_requires_separate_permission_and_valid_grant(endpoint):
    fake, calls = endpoint
    with pytest.raises(PermissionError):
        network.fetch_intraday(build())
    assert not calls
    fake.data = HISTORY
    transport = build(allow_history=True)
    result = network.fetch_intraday(transport)
    assert result.instrument_key == KEY and result.timeframe == "1m"
    assert result.requested_at == NOW and result.response == HISTORY
    transport.revoke()
    with pytest.raises(PermissionError):
        network.fetch_intraday(transport)
    assert calls == ["/v3/historical-candle/intraday/NSE_FO%7CFIXTURE/minutes/1", "closed"]


def test_size_bound_and_malformed_history(endpoint):
    fake, _ = endpoint
    with pytest.raises(ConnectionError):
        network.fetch_intraday(build(allow_history=True, max_bytes=5))
    with pytest.raises(ConnectionError):
        network.fetch_intraday(build(allow_history=True))
    fake.status = 401
    transport = build(allow_history=True)
    with pytest.raises(PermissionError):
        network.fetch_intraday(transport)
    fake.status = 200
    with pytest.raises(PermissionError):
        network.fetch_intraday(transport)


def test_explicit_socket_host_and_redaction(endpoint, monkeypatch):
    def dial(addr, timeout):
        assert addr == (HOST, 443) and timeout == 3
        raise RuntimeError(URL)

    monkeypatch.setattr(network.socket, "create_connection", dial)
    with pytest.raises(ConnectionError) as err, build().observe():
        pytest.fail("Unexpected stream")
    assert URL not in str(err.value) and err.value.__context__ is None


def test_expiry_and_revocation_cannot_be_extended(endpoint):
    now = [NOW]
    transport = build(clock=lambda: now[0])
    now[0] += timedelta(minutes=1)
    with pytest.raises(PermissionError), transport.observe():
        pytest.fail("Expired stream")
    transport.revoke()
    with pytest.raises(PermissionError):
        transport.renew(now[0] + timedelta(minutes=1))
    assert not endpoint[1]


def test_expiry_during_tls_prevents_get(endpoint, monkeypatch):
    fake, calls = endpoint
    now = [NOW]

    def late_connect(self):
        self.sock = self
        now[0] += timedelta(minutes=1)

    monkeypatch.setattr(fake, "connect", late_connect)
    with pytest.raises(PermissionError), build(clock=lambda: now[0]).observe():
        pytest.fail("Expired stream")
    assert calls == ["closed"]


def test_late_http_body_fails_closed(endpoint, monkeypatch):
    fake, _ = endpoint
    timer = [0]
    monkeypatch.setattr(network, "monotonic", lambda: timer[0])

    def late_body(self, size):
        timer[0] = 3
        return json.dumps(HISTORY).encode()

    monkeypatch.setattr(fake, "read1", late_body)
    with pytest.raises(ConnectionError):
        network.fetch_intraday(build(allow_history=True))


def test_revoke_during_tls_prevents_sending_bearer(endpoint, monkeypatch):
    fake, calls = endpoint
    transport = build()

    def cancelled(self):
        self.sock = self
        transport.revoke()

    monkeypatch.setattr(fake, "connect", cancelled)
    with pytest.raises(PermissionError), transport.observe():
        pytest.fail("Revoked connection")
    assert calls == ["closed"]


def test_discovery_only_returns_hostname(monkeypatch, capsys):
    from quantedge.api import discover_host
    calls = []

    def grant(path, token, budget, limit, **kwargs):
        calls.append(path)
        assert budget() == 10 and limit == 1048576
        return {"status": "success", "data": {"authorized_redirect_uri": URL.replace(HOST, "verified.upstox.com")}}

    monkeypatch.setattr(discover_host, "_get", grant)
    assert discover_host.discover(SecretStr("fixture")) == "verified.upstox.com"
    assert calls == ["/v3/feed/market-data-feed/authorize"]
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("uri", [
    URL, URL.replace(HOST, "xyz.upstox.com"), URL.replace(HOST, "verified.upstox.com.invalid"),
    URL.replace(HOST, "verified.upstox.com:443"), URL.replace(HOST, "user@verified.upstox.com"),
    URL.replace(HOST, "verified.upstox.com") + "&extra=x",
    URL.replace(HOST, "verified.upstox.com").replace("wss:", "https:"),
])
def test_discovery_rejects_placeholder_or_malformed(monkeypatch, uri, capsys):
    from quantedge.api import discover_host
    monkeypatch.setattr(discover_host, "_get", lambda *a, **kw: {
        "status": "success", "data": {"authorized_redirect_uri": uri}})
    with pytest.raises(PermissionError) as error:
        discover_host.discover(SecretStr("fixture"))
    assert error.value.__context__ is None and uri not in str(error.value)
    assert capsys.readouterr() == ("", "")


def test_local_discovery_receipt_contains_host_only(monkeypatch, tmp_path, capsys):
    import sys
    from pathlib import Path
    from types import SimpleNamespace
    from quantedge.api import discover_host

    folder = tmp_path / ".quantedge"
    folder.mkdir(mode=0o700)
    monkeypatch.setattr(Path, "home", staticmethod(lambda: tmp_path))
    monkeypatch.setattr(sys, "argv", ["discover_host"])
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(discover_host, "getpass", lambda prompt: "test-secret")
    calls = []

    def grant(path, *args, **kwargs):
        calls.append(path)
        return {"status": "success", "data": {
            "authorized_redirect_uri": URL.replace(HOST, "verified.upstox.com")}}

    monkeypatch.setattr(discover_host, "_get", grant)
    discover_host.main()
    receipt = folder / "discovered-host.txt"
    assert receipt.stat().st_mode & 0o777 == 0o600
    assert receipt.read_text() == "verified.upstox.com\n"
    with pytest.raises(SystemExit):
        discover_host.main()
    assert calls == ["/v3/feed/market-data-feed/authorize"]
    output = capsys.readouterr()
    assert all(s not in output.out + output.err for s in ("test-secret", "wss:", "code="))


@pytest.mark.parametrize("error,expected", [
    (PermissionError(URL), "ACCESS_DENIED"), (TimeoutError(URL), "TIMEOUT"),
    (ConnectionError(URL), "CONNECTION_OR_HTTP_RESPONSE"),
    (ssl.SSLError(URL), "TLS"), (ValueError(URL), "INVALID_RESPONSE"),
])
def test_discovery_redacts_diagnostics(monkeypatch, error, expected):
    from quantedge.api import discover_host

    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(discover_host, "_get", fail)
    with pytest.raises(discover_host.DiscoveryError) as caught:
        discover_host.discover(SecretStr("fixture"))
    assert str(caught.value) == expected and caught.value.__context__ is None


def test_discovery_http_error_never_follows_redirect(monkeypatch):
    from quantedge.api import discover_host

    def redirect(*args, check_status):
        check_status(302)
        pytest.fail("Redirect must stop the grant")

    monkeypatch.setattr(discover_host, "_get", redirect)
    with pytest.raises(discover_host.DiscoveryError, match="^HTTP_302$") as failure:
        discover_host.discover(SecretStr("fixture"))
    assert failure.value.__context__ is None


@pytest.mark.parametrize("error,expected", [
    (TimeoutError, network.IntradayTimeout), (ValueError, network.InvalidIntradayPayload)])
def test_history_failure_category_without_provider_exception(monkeypatch, error, expected):
    def fail(*args):
        raise error("sensitive-fixture")

    monkeypatch.setattr(network, "_get", fail)
    with pytest.raises(expected) as info:
        network.fetch_intraday(build(allow_history=True))
    assert isinstance(info.value, ConnectionError)
    assert info.value.__context__ is None and "sensitive-fixture" not in str(info.value)


def test_history_dispatch_requires_current_slot(endpoint):
    fake, calls = endpoint
    fake.data = HISTORY
    transport = build(allow_history=True)
    tick = timedelta(microseconds=1)
    for window in [(NOW-tick, NOW), (NOW+tick, NOW+2*tick)]:
        with pytest.raises(network.HistoryWindowElapsed):
            network.fetch_intraday(transport, window=window)
        assert calls == []
    result = network.fetch_intraday(transport, window=(NOW, NOW+tick))
    assert result.requested_at == NOW
    assert len([call for call in calls if "intraday" in call]) == 1


def test_history_slot_expires_during_tls_without_sending(endpoint, monkeypatch):
    fake, calls = endpoint
    now = [NOW]
    end = NOW + timedelta(milliseconds=50)

    def rollover(self):
        self.sock = self
        now[0] = max(now[0], end)

    monkeypatch.setattr(fake, "connect", rollover)
    transport = build(allow_history=True, clock=lambda: now[0])
    with pytest.raises(network.HistoryWindowElapsed):
        network.fetch_intraday(transport, window=(NOW, end))
    assert calls == ["closed"]
    fake.data = HISTORY
    now[0] += timedelta(seconds=2)
    network.fetch_intraday(transport, window=(now[0], NOW+timedelta(minutes=1)))
    assert len([call for call in calls if "intraday" in call]) == 1


@pytest.mark.parametrize("age,date,expected", [
    ("12", "Wed, 18 Nov 2026 04:00:00 GMT", (12, NOW)),
    ("0", "private-fixture", (0, None)),
    ("-1", "Wed, 18 Nov 2026 04:00:00 GMT", (None, NOW)),
    ("123456789012345", "", (None, None)),
])
def test_scheduled_rest_records_only_typed_cache_evidence(endpoint, age, date, expected):
    fake, _ = endpoint
    fake.data = HISTORY
    fake.headers["Age"] = age
    fake.headers["Date"] = date
    fake.headers["Set-Cookie"] = "private-fixture"
    result = network.fetch_intraday(build(allow_history=True), window=(NOW, NOW+timedelta(seconds=1)))
    assert (result.cache_age_seconds, result.server_date) == expected
    assert result.sent_at == result.headers_at == result.body_at == NOW
    assert result.elapsed_us >= 0 and "private-fixture" not in repr(result)
    fake.headers["Age"] = "2"
    fake.headers["Date"] = "Wed, 18 Nov 2026 04:00:00 GMT"
    assert network._cache_metadata(fake.headers) == (None, None)
