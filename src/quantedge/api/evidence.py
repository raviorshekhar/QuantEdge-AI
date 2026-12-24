"""Closed-world offline explanations. A selector may return only a topic ID."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
import re
from typing import Protocol


@dataclass(frozen=True)
class Topic:
    key: str
    page: str
    label: str
    aliases: tuple[str, ...]


TOPICS = (
    Topic("risk", "terminal", "Position & risk", ("risk", "position risk", "open risk")),
    Topic("net", "journal", "Closed trade ledger", ("net p&l", "net pnl", "net profit", "net profit and loss")),
    Topic("signal", "edge", "Signal lifecycle", ("signal", "latest signal", "signal status")),
    Topic("range", "terminal", "Confirmed opening range", ("opening range", "orb range")),
    Topic("price", "terminal", "Last recorded price", ("price", "latest price", "last close")),
    Topic("study", "lab", "Research comparison", ("backtest", "backtest results", "research comparison")),
    Topic("slippage", "lab", "Execution glossary · v1", ("slippage", "execution slippage")),
)


class TopicSelector(Protocol):
    """No snapshot, private records or tool handles cross this interface."""

    def select(self, question: str, topics: tuple[Topic, ...]) -> str | None: ...


class LocalIndex:
    """Exact phrase retrieval after removing approved conversational wrappers."""

    def select(self, question: str, topics: tuple[Topic, ...]) -> str | None:
        text = " ".join(question.casefold().split()).rstrip("?.!")
        if text == "how did the backtest perform":
            return "study"
        text = re.sub(r"^(?:please )?(?:what is |what was |what happened to |show me |show |explain )?"
                      r"(?:my |the )?", "", text)
        return next((t.key for t in topics if text in t.aliases), None)


def _number(value, *, positive=False):
    # Preserve the original decimal representation. Never echo free-form fields.
    if type(value) not in (int, str) or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]+)?", str(value)):
        raise ValueError
    if positive and Decimal(str(value)) <= 0:
        raise ValueError
    return str(value)


def _known(at, clock):
    stamp = datetime.fromisoformat(at)
    if stamp.utcoffset() is None or stamp > datetime.fromisoformat(clock):
        raise ValueError


def _read(d, key):
    if key == "slippage":
        return ("Slippage is the difference between a reference price and a fill. "
                "When reflected in the fill price it should not be deducted again.",
                ["glossary.v1.slippage"])
    mode = d["mode"]
    if key == "price":
        if d["health"].get("trade_stale") or d["health"]["status"] == "OFFLINE":
            raise ValueError
        price = _number(d["health"]["price"], positive=True)
        return f"Last reported offline price {price}. This is not an executable quote.", ["health.price"]
    if mode not in ("demo", "journal"):
        raise ValueError
    clock = d.get("now") or d["health"]["last_received"]
    if key == "signal":
        signal = d["signals"][-1]
        _known(signal["generated"], clock)
        status = signal["status"]
        if status not in ("PENDING", "ACCEPTED", "FILLED", "CANCELLED", "EXPIRED", "INVALIDATED", "REJECTED"):
            raise ValueError
        return f"The latest replay signal is {status}.", [f"signals[{len(d['signals'])-1}].status"]
    if key == "range":
        band = d["opening_range"]
        _known(band["end"], clock)
        low = _number(band["low"], positive=True)
        high = _number(band["high"], positive=True)
        if Decimal(low) > Decimal(high):
            raise ValueError
        return (f"The confirmed opening range extends from {low} to {high}.",
                ["opening_range.low", "opening_range.high", "opening_range.end"])
    currency = d["capital"]["currency"]
    if type(currency) is not str or not re.fullmatch("[A-Z]{3}", currency):
        raise ValueError
    if key == "net":
        for trade in d["trades"]:
            _known(trade["closed"], clock)
        return (f"Realized replay P&L after charges is {currency} {_number(d['net'])}. "
                "This excludes open positions.", ["net", "capital.currency"])
    if key == "risk":
        pos = d["position"]
        _known(pos["opened"], clock)
        return (f"Planned price risk was {currency} {_number(pos['planned'], positive=True)}. "
                f"Filled price risk is {currency} {_number(pos['risk'], positive=True)}. "
                "Gaps and costs can increase losses.", ["position.planned", "position.risk", "capital.currency"])
    if key == "study" and mode == "demo" and d["health"]["status"] == "SESSION CLOSED":
        bt = d["backtest"]
        return (f"Synthetic research replay had {_number(bt['trades'])} trades and net P&L of "
                f"{currency} {_number(bt['net'])}. This cannot establish profitability.",
                ["backtest.trades", "backtest.net", "capital.currency"])
    raise ValueError


def explain(snapshot: dict, question: str) -> dict:
    """Consume only the server's serialized V2 snapshot. Do not trust client records."""
    revision = snapshot.get("revision")
    if type(revision) is not int or revision < 0:
        revision = None
    unknown = dict(status="abstained", answer="No supported evidence for this question in this snapshot.",
                   citations=[], revision=revision)
    if type(question) is not str or not question.isprintable() or not 1 <= len(question.strip()) <= 500:
        return unknown
    selector: TopicSelector = LocalIndex()
    key = selector.select(question.strip(), TOPICS)
    topic = next((t for t in TOPICS if t.key == key), None)
    if not topic:
        return unknown
    try:
        mode = snapshot["mode"]
        allowed = {"demo": ("SIMULATED", "SESSION CLOSED"), "history": ("HISTORICAL",),
                   "journal": ("REPLAY", "RECORDED"), "sample": ("SAMPLE",)}
        if (snapshot["schema_version"] != 2 or snapshot.get("observation")
                or snapshot["health"]["execution_eligible"] is not False
                or snapshot["health"]["status"] not in allowed[mode]
                or (mode in ("demo", "history") and revision is None)
                or snapshot.get("recovery") == "Recovery required"):
            return unknown
        answer, fields = _read(snapshot, key)
    except (KeyError, IndexError, ValueError, TypeError, ArithmeticError):
        return unknown
    return dict(status="answered", answer=answer, revision=revision,
                citations=[dict(label=topic.label, page=topic.page, fields=fields)])
