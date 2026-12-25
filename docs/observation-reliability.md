# Observation reliability · offline checkpoint

24 December 2026. [Incident investigation](reconciliation-investigation-20261224.md) and [operator controls](controlled-observation.md).

## Local demo

From the repository root with the existing Python 3.12 environment, run

```sh
PYTHONPATH=src .venv/bin/python -B scripts/demo_observation_v2.py
```

Open the temporary launcher printed locally and choose **Open private QuantEdge workspace**. Reopen the launcher if you refresh. Stop with Ctrl+C. Do not share the launcher. This cycles through independent synthetic pending, verified, stale and overdue snapshots every eight seconds. It uses neither a credential nor an external provider. The synthetic countdown is a fixture, not elapsed live time.

[Desktop](verification/v2/observation.png) · [Mobile](verification/v2/observation-mobile.png)

V2 observation has a dedicated asset list, a private loopback capability and a separate serializer. It exposes no action, analysis, model or journal routes. Price, D5 indications and their different ages remain separate from REST coverage. The chart uses only contiguous REST-verified minutes. Book age remains unknown and execution is always disabled. V1 and the existing V2 offline replay remain available.

## Opt-in policy

Both new options are off in legacy plans. Changing a plan requires a fresh digest and supervised approval.

- `observation_v2` selects the read-only observation display. Requires history on and annotations off.
- `history_pending_timeout_ms` is an optional integer measured from the missing candle's close. Requires history, zero retries and no ORB cutoff. It must exceed one minute plus the configured request offset and fit inside the window. Omit for immediate failure on any REST gap.
- Never extend the window to obtain another check. At most one scheduled GET per minute. Keep the original response cutoff at request start. This change adds no retry, cache bypass or new endpoint.

Only a single trailing REST gap with explicit stream coverage is eligible. The REST prefix must agree with all overlapping stored bars. A pending candle stays off the verified chart and blocks analytics. The next normal request must independently cover the old gap. Only a distinct new trailing omission can then receive another deadline. Deadline equality, late evidence writes, regressions, revisions, interior gaps, duplicate bars and failed checks fail closed. The supervisor and transport check the deadline independently of browser requests. A pending interval at cutoff is inconclusive.

The private recorder stores local pre-send, headers and body-read times, monotonic duration from before connection setup through body read, and optional parsed HTTP Date and Age. Invalid or duplicate metadata is omitted as a measurement. No raw headers or payloads are retained. These are client measurements. Never infer exchange time or guaranteed publication latency from them.

## Next decision

For one supervised five-minute diagnostic, consider a deadline of 82 seconds after the missing close. The engineering budget combines one scheduled minute, the previously tested two-second offset, one ten-second market-update allowance and one ten-second request allowance. The wait can end earlier on a failed next check, stale feed or cutoff. This proposal is unapproved and provides no provider SLA. The 90-second synthetic test value is confined to fixtures.

Before connecting, prepare a new one-use supervisor for the V2 serialized shape. The previous supervisor expects top-level candles and rejects pending outcomes. Verify the instrument and mode, use series[1m] for the verified chart and current_merged for coverage, require execution disabled, check each pending deadline and retain an independent hard cutoff. Rehearse the actual supervisor against synthetic snapshots first. Reconfirm dated masters, session calendar, isolated runtime, clock, host and approved digest. Require local confirmation and hidden entry. Do not reuse expired authorizations.

Success requires sustained fresh observations across minute transitions, proof that each pending interval was independently covered, no unresolved gap at cutoff, no execution paths and clean shutdown. Unresolved publication timing needs additional supervised evidence. Account economics remain a [separate gate](financial-coverage.md).

## Verification record

185 focused checks and 945 complete tests passed. Independent QA reproduced both incident timings with synthetic prices and exercised failure at deadline equality, delayed disk writes, prior REST regression, duplicate and conflicting bars, stale data and late responses. The isolated observer runtime imported the V2 renderer and loaded its five assets. Chrome exercised synthetic desktop and mobile observation, depth withdrawal, changing prices, chart timeframe and zoom, existing replay controls and historical prefix isolation. No authenticated transport was opened.

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q
PYTHONPATH=src .venv/bin/python -B scripts/verify_observation_v2.py
PYTHONPATH=src .venv/bin/python -B scripts/verify_workspace_v2.py
```

## Supervisor handoff and local startup

The reusable `quantedge.api.observation_guard.inspect_snapshot` now validates the V2 shape. Call it on each decoded private snapshot with the approved Plan, verified mapping and current aware clock. Keep its production mode default. The synthetic flag is for tests only. Stop on any failure. Record only returned diagnostic counts and codes. Check time, window and independent alarm outside this helper as well, including when there is no response.

A local test measured a 35.007-second reverse lookup of the literal loopback address. This could exceed the private launcher startup limit before a feed starts. The server now binds 127.0.0.1 directly and publishes the actual bound port without hostname resolution. This is independent of the two historical REST gaps. The authentication, capability, origin, content policy and private launcher restrictions are unchanged.

Final follow-up verification passed 17 supervisor and loopback tests and 962 complete tests. Local V2 server creation took 0.0722 seconds in one measured run. Synthetic desktop and mobile Chrome observation passed again.

## Five-minute gate · 25 December 2026

Run `PYTHONPATH=src .venv/bin/python -B scripts/rehearse_supervised.py` from the repository root. This drives a synthetic clock through 300 D5 updates using the worker, serializer and supervisor. The four scenarios cover uninterrupted verification, a recovered omission, rolling omissions and an unresolved final candle. No provider requests are made.

For the next private supervisor use `FiveMinuteReview(plan, mapping)` from `quantedge.api.observation_trial`. Call sample for every private snapshot. Stop on failure. Record finish with the observed shutdown time and independent cutoff result. A five-minute candidate requires five sequential scheduled checks, independent resolution of all missing minutes, observed fresh trade evidence in each minute, valid D5 and a timely shutdown. Review actual coverage duration and the recorder separately. A passing result only qualifies for review. Synthetic sessions never qualify for a longer run.

V2 plan loading additionally joins the hashed NSE FO file to the exact exchange token and checks unique identity, index future, normal eligibility, expiry, lots and tick against the previously verified provider terms. The [NSE FO master specification](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_MasterData_Technical_Specifications.pdf#page=13) describes the 1980 expiry epoch. Calendar date only is compared. Human confirmation of the effective master date, provenance, current eligible contract, multiplier and session schedule remains required. The archived December 24 match cannot authorize another date.

The previous private launcher is retired. A new template has been rehearsed locally using synthetic snapshots, a simulated clock and a stubbed browser launch. Bind it only after dated evidence, build, settings, clock, approved digest and window are confirmed. A subsequent 60-minute trial requires a separate plan, a duration-specific review and independent approval.
