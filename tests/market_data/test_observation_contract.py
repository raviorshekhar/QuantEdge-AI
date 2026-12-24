"""Synthetic contract fixtures, without real instruments or network access."""

from datetime import date, datetime, timezone
import gzip
from hashlib import sha256
import json

import pytest

from quantedge.market_data.observation_contract import verify_contract

DAY = date(2026, 11, 3)


@pytest.fixture
def evidence(tmp_path):
    def build(*, duplicate=False, **overrides):
        plan = dict(as_of=DAY.isoformat(), key="NSE_FO|123", symbol="NIFTY TEST", nse_reviewed=True,
                    expiry="2026-11-04", tick_rupees="0.05", provider_units_per_rupee=100, lot=10)
        index = dict(exchange="NSE", segment="NSE_INDEX", instrument_type="INDEX",
                     instrument_key="NSE_INDEX|Nifty 50", name="Nifty 50", trading_symbol="Nifty 50")
        future = dict(exchange="NSE", segment="NSE_FO", instrument_type="FUT", name="TEST",
                      underlying_symbol="NIFTY", underlying_type="INDEX", exchange_token="123",
                      underlying_key=index["instrument_key"], instrument_key=plan["key"],
                      trading_symbol=plan["symbol"], lot_size=10, tick_size=5,
                      expiry=int(datetime(2026, 11, 3, 20, tzinfo=timezone.utc).timestamp()*1000))
        future.update(overrides)
        rows = [index, future]
        if duplicate:
            rows.append(dict(future, instrument_type="CE"))
        for source, content in [("nse", b"synthetic,reviewed"), ("upstox", json.dumps(rows).encode())]:
            path = tmp_path / (source + ".gz")
            path.write_bytes(gzip.compress(content))
            plan[source + "_path"] = str(path)
            plan[source + "_sha256"] = sha256(path.read_bytes()).hexdigest()
        return plan
    return build


def test_verified_only_for_approved_day(evidence):
    mapping = verify_contract(evidence(), DAY)
    assert mapping.valid_from == mapping.valid_to == DAY
    assert mapping.provider_instrument_id == "NSE_FO|123"
    assert mapping.instrument_id == "NSE-FUT-NIFTY-20261104"


@pytest.mark.parametrize("overrides", [
    dict(as_of="2026-11-04"), dict(key="NSE_FO|124"), dict(symbol="OTHER"),
    dict(nse_reviewed=1), dict(nse_reviewed=False), dict(lot=True), dict(lot=11),
    dict(expiry="2026-11-05"), dict(provider_units_per_rupee=1), dict(tick_rupees=0.05),
    dict(tick_rupees="0.1"), dict(nse_sha256="0"*64), dict(upstox_sha256="0"*64),
    dict(nse_path="missing"), dict(extra=True),
])
def test_plan_mismatch(evidence, overrides):
    with pytest.raises(ValueError):
        verify_contract(evidence() | overrides, DAY)


@pytest.mark.parametrize("changes", [
    dict(duplicate=True), dict(underlying_symbol="BANKNIFTY"), dict(exchange_token="321"),
    dict(exchange="BSE"), dict(instrument_type="CE"), dict(underlying_type="EQUITY"),
])
def test_mismatched_or_ambiguous_rows(evidence, changes):
    with pytest.raises(ValueError):
        verify_contract(evidence(**changes), DAY)


def test_expired_even_with_new_attestation(evidence):
    day = date(2026, 11, 5)
    with pytest.raises(ValueError):
        verify_contract(evidence() | {"as_of": day.isoformat()}, day)


def make_plan(evidence):
    return dict(contract=evidence(), session_start="2026-11-03T09:15:00+05:30",
                session_end="2026-11-03T15:30:00+05:30", begin="2026-11-03T10:00:00+05:30",
                end="2026-11-03T10:10:00+05:30", token_expiry="2026-11-03T10:20:00+05:30",
                orb_cutoff=None, host="synthetic.upstox.com", timeout_seconds=5,
                clock_tolerance_ms=100, max_bytes=1024, retries=0, retry_seconds=1, history=False)


def test_offline_cli_never_prompts_or_connects(evidence, tmp_path, monkeypatch, capsys):
    from quantedge.api import observe
    path = tmp_path / "fixture.json"
    path.write_text(json.dumps(make_plan(evidence)))
    command = ["observe", "--plan", str(path)]
    monkeypatch.setattr("sys.argv", command)
    monkeypatch.setattr(observe, "getpass", lambda *a: pytest.fail("Credential access"))
    monkeypatch.setattr(observe, "build_transport", lambda **kw: pytest.fail("Network"))
    observe.main()
    digest = sha256(path.read_bytes()).hexdigest()
    assert digest in capsys.readouterr().out
    for value in ("incorrect", digest):
        monkeypatch.setattr("sys.argv", command + ["--connect-approved", value])
        with pytest.raises(SystemExit):
            observe.main()
    path.write_text('{"contract":{}, "contract":{}}')
    with pytest.raises(ValueError, match="Duplicate"):
        observe.load_plan(path)


@pytest.mark.parametrize("invalid", [
    {"host": "xyz.upstox.com"}, {"host": "a.upstox.com.invalid"}, {"timeout_seconds": 0},
    {"session_start": "2026-11-03T03:45:00Z"}, {"retries": -1}, {"max_bytes": True},
    {"history": "true"}, {"token": "not-a-credential"}, {"retry_seconds": 0},
    {"begin": "2026-11-03T10:10:00+05:30"}, {"end": "2026-11-03T10:21:00+05:30"},
    {"orb_cutoff": "2026-11-03T09:31:00+05:30"},
])
def test_reject_unsafe_test_plans(evidence, invalid):
    from quantedge.api.observe import Plan
    with pytest.raises(ValueError):
        Plan.model_validate_json(json.dumps(make_plan(evidence) | invalid))


@pytest.mark.parametrize("delay", [True, -1, 60000, 1.5, "2000", None])
def test_reject_invalid_publication_delay(evidence, delay):
    from quantedge.api.observe import Plan
    data = dict(make_plan(evidence), history=True, history_delay_ms=delay)
    with pytest.raises(ValueError):
        Plan.model_validate_json(json.dumps(data))


def test_publication_schedule_must_fit_and_change_digest(evidence, tmp_path):
    from quantedge.api.observe import load_plan
    path = tmp_path / "plan.json"
    data = make_plan(evidence)
    def check(**settings):
        path.write_text(json.dumps(data | settings))
        return load_plan(path)
    legacy, _, original = check(history=True)
    delayed, _, changed = check(history=True, history_delay_ms=2000)
    assert legacy.history_delay_ms == 0 and delayed.history_delay_ms == 2000
    assert original != changed
    with pytest.raises(ValueError):
        check(history_delay_ms=2000)
    with pytest.raises(ValueError):
        check(history=True, history_delay_ms=2000, end="2026-11-03T10:00:02+05:30")
    with pytest.raises(ValueError):
        check(history=True, history_delay_ms=2000, begin=data["session_start"],
              end="2026-11-03T09:16:02+05:30")


@pytest.mark.parametrize("overrides", [
    {"history": False}, {"retries": 1}, {"orb_cutoff": "2026-11-03T10:01:00+05:30"},
    {"history_pending_timeout_ms": 62000}, {"history_pending_timeout_ms": 600000},
    {"history_pending_timeout_ms": True}, {"history_pending_timeout_ms": "90000"},
])
def test_bounded_policy_requires_explicit_observation_only_plan(evidence, overrides):
    from quantedge.api.observe import Plan
    fixture = dict(make_plan(evidence), history=True, history_delay_ms=2000)
    assert Plan.model_validate_json(json.dumps(fixture)).history_pending_timeout_ms is None
    fixture["history_pending_timeout_ms"] = 90000
    assert Plan.model_validate_json(json.dumps(fixture)).history_pending_timeout_ms == 90000
    with pytest.raises(ValueError):
        Plan.model_validate_json(json.dumps(fixture | overrides))


def test_observation_display_requires_separate_read_only_plan(evidence):
    from quantedge.api.observe import Plan
    original = make_plan(evidence)
    assert not Plan.model_validate_json(json.dumps(original)).observation_v2
    for overrides in [{}, {"history": True, "orb_cutoff": "2026-11-03T10:01:00+05:30"}]:
        with pytest.raises(ValueError):
            Plan.model_validate_json(json.dumps(dict(original, observation_v2=True) | overrides))
    assert Plan.model_validate_json(json.dumps(dict(original, observation_v2=True, history=True))).observation_v2
