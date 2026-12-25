"""Opt-in extractive RAG. Synthetic V2 facts and reviewed, versioned documentation."""
import argparse
from dataclasses import dataclass
from hashlib import sha256
from http.client import HTTPException
import json
from pathlib import Path
import re
from subprocess import SubprocessError
from tempfile import TemporaryDirectory

from quantedge.api.evidence import LocalIndex, TOPICS, explain
from quantedge.api.local_model import MANIFEST_SHA, MODEL, local_runner


DOCS = Path(__file__).resolve().parents[3]/"docs"
POLICY = "manual-execution.md"
RANGE = "strategies/orb.md"
LAB = "v2/parallel-milestone.md"
ACCOUNTING = "backtesting/accounting.md"
REVIEWED = {
    ACCOUNTING: "2336f79a1f32a7a2c2e12f5743d2283634877f9f585d884cbecc59bb72118425",
    POLICY: "bd09afdc1382a7090fcc26d74ba99a4a83586939ca72cc8245905e7817c64393",
    RANGE: "0cbba34dac64fe66a090dac905713ac5e5e507ec197dc030f0c2f114770aa136",
    LAB: "53ea665e8499063b04ae24363885c446681196a0b3af3b115e756a50efabf216",
}


@dataclass(frozen=True)
class Passage:
    key: str
    topics: tuple[str, ...]
    file: str
    first: int
    last: int

    def read(self):
        path = DOCS/self.file
        if path.is_symlink() or path.resolve() != path:
            raise ValueError
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != REVIEWED[self.file]:
            raise ValueError
        lines = raw.decode().splitlines()[self.first-1:self.last]
        if len(lines) != self.last-self.first+1:
            raise ValueError
        return re.sub(r"^(?:- |[0-9]+\. )", "", " ".join(line.strip() for line in lines))


INDEX = (
    Passage("expiry", ("signal", "risk", "expiry"), POLICY, 16, 21),
    Passage("quotes", ("price", "signal", "slippage"), POLICY, 22, 30),
    Passage("valuation", ("net", "risk", "price"), POLICY, 39, 42),
    Passage("accounting", ("net", "study"), ACCOUNTING, 44, 49),
    Passage("timing", ("range",), RANGE, 28, 30),
    Passage("coverage", ("range",), RANGE, 31, 33),
    Passage("bounds", ("range",), RANGE, 34, 36),
    Passage("sensitivity", ("study", "slippage"), LAB, 10, 10),
)
INTENTS = {
    "expiry": "Which policy anchors signal expiry to the original confirmation?",
    "net": "Which passage explains realized net P&L in the synthetic replay?",
    "risk": "Can stops guarantee a maximum loss?",
    "signal": "Can a late signal reset expiry?",
    "range": "How is the high and low of the opening range calculated?",
    "price": "Can the last traded price be used to assume fills?",
    "slippage": "How is spread accounted for when applying residual slippage?",
    "study": "What does the synthetic fee and slippage comparison measure?",
}


def _select(topic, generate):
    # The model sees only a reviewed question and public passages, never user input.
    candidates = {p.key: (p, p.read()) for p in INDEX if topic in p.topics}
    schema = dict(type="object", additionalProperties=False, required=["source"],
                  properties={"source": dict(type="string", enum=[*candidates, "none"])})
    prompt = ("Choose the source that answers the question best. Return JSON with one source ID "
              "or none if unsupported.\n" + INTENTS[topic] + "\n" +
              "\n".join(f"{k}: {text}" for k, (_, text) in candidates.items()))
    output = generate(prompt, schema)
    if type(output) is not str or len(output) > 128:
        raise ValueError
    pairs = json.loads(output, object_pairs_hook=tuple)
    if type(pairs) is not tuple or len(pairs) != 1 or pairs[0][0] != "source":
        raise ValueError
    return candidates[pairs[0][1]]


def grounded(snapshot, question, generate):
    """Only a trusted server-side synthetic snapshot is eligible. Never execute model text."""
    abstain = {"status": "abstained", "citations": [], "answer": "No verified local answer."}
    if (type(question) is not str or not question.isprintable() or len(question) > 500
            or snapshot.get("mode") != "demo" or snapshot.get("demo") is not True
            or snapshot.get("historical") or snapshot.get("observation")):
        return abstain
    try:
        before = json.dumps(snapshot, sort_keys=True, allow_nan=False)
        record = dict(snapshot)
        identifier = record.pop("evidence_id")
        if sha256(json.dumps(record, sort_keys=True, allow_nan=False).encode()).hexdigest() != identifier:
            return abstain
        topic = LocalIndex().select(question, TOPICS)
        if topic not in INTENTS:
            return abstain
        fact = explain(snapshot, question)
        if fact["status"] != "answered":
            return abstain
        passage, text = _select(topic, generate)
        if json.dumps(snapshot, sort_keys=True, allow_nan=False) != before:
            return abstain
        citation = dict(path="docs/"+passage.file, first=passage.first, last=passage.last,
                        sha256=REVIEWED[passage.file])
        return dict(fact, related_policy=text,
                    citations=[*fact["citations"], citation], evidence_id=snapshot["evidence_id"])
    except (OSError, HTTPException, SubprocessError, RuntimeError, ValueError, KeyError,
            TypeError, OverflowError):
        return abstain


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", default="What is my net P&L?")
    parser.add_argument("--fixture", choices=("initial", "open", "closed", "expired"), default="initial")
    args = parser.parse_args(argv)
    from quantedge.api.demo import Demo
    from quantedge.api.display_v2 import serialize

    def infer(prompt, schema):
        with local_runner() as generate:
            return generate(prompt, schema)

    with TemporaryDirectory(prefix="qe-synthetic-") as root:
        demo = Demo(Path(root))
        actions = {"initial": (), "open": ("TICK", "ACCEPT"), "closed": ("TICK", "ACCEPT", "FINISH"),
                   "expired": ("STEP",)}
        for action in actions[args.fixture]:
            demo.apply(action, demo.revision, demo.run.signal.signal_id)
        snapshot = json.loads(serialize(demo.read()))
        result = grounded(snapshot, args.question, infer)
    print(json.dumps(dict(result, mode="SYNTHETIC_ONLY", model=MODEL, manifest_sha256=MANIFEST_SHA),
                     indent=2, ensure_ascii=False))
    return int(result["status"] != "answered")


if __name__ == "__main__":
    raise SystemExit(main())
