"""Only synthetic visibility diagnostics, never paper execution."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from runpy import run_path

import pytest

from quantedge.api.demo import END, MINUTE, SECOND, START, _fixture_config
from quantedge.api.observation import ObservationDesk
from quantedge.api.orb_shadow import SyntheticOrbShadow
from test_observation_workspace import AT, MAPPING, history, update


@pytest.mark.parametrize("offset,remaining,expired", [
    (timedelta(0), 60_000_000, False),
    (MINUTE - timedelta.resolution, 1, False),
    (MINUTE, 0, True),
    (MINUTE + timedelta.resolution, 0, True),
])
def test_first_visibility_and_verification_are_separate(offset, remaining, expired):
    checked = AT + (MINUTE if expired else timedelta(0))
    now = checked
    count = 17 if expired else 16
    desk = ObservationDesk(mapping=MAPPING, start=START, end=END, cutoff=None,
                           clock=lambda: now, history=True, synthetic=True, timeout=5*SECOND)
    shadow = SyntheticOrbShadow(desk, entry_cutoff=_fixture_config().sessions[0].entry_cutoff)
    desk.update(update(checked, range(count)))
    desk.reconcile(replace(history(count), requested_at=checked))
    now = AT + offset
    desk.update(update(now, []))
    frame = shadow.sample()
    assert (frame["current"] is None) is expired
    item, = shadow.events
    timing = item.arrival_timing()
    assert timing == dict(verification_lag_us=(checked - AT) // timedelta.resolution,
                          visibility_lag_us=offset // timedelta.resolution,
                          remaining_at_visibility_us=remaining, expired_on_arrival=expired)
    now += MINUTE
    assert shadow.sample()["current"] is None
    assert shadow.events[-1].arrival_timing() == timing


def test_missing_history_is_reported_separately_without_inferred_signal():
    path = Path(__file__).resolve().parents[2] / "scripts/rehearse_orb_shadow.py"
    rehearsal = run_path(str(path))["rehearsal"]
    result = rehearsal()
    assert result == rehearsal()
    assert result["mode"] == "SYNTHETIC_ONLY" and result["execution_eligible"] is False
    assert result["coverage"] == dict(scenarios=3, observed_before_expiry=1,
                                      expired_on_arrival=1, unverified=1)
    assert result["timely"]["timing"]["remaining_at_visibility_us"] == 58_000_000
    late = result["delayed"]["timing"]
    assert late["verification_lag_us"] == 62_000_000 and late["expired_on_arrival"]
    missing = result["unresolved"]
    assert missing["history_outcome"] == "HISTORY_UNAVAILABLE"
    assert missing["events"] == [] and missing["timing"] is None
