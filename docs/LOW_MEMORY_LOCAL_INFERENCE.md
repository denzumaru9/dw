# Experimental low-memory local inference profile

This is an opt-in alternative to the conservative standard bootstrap. It is
intended only to test whether a very small local model can complete the Phase 0
transport/runtime smoke test in a constrained Linux x86_64 Codespace.

## Profile

- Model: `qwen2.5-coder:0.5b-instruct-q4_K_M` (about 398 MB; Apache-2.0).
- Dedicated Ollama loopback endpoint: `127.0.0.1:11435`.
- Dedicated model directory: `~/.ollama-dw-low-memory/models`.
- Context length: 2,048 tokens.
- Parallel requests: 1; concurrently loaded models: 1.
- Output limit: 64 tokens for the one-request acceptance smoke test.
- Ollama cloud features disabled; no external inference fallback.
- Model is configured to unload after the request.

The script requires at least 1.5 GiB available RAM and 2 GiB free disk before
installation or model download. During the acceptance request it monitors
available RAM and stops the request if it falls below 384 MiB. These are
conservative operational guardrails for an experiment, not a guarantee that
the model will fit or run successfully. A memory-related failure leaves Phase 0
unaccepted; use a larger Codespaces machine rather than weakening the guard.

## Run

From the repository root:

```bash
bash scripts/prepare_low_memory_local_inference.sh
```

The script starts its own Ollama server on port 11435 so it does not reuse or
reconfigure an existing Ollama service. It installs the official Ollama runtime
only if the executable is absent. The model and logs remain under the user's
home directory. It does not start DW Terminal Runner or modify owner databases.

A `PASS` from `scripts/dw_local_acceptance.py` proves one real Python
request/response through the local loopback backend and the isolated durability
checks. It is a transport smoke test, not evidence of strong coding ability or
the six-tier algorithm assessment. A skipped or blocked run is never a pass.

The normal `scripts/prepare_local_inference.sh` remains unchanged and is still
the preferred standard profile when at least 3 GiB RAM is available.
