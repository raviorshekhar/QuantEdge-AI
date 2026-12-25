"""Bind one observation day to reviewed local master files. No provider calls."""

from datetime import date
from decimal import Decimal, localcontext
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import zlib

from quantedge.instruments.provider_mapping import InstrumentProviderMapping
from quantedge.market_data.providers.upstox_instruments import UpstoxInstrumentMasterLoader

_FIELDS = {"as_of", "key", "symbol", "expiry", "lot", "tick_rupees", "provider_units_per_rupee",
           "nse_reviewed", "nse_path", "nse_sha256", "upstox_path", "upstox_sha256"}


def _master(plan, source):
    path = Path(plan[source + "_path"])
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError
    # Bound both the input and decompression. Hash the exact bytes consumed.
    with path.open("rb") as stream:
        raw = stream.read(64 * 1024 * 1024 + 1)
    if len(raw) > 64 * 1024 * 1024 or hashlib.sha256(raw).hexdigest() != plan[source + "_sha256"]:
        raise ValueError
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as compressed:
        data = compressed.read(256 * 1024 * 1024 + 1)
    if not data.strip() or len(data) > 256 * 1024 * 1024:
        raise ValueError
    return data


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError
    return row


def verify_contract(plan: dict, day: date) -> InstrumentProviderMapping:
    """The operator attests the NSE CSV match. Independently parse Upstox BOD."""
    try:
        if (type(plan) is not dict or plan.keys() != _FIELDS or plan["nse_reviewed"] is not True
                or plan["as_of"] != day.isoformat()
                or plan["nse_sha256"] == plan["upstox_sha256"]
                or not re.fullmatch(r"NSE_FO\|[0-9]+", plan["key"])
                or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,12})?", plan["tick_rupees"])
                or any(type(plan[k]) is not int or plan[k] <= 0
                       for k in ("lot", "provider_units_per_rupee"))):
            raise ValueError
        _master(plan, "nse")
        records = json.loads(_master(plan, "upstox"), parse_float=Decimal, object_pairs_hook=_unique)
        instruments, mappings = UpstoxInstrumentMasterLoader().build_instruments(records, day)
        row, = (r for r in records if r.get("instrument_key") == plan["key"])
        mapping, = (m for m in mappings if m.segment == "NSE_FO"
                    and m.provider_instrument_id == plan["key"])
        contract, = (i for i in instruments if i.instrument_id == mapping.instrument_id)
        with localcontext() as ctx:
            ctx.prec = 24 + len(str(plan["provider_units_per_rupee"]))
            tick = Decimal(plan["tick_rupees"]) * plan["provider_units_per_rupee"]
        if (row["exchange"] != "NSE" or type(row["expiry"]) is not int
                or row["underlying_key"] != "NSE_INDEX|Nifty 50"
                or str(row["exchange_token"]) != plan["key"].split("|")[1]
                or mapping.provider_symbol != plan["symbol"]
                or contract.expiry_date < day or contract.expiry_date.isoformat() != plan["expiry"]
                or contract.lot_size != plan["lot"] or contract.tick_size != tick):
            raise ValueError
        return mapping.model_copy(update={"valid_to": day})
    except (TypeError, AttributeError, ValueError, OSError, EOFError, KeyError, ArithmeticError,
            zlib.error, RecursionError):
        raise ValueError("Cannot verify dated NIFTY futures contract evidence") from None


def verify_nse_row(contract: dict) -> None:
    """Extra V2 check of the attested NSE FO master against the verified provider terms."""
    import csv
    from datetime import datetime, timedelta

    try:
        raw = _master(contract, "nse")
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        names = reader.fieldnames
        if not names or len(set(names)) != len(names):
            raise ValueError
        token = contract["key"].split("|")[1]
        row, = (r for r in reader if r["FinInstrmId"] == token)
        numeric = ("MinLot", "NewBrdLotQty", "XpryDt", "MtrtyDt", "BidIntrvl")
        if not all(re.fullmatch("[0-9]+", row[k]) for k in numeric):
            raise ValueError
        # The NSE epoch is local midnight. Compare calendar dates, never infer
        # trading cutoffs from the encoded time of day or from the symbol name.
        expiry = (datetime(1980, 1, 1) + timedelta(seconds=int(row["XpryDt"]))).date()
        with localcontext() as ctx:
            ctx.prec = 32
            tick_paise = Decimal(contract["tick_rupees"]) * 100
        if (None in row or None in row.values() or row["FinInstrmNm"] != "FUTIDX"
                or row["TckrSymb"] != "NIFTY" or row["OptnTp"] != "XX"
                or row["DelFlg"] != "N" or row["ElgbltyNrmlMkt"] != "1"
                or row["XpryDt"] != row["MtrtyDt"] or expiry.isoformat() != contract["expiry"]
                or int(row["MinLot"]) != contract["lot"] or int(row["NewBrdLotQty"]) != contract["lot"]
                or int(row["BidIntrvl"]) != tick_paise):
            raise ValueError
    except (KeyError, ValueError, TypeError, ArithmeticError, OSError, EOFError,
            IndexError, csv.Error, zlib.error):
        raise ValueError("NSE futures row does not confirm contract terms") from None
