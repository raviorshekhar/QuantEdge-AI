# Local Copilot · synthetic extractive RAG

Run from the repository root on the reviewed macOS host. Keep API tokens, private account details and journal data out of command arguments.

```sh
PYTHONPATH=src .venv/bin/python -B -m quantedge.api.local_copilot --fixture closed 'What is my net P&L?'
PYTHONPATH=src .venv/bin/python -B -m quantedge.api.local_copilot --fixture open 'What is my position risk?'
PYTHONPATH=src .venv/bin/python -B -m quantedge.api.local_copilot 'Explain opening range'
PYTHONPATH=src .venv/bin/python -B -m quantedge.api.local_copilot --fixture expired 'Why was this missed?'
```

The last command advances one disposable demo to the original expiry. Python checks the signal, Edge Report and exact proposal and expiry events at that instant. It gives the signal ID, evidence digest, IST times and supporting fields. In this example no acceptance, rejection or fill was recorded. The model may select the pinned expiry passage or abstain. This question abstains on other dispositions and later snapshots. It cannot attribute a user's intent or explain a live outage.

Each CLI invocation creates a disposable synthetic replay. Python verifies the V2 evidence digest and uses the existing read-only evidence tool. A topic index retrieves reviewed excerpts from four pinned project documents. Only a canonical question, those passages and a restricted ID schema reach the model. Python returns the deterministic answer and a separate exact related passage with line numbers and document hash. Unsupported questions, unavailable sources, changed checksums, model failures and invalid selections abstain. The model can select context that is relevant to the topic but less specific than the question. No trading decisions depend on its output. The V2 dashboard retains its existing deterministic answers.

This opt-in implementation uses the previously installed [Phi-3](https://ollama.com/library/phi3) model with its local MIT license and Ollama 0.17.7. No weights are distributed. An ephemeral copy of the pinned model is verified against its manifest. The process uses a temporary home, a dedicated loopback listener, [cloud features disabled](https://docs.ollama.com/faq), a macOS sandbox denying non-loopback network traffic and real-home file access, and [structured generation](https://docs.ollama.com/api/generate). No pull, external inference or existing service is used. Use a trusted single-user machine because the short-lived Ollama loopback listener itself lacks authentication. No persistent index, chat storage or model integration with live observation exists.

The offline test suite uses a fake selector. A separate real-model smoke run exercised opening range, risk and net P&L on synthetic snapshots. It verifies the local inference path, without establishing general accuracy.
