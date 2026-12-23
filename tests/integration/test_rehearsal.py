"""No broker connection or observation plan."""
from pathlib import Path
import runpy

import pytest


@pytest.mark.parametrize("fault,expected", [
    (None, "STALE"), ("gap", "HALTED"), ("duplicate", "HALTED"),
    ("timeout", "HALTED"), ("deadline", "CLOSED")])
def test_synthetic_rehearsal(fault, expected, capsys):
    script = Path(__file__).resolve().parents[2] / "scripts" / "rehearse_observation.py"
    out = runpy.run_path(str(script))["scenario"](fault)
    assert out["status"] == expected
    assert out["quote_age"] == "UNKNOWN" and not out["execution_eligible"]
    assert not capsys.readouterr().err
