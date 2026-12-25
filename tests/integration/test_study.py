"""Fictional completed-session engine sensitivity. No broker or historical data."""

from copy import deepcopy
from decimal import Decimal, localcontext
import json

import pytest

from quantedge.api.demo import Demo
from quantedge.api.display_v2 import serialize
from quantedge.api.study import study


@pytest.fixture(scope="module")
def closed(tmp_path_factory):
    demo = Demo(tmp_path_factory.mktemp("study"))
    return json.loads(serialize(demo.apply("FINISH", 0, demo.run.signal.signal_id)))


def test_engine_comparison_is_reproducible_and_separate(closed):
    before = deepcopy(closed)
    result = study(closed, buy="2", sell="3", slippage="1")
    with localcontext() as ctx:
        ctx.prec = 6
        assert study(closed, buy="2", sell="3", slippage="1") == result
    base = result["baseline"]
    assert base == result["scenario"]
    assert base["net"] == closed["backtest"]["net"]
    assert closed["trades"] == [] and base["trades"] == 1
    assert Decimal(base["equity"][-1]["equity"]) == Decimal(closed["capital"]["initial"]) + Decimal(base["net"])
    assert base["planned_risk"] != base["filled_risk"] and Decimal(base["net_r"]) > 0
    assert len(result["manifest"]["source_sha256"]) == 64
    assert json.loads(json.dumps(result)) == result
    assert closed == before


def test_cost_changes_reprice_and_can_prevent_entry(closed):
    result = study(closed, buy="99999", sell="3", slippage="1")
    denied = result["scenario"]
    assert denied["trades"] == 0 and denied["net_r"] is None
    assert denied["denials"] == ["INSUFFICIENT_CAPITAL"]
    assert denied["equity"][0]["equity"] == denied["equity"][-1]["equity"]
    assert denied["config_sha256"] != result["baseline"]["config_sha256"]
    loss = study(closed, buy="200", sell="200", slippage="1")["scenario"]
    assert Decimal(loss["charges"]) == 400 and Decimal(loss["net"]) < 0
    assert Decimal(loss["drawdown"]) > 0 and loss["equity"][-1]["drawdown"] == loss["drawdown"]
    slipped = study(closed, buy="2", sell="3", slippage="5")
    assert slipped["baseline"] == result["baseline"]
    assert slipped["scenario"]["gross"] != result["baseline"]["gross"]


def test_requires_complete_synthetic_evidence(closed, tmp_path):
    invalid = [json.loads(serialize(Demo(tmp_path).read())), dict(closed, mode="history"),
               dict(closed, observation=True), dict(closed, recovery="Recovery required"),
               dict(closed, candles=closed["candles"][:-1]), dict(closed, series={})]
    changed = deepcopy(closed)
    changed["candles"][0]["volume"] += 1
    changed["series"]["1m"] = changed["candles"]
    for snapshot in [*invalid, changed]:
        with pytest.raises(ValueError):
            study(snapshot, buy="0", sell="0", slippage="0")


@pytest.mark.parametrize("field,value", [
    ("buy", "1e2"), ("buy", "0.001"), ("sell", "-1"), ("sell", True),
    ("slippage", "NaN"), ("slippage", "10000"), ("slippage", "9999.9999")
])
def test_rejects_invalid_stress_inputs(closed, field, value):
    args = dict(buy="0", sell="0", slippage="0")
    args[field] = value
    with pytest.raises(ValueError):
        study(closed, **args)


def test_lab_and_edge_share_frozen_confirmation_without_using_manual_outcomes(closed):
    edge = closed["report"]["edge"]
    altered = deepcopy(closed)
    altered["report"]["edge"]["context"]["factors"] = []
    comparison = study(altered, buy="99999", sell="3", slippage="1")
    assert comparison["manifest"]["signal_id"] == edge["signal_id"]
    assert comparison["context"] == edge["context"]
    assert comparison["context"]["coverage"] == 16
    assert comparison["scenario"]["trades"] == 0
    changes = comparison["changes"]
    for field in ("net", "gross", "charges", "drawdown"):
        assert Decimal(changes[field]) == Decimal(comparison["scenario"][field]) - Decimal(comparison["baseline"][field])
    assert Decimal(changes["net"]) == Decimal(changes["gross"]) - Decimal(changes["charges"])
