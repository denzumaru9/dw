# DW Workers AI Inference — Historical Record

> **Current status: removed from the DW runtime.** The current implementation does not expose Cloudflare Workers AI as an inference provider, fallback, or mailbox processor. The memory gateway is not an inference host.

## Historical implementation

The repository previously contained:
- A Cloudflare Workers AI binding and a `@cf/zai-org/glm-4.7-flash` model selection.
- An authenticated `POST /v1/terminal/inference` route.
- An optional mailbox fast path controlled by `DW_TERMINAL_INFERENCE_MODE=workers_ai`.
- A Python `CloudflareWorkersAIEngine` fallback controlled by `DW_WORKERS_AI_FALLBACK_ENABLED=true`.
- A `MemorySyncClient.terminal_inference()` method that called the hosted route.

These paths conflicted with the owner requirement that DW inference use only a local, same-host model runtime with no external AI fallback or paid inference dependency.

## Current runtime contract

- `DWInferenceEngine` remains the transport-independent interface.
- `LocalLoopbackInferenceEngine` is the only concrete Python inference adapter.
- `HybridInferenceEngine` remains only as a backwards-compatible import alias to the local-only adapter; it has no fallback object or provider rotation.
- The legacy `DW_WORKERS_AI_FALLBACK_ENABLED` and `DW_TERMINAL_INFERENCE_MODE` variables do not enable any remote inference.
- The Cloudflare Worker has no AI binding, AI model invocation, terminal inference route, or background AI mailbox processor.
- New mailbox messages are dispatched to the owner-controlled Terminal Runner path. That runner is currently held by owner instruction; do not reactivate it without explicit reauthorization.
- If local inference is absent or fails, DW reports an explicit unavailable/error state. It must not silently substitute a canned acknowledgement or a hosted model.

Cloudflare remains responsible for owner-authenticated gateway, encrypted mailbox, D1 persistence, rate limiting, audit, and notification/dispatch only.

## Validation requirements

Automated tests must prove that:
- The old inference route returns `404 not_found`.
- Legacy Workers AI configuration cannot suppress runner dispatch or invoke an AI binding.
- The Python adapter never falls back when the old environment variable is set.
- Local provider failures remain explicit and no remote retry occurs.

No source-level removal authorizes deployment or changes to the currently deployed Worker. Any production deployment remains a separate, explicitly approved action.
