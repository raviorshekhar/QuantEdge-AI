"""Synthetic CLI replay only. Never start a model process."""
from contextlib import nullcontext
from hashlib import sha256
from uuid import UUID
import json

import pytest

from quantedge.api import local_copilot as rag
from quantedge.api.demo import Demo
from quantedge.api.display_v2 import serialize


QUESTION = "Why was this missed?"


def unused(*_):
    pytest.fail("Unsupported evidence must abstain without inference")


def fixture(tmp_path, *actions):
    demo = Demo(tmp_path)
    for action in actions:
        demo.apply(action, demo.revision, demo.run.signal.signal_id)
    return json.loads(serialize(demo.read()))


def test_expired_fixture_cli_keeps_decision_and_question_local(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("quantedge.api.demo.uuid4", lambda: UUID(int=1))
    snapshot = fixture(tmp_path, "STEP")

    def choose(prompt, schema):
        assert schema["properties"]["source"]["enum"] == ["expiry", "none"]
        assert QUESTION not in prompt
        for value in (snapshot["evidence_id"], snapshot["signals"][0]["signal_id"], snapshot["now"]):
            assert value not in prompt
        return '{"source":"expiry"}'

    monkeypatch.setattr(rag, "local_runner", lambda: nullcontext(choose))
    assert rag.main(["--fixture", "expired", QUESTION]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["mode"] == "SYNTHETIC_ONLY"
    assert result["evidence_id"] == snapshot["evidence_id"]
    assert result["signal_id"] == snapshot["signals"][0]["signal_id"]
    assert result["as_of"] == snapshot["now"]
    assert "09:31:00 IST" in result["answer"] and "09:32:00 IST" in result["answer"]
    assert "No simulated fill occurred" in result["answer"]
    evidence, policy = result["citations"]
    assert {"events", "signals[0].expires", "report.edge.decision"} <= set(evidence["fields"])
    assert policy["sha256"] == rag.REVIEWED[rag.POLICY]
    assert "keep expiry anchored" in result["related_policy"]


@pytest.mark.parametrize("actions", [(), ("REJECT",), ("TICK", "ACCEPT"), ("STEP", "STEP")])
def test_other_dispositions_and_later_snapshots_abstain(tmp_path, actions):
    snapshot = fixture(tmp_path, *actions)
    assert rag.grounded(snapshot, QUESTION, unused)["status"] == "abstained"


@pytest.mark.parametrize("change", [
    lambda d: d["events"].pop(),
    lambda d: d["events"].append(d["events"][-1]),
    lambda d: d["report"]["edge"].update(signal_id="another"),
    lambda d: d["report"]["edge"].update(decision="ACCEPTED"),
    lambda d: d["signals"][0].update(expires=d["signals"][0]["generated"]),
    lambda d: d.update(position={}),
    lambda d: d.update(recovery="Recovery required"),
    lambda d: d["trades"].append({}),
])
def test_conflicting_evidence_abstains_even_when_digest_matches(tmp_path, change):
    snapshot = fixture(tmp_path, "STEP")
    change(snapshot)
    del snapshot["evidence_id"]
    snapshot["evidence_id"] = sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
    assert rag.grounded(snapshot, QUESTION, unused)["status"] == "abstained"


def test_wrong_passage_abstains(tmp_path):
    snapshot = fixture(tmp_path, "STEP")
    result = rag.grounded(snapshot, QUESTION, lambda *_: '{"source":"quotes"}')
    assert result["status"] == "abstained" and not result["citations"]
