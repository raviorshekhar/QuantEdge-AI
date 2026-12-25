"""Synthetic only. Replay verification and immutable ORB shadow annotations."""
from dataclasses import FrozenInstanceError, replace
from datetime import timedelta
from pathlib import Path
from runpy import run_path

import pytest

from quantedge.api.demo import END, ID, MINUTE, SECOND, START, _bar, _fixture_config
from quantedge.api.observation import ObservationDesk
from quantedge.api.orb_shadow import SyntheticOrbShadow
from quantedge.strategies.orb.research import first_breakout
from test_observation_workspace import AT, MAPPING, history, update

CUTOFF = _fixture_config().sessions[0].entry_cutoff


@pytest.fixture
def replay():
    now = [AT]
    desk = ObservationDesk(mapping=MAPPING, start=START, end=END, cutoff=None,
                           clock=lambda: now[0], history=True, synthetic=True,
                           timeout=5*SECOND, pending_timeout=90*SECOND)
    return now, desk, SyntheticOrbShadow(desk, entry_cutoff=CUTOFF)


@pytest.mark.parametrize("change", [
    {"synthetic": False}, {"history": False}, {"cutoff": CUTOFF},
    {"start": START + MINUTE}, {"end": END - MINUTE},
])
def test_real_or_mixed_source_rejected(replay, change):
    _, desk, shadow = replay
    for name, value in change.items():
        setattr(desk, name, value)
    with pytest.raises(ValueError):
        SyntheticOrbShadow(desk, entry_cutoff=CUTOFF)
    with pytest.raises(ValueError):
        shadow.sample()
    assert not shadow.events


def test_verified_gate_preserves_original_identity_without_backdating(replay):
    now, desk, shadow = replay
    now[0] += SECOND
    desk.update(update(now[0]))
    before = shadow.sample()
    assert before["status"] == "WAITING_FOR_VERIFICATION" and not shadow.events
    desk.reconcile(history())
    expected = first_breakout(list(map(_bar, range(16))), instrument_id=ID, start=START,
                              entry_cutoff=CUTOFF, as_of=now[0])
    frame = shadow.sample()
    assert frame["execution_eligible"] is False
    assert frame == shadow.sample()
    item, = shadow.events
    assert item == frame["current"]
    assert item.signal_id == expected.signal_id and item.generated_at == AT
    assert item.first_seen_at == AT+SECOND and item.expires_at == expected.expires_at
    assert (item.entry, item.stop, item.target) == (
        expected.suggested_entry, expected.suggested_stop_loss, expected.suggested_target)
    assert not desk.read().get("signals")
    with pytest.raises(FrozenInstanceError):
        item.target = item.entry
    now[0] = AT+MINUTE-timedelta.resolution
    desk.update(update(now[0], []))
    assert shadow.sample()["current"] == item
    now[0] += timedelta.resolution
    assert shadow.sample()["current"] is None
    assert shadow.events[-1].event_at == item.expires_at
    assert [e.state for e in shadow.events] == ["OBSERVED", "EXPIRED"]
    shadow.sample()
    assert len(shadow.events) == 2


def test_pending_latest_cannot_retroactively_generate_available_signal(replay):
    now, desk, shadow = replay
    desk.update(update())
    desk.reconcile(history(15))
    assert shadow.sample()["current"] is None and not shadow.events
    now[0] += MINUTE
    desk.update(update(now[0], [16]))
    desk.reconcile(replace(history(17), requested_at=now[0]))
    assert shadow.sample()["current"] is None
    expired, = shadow.events
    assert expired.reason == "EXPIRED_ON_ARRIVAL" and expired.state == "EXPIRED"
    assert expired.expires_at == expired.first_seen_at == AT+MINUTE
    assert expired.generated_at == AT


def test_inflight_check_cannot_confirm_newly_closed_breakout(replay):
    now, desk, shadow = replay
    desk.update(update())
    check = desk.reconcile(replace(history(17), requested_at=AT-timedelta.resolution))
    assert check.not_closed == 2 and check.expected == 15
    assert shadow.sample()["status"] == "WAITING_FOR_VERIFICATION"
    assert not shadow.events
    now[0] += SECOND
    desk.reconcile(replace(history(17), requested_at=now[0]))
    assert shadow.sample()["current"].first_seen_at == now[0]


def test_stale_and_conflicts_remove_current_without_reissuing(replay):
    now, desk, shadow = replay
    desk.update(update())
    desk.reconcile(history())
    first = shadow.sample()["current"]
    now[0] += 5 * SECOND
    assert shadow.sample()["status"] == "STALE" and shadow.sample()["current"] is None
    desk.update(update(now[0], []))
    assert shadow.sample()["current"] == first
    revised = history()
    revised.response["data"]["candles"][-1][5] += 1
    with pytest.raises(ValueError):
        desk.reconcile(replace(revised, requested_at=now[0]))
    assert shadow.sample()["status"] == "HALTED" and shadow.sample()["current"] is None
    assert shadow.events == (first,)


def test_time_cannot_rewind(replay):
    now, _, shadow = replay
    shadow.sample()
    now[0] -= SECOND
    with pytest.raises(ValueError):
        shadow.sample()


def test_rehearsal_deterministic_and_causal():
    exercise = run_path(str(Path(__file__).resolve().parents[2] / "scripts/rehearse_orb_shadow.py"))["exercise"]
    timely = exercise(delayed=False)
    assert exercise(delayed=False) == timely
    delayed = exercise(delayed=True)
    assert exercise(delayed=True) == delayed
    assert timely["events"][0]["signal_id"] == delayed["events"][0]["signal_id"]
    assert delayed["events"][0]["reason"] == "EXPIRED_ON_ARRIVAL"


def test_fresh_envelope_with_stale_trade_never_creates_annotation(replay):
    _, desk, shadow = replay
    row = update()
    desk.update(replace(row, market=replace(row.market, trade_at=AT-5*SECOND)))
    desk.reconcile(history())
    assert shadow.sample()["status"] == "STALE_TRADE"
    assert not shadow.events


def test_short_side_only_from_verified_close(replay):
    _, desk, shadow = replay
    confirming = _bar(15)
    low = min(_bar(i).low for i in range(15))
    short = confirming.model_copy(update={"low": low-2, "close": low-1})
    row = update()
    desk.update(replace(row, market=replace(row.market, candles=(short,), price=short.close)))
    assert not shadow.sample()["current"]
    response = history()
    response.response["data"]["candles"][15][3:5] = [short.low, short.close]
    desk.reconcile(response)
    item = shadow.sample()["current"]
    assert item.direction == "SHORT"
    assert item.target < item.entry == short.close < item.stop
