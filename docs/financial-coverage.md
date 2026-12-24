# Offline financial input coverage · ORB

The [financial approval packet](approval-packet.md#b--financial-paper-execution--separate-future-approval) remains separate from supervised read-only observation. This check evaluates supplied files only. A clean report grants no financial approval, market-data access or execution authority.

## Private operator workflow

1. Use a trusted, local, single-session `BacktestConfig` JSON export with dated economics, explicit slippage, an approved calendar and no credentials. Serialize financial decimals as strings. Supply the actual reviewed case rather than adapting synthetic demonstration numbers.
2. Provide the bare `contract` object from a reviewed local [observation plan](controlled-observation.md) for the same session date. Supply only trusted files because this object identifies two absolute local master paths. Do not supply the full plan, credentials or account data. The existing verifier hashes both masters, parses Upstox and relies on the operator's review of the NSE row.
3. Run locally from the Git root with the environment variables pointing to those private files. The command reads files without writing to the journal, requesting account details, fetching prices or constructing signals.

```sh
PYTHONPATH=src .venv/bin/python -B -m quantedge.backtesting.financial_coverage \
    --config "$QE_SESSION_CONFIG" --contract "$QE_CONTRACT_REVIEW"
```

Omit `--contract` to inspect other issues while contract evidence is pending. Exit 0 means the structural checks found no gaps. Exit 1 reports issues in JSON, and exit 2 indicates invalid input. Invalid or absent dated terms, insufficient fee-side coverage, incompatible research policy and an empty decision window fail configuration validation. Check the configuration locally and never paste private inputs into chat.

## What the report checks

- The approved research policy supplies the first possible decision at session open plus opening range plus one completed confirmation minute. The entry cutoff is exclusive. All emitted timestamps are in IST.
- Contract identity, exchange, status, expiry and currency must agree with the NIFTY Futures scope. The dated specification must have the verified price tick in rupees and the same unit lot size. Fixed quantities require whole lots.
- Margin coverage starts at the later of each requirement's effective and known-at instants and ends at its exclusive validity end. Coverage requires the same instrument and currency. The report exposes exact uncovered intervals, including sub-minute gaps between snapshots. At runtime margin must still be resolved at decision and fill.
- A missing per-trade or session budget is reported independently of sizing mode. A supplied zero is distinct from absent evidence. No amounts, source labels or paths are included in the report.

## What remains blocked

For each session obtain the point-value and quantity convention, reviewed account-specific tariff with both-side examples, date-effective statutory treatment and rounding, actual margin evidence with applicability and knowledge times, and calendar overrides. The current per-lot margin model cannot establish nonlinear or portfolio-specific allowances. The tariff model cannot certify unsupported allocation across orders. Never infer those details from a public tariff or an observation success.

Approve funding, reserve, risk and exposure limits, sizing and liquidity rules separately. A time interval covered by margin evidence offers no guarantee that funds suffice. No fill simulation occurs here. The check cannot authenticate an operator attestation, provenance of the supplied schedules or actual quote time. The D5 envelope and last trade alone remain insufficient to authorize fills. See the [evidence checklist](research/evidence-checklist.md) for the research backlog.

## Offline verification

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q tests/market_data/test_financial_coverage.py
```

Tests use only synthetic economics and disposable compressed master fixtures. No personal financial configuration was tested or inferred.
