"""Only synthetic cases. No connectivity is granted by a successful review."""
from dataclasses import replace
from pathlib import Path
from runpy import run_path
import json
from types import SimpleNamespace

import pytest

from quantedge.api.observation import ObservationDesk
from quantedge.api.observation_trial import FiveMinuteReview
from quantedge.api.observation_v2 import serialize
from test_observation_v2 import feed
from test_observation_workspace import AT, MAPPING, MINUTE, SECOND, START, history, update


@pytest.mark.parametrize("gaps,stop,passed,recovered", [
    ((), True, True, 0), ((1,), True, True, 1), ((0,1,2,3), True, True, 4),
    ((4,), True, False, 0), ((), False, False, 0)])
def test_five_minutes_offline(gaps, stop, passed, recovered):
    exercise = run_path(str(Path(__file__).resolve().parents[2]/"scripts/rehearse_supervised.py"))
    result = exercise["rehearse"](gaps, clean_stop=stop)
    assert result["checked_minutes"] == 5 and result["passed"] is passed
    assert result["recovered"] == recovered and result["unresolved"] == (4 in gaps)
    assert result["history_check_lag_us"] == [2_000_000] * 5
    expected_lags = [2_000_000] * 5
    for index in gaps:
        expected_lags[index] = None if index == 4 else 62_000_000
    assert result["first_verified_seen_lag_us"] == expected_lags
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
    read = ObservationDesk.read

    def no_prices(self):
        data = read(self)
        data["health"].update(price=None, trade_stale=True, last_trade=None, trade_age_ms=None)
        return data

    monkeypatch.setattr(ObservationDesk, "read", no_prices)
    run = run_path(str(Path(__file__).resolve().parents[2]/"scripts/rehearse_supervised.py"))
    result = run["rehearse"]()
    assert not result["passed"] and result["fresh_trade_minutes"] == 0 and result["observed_ms"] == 299000


def _supervisor(delay_ms=1000):
    plan = SimpleNamespace(begin=AT, end=AT+5*MINUTE, session_start=START, retries=0, history=True,
                           observation_v2=True, orb_cutoff=None, history_pending_timeout_ms=90000,
                           history_delay_ms=delay_ms, timeout_seconds=5)
    return FiveMinuteReview(plan, MAPPING, synthetic=True)


def test_reject_check_before_offset_even_when_seen_after_offset(feed):
    app, now = feed
    data = json.loads(serialize(app.read()))
    early = _supervisor(1001)
    with pytest.raises(ValueError):
        early.sample(data, now[0]+SECOND)
    at_offset = _supervisor()
    at_offset.sample(data, now[0]+SECOND)
    report = at_offset.finish(stopped_at=now[0]+SECOND, clean_shutdown=True)
    assert report["history_check_lag_us"] == [1_000_000, None, None, None, None]
    assert report["first_verified_seen_lag_us"] == [None] * 5
    assert not report["passed"]


def test_first_verified_visibility_includes_supervisor_delay_without_recount():
    now = AT + SECOND
    app = ObservationDesk(mapping=MAPPING, start=START, end=AT+5*MINUTE, cutoff=None,
                          timeout=5*SECOND, clock=lambda: now, history=True, synthetic=True)
    app.update(update(now))
    app.reconcile(replace(history(16), requested_at=now))
    data = json.loads(serialize(app.read()))
    review = _supervisor()
    review.sample(data, now+SECOND)
    review.sample(data, now+2*SECOND)
    report = review.finish(stopped_at=now+2*SECOND, clean_shutdown=True)
    assert report["history_check_lag_us"][0] == 1_000_000
    assert report["first_verified_seen_lag_us"] == [2_000_000, None, None, None, None]


@pytest.mark.parametrize("field,value", [("volume", None), ("volume", True), ("high", "0")])
def test_malformed_verified_minute_is_rejected_without_payload_in_error(feed, field, value):
    app, now = feed
    data = json.loads(serialize(app.read()))
    data["series"]["1m"][0][field] = value
    with pytest.raises(ValueError, match="^Invalid verified minute$"):
        _supervisor().sample(data, now[0])


def test_revised_verified_prefix_permanently_invalidates_review(feed):
    app, now = feed
    data = json.loads(serialize(app.read()))
    review = _supervisor()
    review.sample(data, now[0])
    bar = data["series"]["1m"][0]
    bar["volume"] += 1
    with pytest.raises(ValueError):
        review.sample(data, now[0])
    bar["volume"] -= 1
    with pytest.raises(ValueError):
        review.sample(data, now[0])
    assert not review.finish(stopped_at=now[0], clean_shutdown=True)["passed"]


def test_equivalent_price_scale_is_not_a_revision(feed):
    app, now = feed
    data = json.loads(serialize(app.read()))
    review = _supervisor()
    review.sample(data, now[0])
    bar = data["series"]["1m"][0]
    bar["high"] += "0" if "." in bar["high"] else ".0"
    review.sample(data, now[0])
    bar["high"] += "000000000000000000000000000001"
    with pytest.raises(ValueError):
        review.sample(data, now[0])
