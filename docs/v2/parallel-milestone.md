# Offline analysis milestone · 24 December 2026

Use the [V2 offline launcher](production.md). Keep the [supervised monitor](offline-readiness.md) on its separately approved build. No account connection, new dependency, persistent chat store, paper activation or strategy parameter is introduced.

## Try the workflow

1. In a disposable synthetic session, accept or reject a proposal. Advance the replay. Check generated and available times separately. Inspect Journal filters, exposure, realized gross, costs, net, filled-risk R and the event timeline. Manual broker trades have no attached source and cannot contribute to this ledger.
2. Inspect Edge Report before and after advancing. Acceptance is a decision and can overlap a later terminal state. Ignored and missed require explicit evidence. Decision latency starts at proposal receipt. MFE and MAE in points are bounds from whole positive-volume exposure bars. Partial intervals and ambiguous exit minutes are excluded. No measured intervals means no estimate.
3. Compare directional price changes from the confirming close to 5, 15, 30 and 60 minutes later. Withhold delayed proposals, gaps, zero-volume windows and unseen endpoints. These overlapping observations assume no fill. One session supports no statistical inference or comparison across strategies.
4. Finish the demo and enter hypothetical buy and sell flat fees and slippage in Strategy Lab. Two isolated ORB engine runs verify the same synthetic candle digest. Equity changes at realized exits only. Inspect the configuration hashes and exact R in the record. No imported-price economics or optimization is inferred.
5. Ask Copilot about the signal, range, latest offline price, risk, net P&L, slippage or synthetic backtest. Inspect the field references and navigate to their source. A new snapshot clears the conversation. Unsupported requests abstain.

## Evidence and research choices

V2 binds read-only requests to a hash of the server projection, local capability and same origin. The browser supplies neither evidence nor file paths. The topic selector returns a closed identifier. Python validates the mode, as-of time and fields and formats the answer. This is structured retrieval with templates. No generative RAG or model is running.

The [prefix descriptors and chronological folds](offline-readiness.md) provide descriptive context only. [Hamilton's latent regime model](https://ideas.repec.org/a/ecm/emetrp/v57y1989i2p357-84.html) illustrates a different inference problem. Estimation needs representative histories. Defer fitting, use only filtered past information in any future replay, and exclude full-sample smoothing. No numerical score or confidence is published.

| Candidate | Decision before any trial |
|---|---|
| [Qwen2.5 7B Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct) | Apache 2.0 upstream. A nominal 7 billion weights at four bits alone require roughly 3.5 GB. Measure actual memory pressure, context cache, latency and battery impact alongside the browser on the 16 GB M4. Verify derivative license and hashes before use. |
| [Qwen2.5 3B Instruct](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct) | Separate research license requires review. Smaller size alone does not settle suitability. |
| [Hosted GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini) | Deferred pending spend, redaction, consent and [retention review](https://developers.openai.com/api/docs/guides/your-data). External processing adds network latency and usage costs. |
| [SQLite FTS5](https://www.sqlite.org/fts5.html) and [BGE small English](https://huggingface.co/BAAI/bge-small-en-v1.5) | Keep exact structured lookup for seven topics. For approved text, benchmark local lexical retrieval first. Compare MIT-licensed embeddings with a local exact vector scan only if paraphrase recall warrants it. Avoid a separate vector service. |

No reference implementation or weights were copied. For future adapters restrict model output to topic selection. Filter documents by permissions, version and visibility time before retrieval. Require stable document hashes and source spans. Compare held-out paraphrase recall, unsupported-answer rate, citation correctness, stale-state rejection, exact sign, unit and decimal agreement, memory, latency and cost. Reject any fabricated figure, future disclosure or cross-session leakage. Model performance remains unmeasured.

## Verification

48 focused checks and 867 complete tests passed. The independent review identified inconsistent delayed receipt labels and offline journal answers. Both were corrected. Chrome exercised desktop and mobile synthetic sessions and historical prefix isolation. Reproduce with the repository Python environment.

```sh
.venv/bin/python -m pytest -q
PYTHONPATH=src .venv/bin/python -B scripts/verify_workspace_v2.py
```

[Journal](../verification/v2/journal.png) · [Edge](../verification/v2/edge-mobile.png) · [Lab](../verification/v2/study.png) · [Copilot](../verification/v2/copilot.png)
