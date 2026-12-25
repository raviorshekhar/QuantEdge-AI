"""Decision snapshots must remain independent of later execution and market outcomes."""
from hashlib import sha256
import json

import pytest

from quantedge.api.dashboard import _serialize
from quantedge.api.demo import Demo
from quantedge.api.display_v2 import serialize


def advance(demo, action):
    return demo.apply(action, demo.revision, demo.run.signal.signal_id)


def project(raw):
    return json.loads(serialize(raw))["review"]


@pytest.mark.parametrize("action", ["ACCEPT", "REJECT", "STEP"])
def test_only_visible_prefix_survives_future_changes_and_restart(tmp_path, action):
    demo = Demo(tmp_path)
    original = demo.read()
    assert project(original) is None
    raw = advance(demo, action)
    review = project(raw)
    assert review["anchor"] == ("PROPOSAL" if action == "STEP" else "BEFORE_CHOICE")
    assert set(review) == {"version", "schema_version", "mode", "run_id", "proposal_sequence",
                           "strategy", "anchor", "now", "remaining_seconds", "opening_range",
                           "context", "signals", "series", "snapshot_id"}
    assert review["remaining_seconds"] == 60
    assert review["signals"] == json.loads(serialize(original))["signals"]
    assert review["series"] == json.loads(serialize(original))["series"]
    assert review["context"] == json.loads(serialize(original))["report"]["edge"]["context"]
    assert demo.path.stem not in serialize(raw).decode()
    assert b"proposal_sequence" not in _serialize(raw)
    assert b"run_id" not in _serialize(raw)
    assert project(advance(demo, "FINISH")) == review
    assert project(Demo(tmp_path).read()) == review
    digest = review.pop("snapshot_id")
    assert digest == sha256(json.dumps(review, sort_keys=True).encode()).hexdigest()


def test_last_second_and_reset_cannot_alias_previous_session(tmp_path):
    demo = Demo(tmp_path)
    for _ in range(59):
        advance(demo, "TICK")
    before = demo.run.at
    review = project(advance(demo, "REJECT"))
    assert review["now"] == before.isoformat() and review["remaining_seconds"] == 1
    assert project(advance(demo, "RESET")) is None
    other = project(advance(demo, "REJECT"))
    assert other["signals"] == review["signals"]
    assert other["run_id"] != review["run_id"]
    assert other["snapshot_id"] != review["snapshot_id"]


def test_no_review_without_verified_receipt_or_recovery(tmp_path):
    demo = Demo(tmp_path)
    raw = advance(demo, "STEP")
    assert project(dict(raw, recovery="Recovery required")) is None
    assert project(dict(raw, proposal_sequence=None)) is None
    assert project(dict(raw, choice_at=demo.run.at.isoformat())) is None
    raw["events"][0]["at"] = demo.run.at.isoformat()
    assert project(raw) is None
