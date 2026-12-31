# Cloudflare Workers AI Inference — historical removal and current provider contract

**Current status:** Cloudflare Workers AI is removed from the DW runtime. Cloudflare remains a gateway, mailbox, memory-sync, persistence, rate-limit, audit, and event-dispatch layer; it is not the current model inference host.

## Historical implementation (removed)

The repository previously contained:
- A Cloudflare Workers AI binding and `@cf/zai-org/glm-4.7-flash` model selection.
- An authenticated `POST /v1/terminal/inference` route.
- A mailbox fast path controlled by `DW_TERMINAL_INFERENCE_MODE=workers_ai`.
- A Python `CloudflareWorkersAIEngine` fallback controlled by `DW_WORKERS_AI_FALLBACK_ENABLED=true`.

Those Workers AI paths are not part of the current runtime. Legacy environment variables do not reactivate them.

## Current Python inference contract

The current Python provider boundary is implemented by `dw_engine/inference.py`, `llm_provider.py`, and `inferway_provider.py`.

- **Local loopback** is the default. It requires an explicit `DW_LOCAL_MODEL_URL` and `DW_LOCAL_MODEL` configured in the same host/process environment.
- **Inferway** is an optional external provider only when explicitly selected with `DW_CODING_PROVIDER=inferway` and a valid `INFERWAY_API_KEY`. The configured model is `qwen/qwen4-35b-a3b-uncensored` unless overridden.
- Provider selection is deterministic: one provider per request. There is no provider rotation or automatic fallback.
- HTTP 402 is a hard stop; transient retry is bounded. Provider errors remain explicit.
- `gemini_runner.py` is a legacy runner filename, not a Google Gemini model adapter.
- `HybridInferenceEngine` is a backwards-compatible alias to the local-only adapter; it does not restore Workers AI or a fallback chain.

The last recorded live Inferway acceptance returned HTTP 429 before the request lifecycle completed. Treat the adapter as integrated but live model acceptance as unproven until a successful current run completes authentication, generation, streaming, and DW lifecycle checks.

## Terminal Runner

The current `.github/workflows/dw-terminal-runner.yml` is event-driven through `repository_dispatch` with type `dw-terminal-mailbox-message`; it does not declare `workflow_dispatch` or a schedule. The authenticated TerminalHub can dispatch after a mailbox insert. The workflow selects local Qwen2.5-Coder 1.5B Q5_0 on an ephemeral GitHub Actions runner and disables external inference fallback.

This workflow configuration is not an always-on inference server and does not guarantee every mailbox request completes. There is no scheduled backlog recovery path. Do not infer live production availability from source configuration alone.

## Cloudflare responsibilities

Cloudflare services are used for owner-authenticated gateway and mailbox operations, D1 persistence, encrypted memory events, rate limiting, audit, and notification/dispatch. A mailbox event may trigger the GitHub runner, but the model inference itself runs on the ephemeral runner using its local loopback server.

## Validation and deployment boundary

Tests should prove that:
- Legacy Workers AI configuration cannot invoke an AI binding or old terminal inference route.
- The Python local provider never falls back remotely.
- Inferway can only be used when explicitly selected and correctly configured.
- Missing credentials, HTTP 402, and provider failures remain fail-closed.
- Terminal event dispatch remains authenticated and does not imply model readiness.

No source-level change authorizes a Cloudflare Worker deployment or a production configuration change. See [DW Model Catalog](DW_MODEL_CATALOG.md) for model identities and acceptance status.
