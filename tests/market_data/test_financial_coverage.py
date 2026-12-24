"""Synthetic local artifacts only. Neither launch nor request any market data."""

from datetime import timedelta
import json

import pytest

from quantedge.api.demo import _fixture_config
from quantedge.backtesting.financial_coverage import coverage, main
from quantedge.backtesting.models import BacktestConfig
from quantedge.instruments.specifications import IST
from quantedge.strategies.orb.research import MINUTE, WINDOW
from test_observation_contract import evidence  # noqa: F401 - shared synthetic master fixture


@pytest.fixture
def data():
    # Adapt the fictitious schedule to the synthetic master fixture.
    raw = _fixture_config().model_dump_json(round_trip=True)
    d = json.loads(raw.replace("2026-11-18", "2026-11-03").replace("2026-11-19", "2026-11-04")
                   .replace("DEMO-FUT-SYNTHETIC", "NSE-FUT-NIFTY-20261104"))
    contracts = d["economics"]["contracts"]
    contracts["instrument"].update(underlying_id="NSE-INDEX-NIFTY50", expiry_date="2026-11-04")
    contracts["specifications"][0].update(expiry_date="2026-11-04", tick_size="0.05", lot_size=10)
    return d


def config(data):
    return BacktestConfig.model_validate_json(json.dumps(data))


def test_complete_inputs_never_grant_authority(data, evidence):
    cfg = config(data)
    original = cfg.model_dump_json()
    report = coverage(cfg, evidence())
    assert report["issues"] == report["margin_gaps"] == []
    assert not report["execution_authorized"] and not report["source_certified"]
    assert cfg.model_dump_json() == original


@pytest.mark.parametrize("field,value,issue", [
    ("lot_size", 5, "CONTRACT_TERMS_MISMATCH"),
    ("tick_size", "0.5", "CONTRACT_TERMS_MISMATCH"),
    ("underlying_id", "OTHER", "CONTRACT_IDENTITY_MISMATCH"),
    ("status", "EXPIRED", "CONTRACT_IDENTITY_MISMATCH"),
])
def test_terms_must_match_dated_evidence(data, evidence, field, value, issue):
    terms = data["economics"]["contracts"]
    target = terms["instrument"] if field in {"underlying_id", "status"} else terms["specifications"][0]
    target[field] = value
    assert coverage(config(data), evidence())["issues"] == [issue]


def test_multiple_independent_blockers(data, evidence):
    terms = data["economics"]
    terms["sizing"].update(risk_budget=None, fixed_quantity=1)
    terms["daily_planned_risk_cap"] = None
    terms["sizing"]["margins"][0]["currency"] = "OTHER"
    result = coverage(config(data), dict(evidence(), as_of="2026-11-02"))
    assert result["issues"] == ["CONTRACT_EVIDENCE_INVALID", "INVALID_FIXED_QUANTITY",
                                "MARGIN_COVERAGE_GAP", "TRADE_BUDGET_MISSING", "SESSION_BUDGET_MISSING"]
    assert result["margin_gaps"] == [result["entry_window"]]


def test_exact_coverage_between_updates_and_exclusive_cutoff(data):
    session, = config(data).sessions
    first = session.start + WINDOW + MINUTE
    split = first + timedelta(seconds=1)
    delta = timedelta(microseconds=1)
    margin, = data["economics"]["sizing"]["margins"]
    rows = [dict(margin, valid_from=split.isoformat(), known_at=split.isoformat(),
                 valid_until=session.entry_cutoff.isoformat()),
            dict(margin, valid_from=first.isoformat(), valid_until=split.isoformat())]
    data["economics"]["sizing"]["margins"] = rows
    assert coverage(config(data))["issues"] == ["CONTRACT_EVIDENCE_REQUIRED"]
    rows[0]["known_at"] = (split + delta).isoformat()
    rows[0]["valid_until"] = (session.entry_cutoff - delta).isoformat()
    assert coverage(config(data))["margin_gaps"] == [
        dict(from_ist=t.astimezone(IST).isoformat(), until_ist=(t+delta).astimezone(IST).isoformat())
        for t in (split, session.entry_cutoff - delta)
    ]


def test_cli_reads_only_named_inputs_and_reports_no_paths(data, evidence, tmp_path, capsys):
    source = tmp_path / "config.json"
    manifest = tmp_path / "contract.json"
    source.write_text(json.dumps(data))
    manifest.write_text(json.dumps(evidence()))
    assert main(["--config", source.as_posix()]) == 1
    assert json.loads(capsys.readouterr().out)["issues"] == ["CONTRACT_EVIDENCE_REQUIRED"]
    assert main(["--config", str(source), "--contract", str(manifest)]) == 0
    output = capsys.readouterr().out
    assert not json.loads(output)["execution_authorized"]
    assert str(tmp_path) not in output and "source_reference" not in output


@pytest.mark.parametrize("invalid", ['{"key":"private","key":0}', '{"comment":"private"}',
                                     '{"private":1.5}', '{"private":NaN}'])
def test_sanitized_cli_failure(invalid, tmp_path, capsys):
    source = tmp_path / "private.json"
    source.write_text(invalid)
    with pytest.raises(SystemExit) as exc:
        main(["--config", str(source)])
    captured = capsys.readouterr()
    assert exc.value.code == 2 and not captured.out and "private" not in captured.err
