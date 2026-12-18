# Phase 3 review of the ORB foundation

18 December 2026 · main · HEAD 19a32ac · Python 3.12.16

**Finding.** The safeguards pass regression testing. Research comparisons would still confound timing with expiry, planned risk with filled risk, and data availability with market conditions. Resolve these before interpreting performance. See the [experimental design](orb-phase3-research.md).

## Review boundary

Reviewed all seven tracked modifications and four untracked files present before this review. The tracked diff contains 427 insertions and 18 deletions. Its SHA-256 from `git diff` was `3b033ac4814eff6f31cd0cf63cdab1a71bfa524c9098ea2f643d9094c0f8a774`. The untracked files require separate inclusion in any future review or commit.

| Paths relative to repository root | Review |
| --- | --- |
| src/quantedge/backtesting/{__init__,models,engine}.py | New exports, session validation, eligibility, exit precedence, trade limits and deterministic UUIDs |
| src/quantedge/market_data/models.py | Existing timestamp retained as bar open, close derived one minute later |
| src/quantedge/paper_trading/service.py | New date and expiry checks after acceptance |
| tests/unit/{test_backtesting_engine,test_signal_lifecycle}.py | Existing tests retained, additional scheduling, identity and validity checks |
| src/quantedge/strategies/orb/{__init__,opening_range}.py | Untracked. Immutable range evidence, temporal validation and identity helper |
| tests/strategies/test_orb_opening_range.py | Untracked. Coverage, time boundaries, direct construction, prefix and identity tests |
| docs/strategies/orb.md | Untracked. Approved Phase 2 scope, open trading rules and simulation contract |

No source, tests, approved document or data were changed during this review. No candidate performance was calculated.

## Regression verification

Ran `.venv/bin/python -m pytest -q` with bytecode and pytest caching disabled. **297 passed in 0.64 s, zero failures, errors or skips.** Repeated with `-rA` to reconcile the counts by module. All 297 passed again. The earlier committed baseline was 233. This review exercised the working tree. The suite includes 19 practice tokenizer/BPE cases. Test count alone cannot establish trading validity.

| Test directory | Module counts, omitting test_ and .py | Passed |
| --- | --- | ---: |
| tests/analytics | aggregation 8, atr_volatility 10, session_statistics 3 | 21 |
| tests/market_data/providers | upstox 18, upstox_instrument_mapping 9, upstox_instruments 12 | 39 |
| tests/market_data | pipeline 7, quality 9, upstox_ingestion 8, upstox_intraday_ingestion 3 | 27 |
| tests/strategies | orb_opening_range 25 | 25 |
| tests/unit | backtesting_engine 46, backtesting_models 8, bpe 5, bpe_tokenizer 14, config 14, csv_reader 9, instrument_master 28, instruments 5, market_data 7, market_data_pipeline 1, parquet_store 6, provider_mapping 4, signal_lifecycle 16, trade_execution 9, trade_signal 13 | 185 |
| Total | 26 modules with collected cases | 297 |

An existing coverage gap is easy to miss. The 27th test file, tests/analytics/test_indicators.py, contains implementation code and contributed zero tests. The separate test_atr_volatility.py imports the production functions and includes six ATR tests. This predates the reviewed changes.

## Findings by impact

### Blockers for valid comparisons

1. **Expiry depends on timestamp interpretation.** In backtesting/engine.py lines 160–179, expiry is exclusive. A minute-aligned signal under NEXT_OPEN cannot fill with one minute of validity. AVAILABLE_AT can fill at equality only when information is actually available. A focused check reused the existing unit fixture with a free position and no delay. The table gives elapsed minutes from the supplied timestamp to the simulated fill. This is an engine boundary check, not a strategy trial.

   | Timing | One minute | Three minutes | Five minutes |
   | --- | --- | --- | --- |
   | NEXT_OPEN | Expired | +1 | +1 |
   | AVAILABLE_AT | +0 | +0 | +0 |

   The engine keeps unconsumed signals eligible after a position closes, yet consumes a gap-rejected signal before validating geometry. Later execution can therefore reflect queueing. Approve explicit retry, cancellation and delay policies. Test expiry at equality, a blocked position, a missed open and a repeat breakout. Never label a close-based decision with its source bar open in AVAILABLE_AT mode.

2. **No lifecycle record for unfilled signals.** The engine returns trades only. Its filters and continue branches lose rejection reasons. It cannot distinguish an expired candidate from one blocked by the cap. SignalLifecycle tracks human decisions and cannot substitute for a simulation event log. Require terminal-state conservation before comparing conversion rates.

3. **Risk and execution use different prices.** TradeSignal requires proposed levels before entry. The engine fills at the slipped open and retains the original levels. Targets described as multiples of filled risk cannot be inferred from suggested_entry. BacktestConfig fixes quantity across trades. Risk sizing and fill-relative targets need explicit execution support. Test gaps, tick rounding and the case where no whole lot fits.

4. **Costs and metadata are incomplete.** The engine applies adverse basis-point slippage and twice the flat brokerage. It does not enforce lot or tick size, margin, statutory charges or liquidity. The instrument loader passes the provider tick field through. Reconcile its units against dated exchange specifications. A zero-volume bar can currently produce a simulated fill. A slippage setting of 10,000 bps is accepted and can produce a zero sell price incompatible with positive trade prices. Reject impossible economics before a run.

5. **Single-expiry coverage.** Ingesting the nearest active contract using a current master snapshot can misrepresent historical availability. The local sample does not span multiple contract cycles. Dated instrument and calendar evidence is required. See the data inventory in the research plan.

### Behavior changes and design risks

- Compared with HEAD, even unscheduled fills now exclude exact expiry and prior IST dates. The paper service also blocks accepted signals after expiry or across dates. This affects any future multi-day strategy. Retain explicit compatibility tests and document the scope. Paper acceptance remains distinct from eligibility to open.
- Scheduled exits use the bar completion time. Legacy exits retain the candle label, including final-close liquidation. Legacy end_time includes a bar opening exactly at that instant, so its close may lie beyond an as-of boundary. Use complete scheduled sessions for ORB research. A reported bar close is an observation time, not an intrabar execution timestamp.
- The guard for missing minutes checks the entire schedule before replay. It prevents silent gaps but can reject a whole run for one bad minute. Do not select morning trades using knowledge of an afternoon outage. Record the failure and affected dates, preserve causal prefix tests separately and disclose missing-data sensitivity.
- BacktestSession has one window per IST date. It reserves the last bar for exits and enforces an exclusive cutoff. The opening-range helper checks a single IST date but cannot establish membership in that window, confirm NIFTY identity or check the contract's expiry. A directly constructed range cannot prove source completeness. Bind actual source rows to session and contract metadata at the research boundary.
- The one-minute duration appears in MarketCandle, backtesting and opening-range validation. This agrees today. Extending CandleTimeframe without synchronized tests would be unsafe. Aware UTC instants and IST date comparisons are otherwise consistent.
- Scheduled equal-time signals sort by ID. Legacy ties retain supplied order. Lexical ID is reproducible but has no trading rationale. Changing a configuration fingerprint may change tie priority. Require a specified conflict policy before comparisons.
- Trade UUIDs identify instrument, signal and entry time. They can recur across cost scenarios. Signal IDs rely on the supplied parameter identity and omit data revisions. Join results by run ID plus trade ID and retain source fingerprints. Identical inputs should replay identically.
- Stop-first handling is conservative when both levels occur in a candle. For an existing position, an open already beyond target followed by a stop touch still gives stop priority. Report ambiguous cases and test a separately approved gap convention. OHLC alone cannot recover the path.
- Current drawdown is realized only. The engine does not store excursion paths or unrealized equity. ATR uses Wilder smoothing by instrument across supplied dates. Its library default is not approval of an ORB period or reset policy.

## Before implementation review

Require regression cases for the timing table, terminal signal reconciliation, tie conflicts, future missing data, gaps through targets, zero-volume fills, invalid tick or lot metadata, ATR warm-up across expiries, variable costs and trade-level excursion bounds. Keep execution accounting in backtesting, contract facts in instruments, and deterministic setup evidence in strategies. No new broker path or AI calculation is needed.
