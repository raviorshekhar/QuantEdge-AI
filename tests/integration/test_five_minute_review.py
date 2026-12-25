"""Only synthetic cases. No connectivity is granted by a successful review."""
from pathlib import Path
from runpy import run_path
import json
from types import SimpleNamespace

import pytest

from quantedge.api.observation_trial import FiveMinuteReview
from quantedge.api.observation_v2 import serialize
from test_observation_v2 import feed
from test_observation_workspace import AT, MAPPING, MINUTE, SECOND, START


@pytest.mark.parametrize("gaps,stop,passed,recovered", [
    ((), True, True, 0), ((1,), True, True, 1), ((0,1,2,3), True, True, 4),
    ((4,), True, False, 0), ((), False, False, 0)])
def test_five_minutes_offline(gaps, stop, passed, recovered):
    exercise = run_path(str(Path(__file__).resolve().parents[2]/"scripts/rehearse_supervised.py"))
    result = exercise["rehearse"](gaps, clean_stop=stop)
    assert result["checked_minutes"] == 5 and result["passed"] is passed
    assert result["recovered"] == recovered and result["unresolved"] == (4 in gaps)
    assert not any(result[k] for k in ("longer_review_candidate", "execution_eligible", "connectivity_authorized"))


def test_no_escalation_after_stale_or_partial_observation(feed):
    app, times = feed
    plan = SimpleNamespace(begin=AT, end=AT+5*MINUTE, session_start=START, retries=0, history=True,
                           observation_v2=True, orb_cutoff=None, history_pending_timeout_ms=90000,
                           timeout_seconds=5)
    review = FiveMinuteReview(plan, MAPPING, synthetic=True)
    data = json.loads(serialize(app.read()))
    review.sample(data, times[0])
    with pytest.raises(ValueError):
        review.sample(data, times[0]+5*SECOND)
    with pytest.raises(ValueError):
        review.sample(data, times[0])
    assert not review.finish(stopped_at=plan.end, clean_shutdown=True)["passed"]
    with pytest.raises(ValueError):
        review.finish(stopped_at=plan.end, clean_shutdown=True)
    plan.end = AT + 60*MINUTE
    with pytest.raises(ValueError):
        FiveMinuteReview(plan, MAPPING)


def test_d5_and_rest_cannot_pass_without_trade_delivery(monkeypatch):
    from quantedge.api.observation import ObservationDesk
    read = ObservationDesk.read

    def no_prices(self):
        data = read(self)
        data["health"].update(price=None, trade_stale=True, last_trade=None, trade_age_ms=None)
        return data

    monkeypatch.setattr(ObservationDesk, "read", no_prices)
    run = run_path(str(Path(__file__).resolve().parents[2]/"scripts/rehearse_supervised.py"))
    result = run["rehearse"]()
    assert not result["passed"] and result["fresh_trade_minutes"] == 0 and result["observed_ms"] == 299000
