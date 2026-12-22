"""Synthetic fixtures only. No client libraries, credentials or network."""

import json
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest

from quantedge.market_data.providers.transport import RestrictedTransport
from quantedge.market_data.providers.upstox_stream import AUTHORIZE

NOW = datetime(2026, 11, 18, 4, 1, tzinfo=timezone.utc)
HOST = "fixture.upstox.com"
KEY = "NSE_FO|FIXTURE"
URL = f"wss://{HOST}/market-data-feeder/v3/upstox-developer-api/feeds?requestId=test&code=fixture"
POLICY = {"timeout": 2.0, "verify": True, "follow_redirects": False}


def harness(events=(), url=URL, fail=False):
    calls = []
    now = [NOW]

    def authorize(**kwargs):
        calls.append(kwargs)
        return {"status": "success", "data": {"authorized_redirect_uri": url}}

    class Fake:
        def send_binary(self, data):
            assert type(data) is bytes
            calls.append(json.loads(data))

        def __iter__(self):
            return iter(events)

    @contextmanager
    def socket(uri, **kwargs):
        assert uri.get_secret_value() == url
        calls.append(kwargs)
        if fail:
            raise RuntimeError(url)
        yield Fake()

    return RestrictedTransport(instrument_key=KEY, allowed_host=HOST, timeout=timedelta(seconds=2),
                               authorize=authorize, socket=socket, clock=lambda: now[0]), calls, now


def test_one_key_read_only_contract():
    t, calls, _ = harness([("heartbeat", None), ("binary", b"synthetic")])
    with pytest.raises(PermissionError):
        t.run()
    with pytest.raises(PermissionError), t.observe():
        pytest.fail("Missing authorization")
    assert calls == []
    t.renew(NOW + timedelta(minutes=1))
    with t.observe() as stream:
        assert not hasattr(stream, "send_binary")
        assert calls[:2] == [dict(POLICY, method="GET", url=AUTHORIZE), POLICY]
        assert calls[2]["method"] == "sub"
        assert calls[2]["data"] == {"mode": "full", "instrumentKeys": [KEY]}
        with pytest.raises(RuntimeError), t.observe():
            pytest.fail("Duplicate connection")
        assert list(stream) == [("heartbeat", None), ("binary", b"synthetic")]
    with pytest.raises(PermissionError), t.observe():
        pytest.fail("Grant reused")
    assert len(calls) == 4


@pytest.mark.parametrize("bad", [
    URL.replace("wss://", "ws://"), URL.replace(HOST, "other.upstox.com"),
    URL.replace(HOST, HOST+".example"), URL.replace(HOST, "user@"+HOST),
    URL.replace("feeds?", "other?"), URL + "&code=duplicate", URL + "#extra",
    URL + "&redirect=bad", URL.replace("wss://", "wss://\n"),
])
def test_deny_unknown_endpoint_before_dial(bad):
    t, calls, _ = harness(url=bad)
    t.renew(NOW + timedelta(seconds=1))
    with pytest.raises(PermissionError), t.observe():
        pytest.fail("Invalid grant")
    assert len(calls) == 1


@pytest.mark.parametrize("reason", ["revoke", "expire", "unauthorized"])
def test_terminate_at_expiry_or_revocation(reason):
    t, _, now = harness([("unauthorized", None) if reason == "unauthorized" else ("binary", b"x")])
    t.renew(NOW + timedelta(seconds=1))
    with t.observe() as events:
        if reason == "expire":
            now[0] += timedelta(seconds=1)
        elif reason == "revoke":
            t.revoke()
        with pytest.raises(PermissionError):
            next(events)


def test_no_provider_error_details():
    t, _, _ = harness(fail=True)
    t.renew(NOW + timedelta(seconds=1))
    with pytest.raises(ConnectionError) as err, t.observe():
        pytest.fail("Driver failed")
    assert URL not in str(err.value) and err.value.__context__ is None


@pytest.mark.parametrize("bad", [("binary", b""), ("binary", "text"), ("heartbeat", "payload"),
                                  ("unexpected", None), ("intraday", {})])
def test_fail_closed_on_invalid_events(bad):
    t, _, _ = harness([bad])
    t.renew(NOW + timedelta(seconds=1))
    with t.observe() as events, pytest.raises(ConnectionError):
        next(events)
