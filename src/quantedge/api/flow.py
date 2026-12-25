"""Independent fictional daily closes. Never read the terminal clock or market feeds."""
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json

from quantedge.analytics.relationships import analyze


# Dates are labels on a toy calendar, unrelated to any exchange session.
_SESSIONS = tuple(date(2000, 1, i) for i in (3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 17))
_BENCHMARK = "DEMO"
_FIXTURE = (
    ("Banking", "BNK 01", (100, 101, 103, 102, 105, 104, 106, 108, 107, 108, 111)),
    ("Banking", "BNK 02", (100, 102, 101, 104, 106, 103, 104, 105, 107, 106, 108)),
    ("Banking", "BNK 03", (100, 101, 102, 100, 103, 105, 107, 104, 104, 106, 105)),
    ("Technology", "TEC 01", (100, 99, 98, 97, 100, 98, 101, 103, 102, 104, 107)),
    ("Technology", "TEC 02", (100, 102, 103, 102, 101, 104, 103, 101, 100, 99, 102)),
    ("Energy", "NRG 01", (100, 99, 98, 101, 102, 101, 98, 99, 98, 97, 97)),
    ("Energy", "NRG 02", (100, 103, 101, 104, 102, 99, 97, 96, 98, 97, 95)),
    ("Auto", "AUT 01", (100, 100, 102, 101, 103, 107, 105, 106, 108, 107, 107)),
    ("Auto", "AUT 02", (100, 99, 96, 97, 98, 96, 97, 96, 94, 96, 97)),
)


def synthetic_flow() -> dict:
    membership = {name: sector for sector, name, _ in _FIXTURE}
    prices = {name: values for _, name, values in _FIXTURE}
    prices[_BENCHMARK] = (100, 101, 100, 102, 103, 102, 103, 105, 104, 104, 106)
    closes = {name: dict(zip(_SESSIONS, map(Decimal, values), strict=True))
              for name, values in prices.items()}
    windows = {}
    for length in (5, 10):
        sessions = _SESSIONS[-length-1:]
        result = analyze(as_of=sessions[-1], sessions=sessions, benchmark=_BENCHMARK,
                         membership=membership, closes=closes)
        # Preserve the approved sector and alias order for non-crossing membership bands.
        members = {row["name"]: row for row in result["members"]}
        sectors = {row["name"]: row for row in result["sectors"]}
        result["members"] = [members[name] for name in membership]
        result["sectors"] = [sectors[key] for key in dict.fromkeys(membership.values())]
        result["directions"] = {label: sum(m["direction"] == label for m in members.values())
                                for label in ("Up", "Flat", "Down")}
        windows[str(length)] = result
    source = dict(version="flow/1", mode="SYNTHETIC_ONLY", benchmark=_BENCHMARK,
                  sessions=[day.isoformat() for day in _SESSIONS], membership=membership, prices=prices)
    digest = sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()
    return dict(version=source["version"], mode=source["mode"], as_of=_SESSIONS[-1].isoformat(),
                evidence_id=digest, windows=windows)
