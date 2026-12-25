"""Synthetic paired contract files. No downloaded or account records."""
from datetime import datetime
import gzip
from hashlib import sha256
import json

import pytest

from quantedge.api.observe import load_plan
from test_observation_contract import evidence, make_plan


def source(tmp_path, evidence, *, duplicate=False, **replace):
    case = make_plan(evidence)
    case.update(observation_v2=True, history=True)
    contract = case["contract"]
    seconds = str(int((datetime(2026, 11, 4) - datetime(1980, 1, 1)).total_seconds()))
    row = dict(FinInstrmId="123", FinInstrmNm="FUTIDX", TckrSymb="NIFTY", XpryDt=seconds,
               MtrtyDt=seconds, MinLot="10", NewBrdLotQty="10", BidIntrvl="5",
               DelFlg="N", ElgbltyNrmlMkt="1", OptnTp="XX")
    row.update(replace)
    text = ",".join(row) + "\n" + (",".join(row.values())+"\n")*(2 if duplicate else 1)
    blob = gzip.compress(text.encode())
    (tmp_path/"nse.gz").write_bytes(blob)
    contract["nse_sha256"] = sha256(blob).hexdigest()
    plan = tmp_path/"plan.json"
    plan.write_text(json.dumps(case))
    return plan


def test_both_masters_agree(tmp_path, evidence):
    _, mapping, _ = load_plan(source(tmp_path, evidence))
    assert mapping.provider_instrument_id == "NSE_FO|123"


@pytest.mark.parametrize("difference", [
    {"duplicate": True}, {"FinInstrmId":"124"}, {"FinInstrmNm":"OPTIDX"}, {"TckrSymb":"OTHER"},
    {"XpryDt":"0", "MtrtyDt":"0"}, {"MtrtyDt":"0"}, {"MinLot":"20"}, {"NewBrdLotQty":"20"},
    {"BidIntrvl":"+5"}, {"MinLot":"1_0"}, {"BidIntrvl":"10"}, {"DelFlg":"Y"}, {"ElgbltyNrmlMkt":"0"}, {"OptnTp":"CE"},
])
def test_digest_alone_cannot_establish_terms(tmp_path, evidence, difference):
    with pytest.raises(ValueError, match="NSE futures row"):
        load_plan(source(tmp_path, evidence, **difference))
