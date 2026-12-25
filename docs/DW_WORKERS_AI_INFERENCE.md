# Legacy DW Terminal — Cloudflare Workers AI (Historical Record)

> **Status: legacy external-AI implementation removed from PR #121 candidate.**
>
> This document records the former implementation on the baseline branch. It is not an approved runtime path. The current PR #121 branch removes the Workers AI binding, inference route/handler, Runner callback, and obsolete test expectations. The remaining Worker responsibilities are gateway, authentication, encrypted mailbox, D1 metadata/persistence, rate limiting, audit, and notification/dispatch.

## Historical implementation on baseline

- Former model identifier: `@cf/zai-org/glm-4.7-flash`
- Former route: `POST /v1/terminal/inference`
- Former call: `env.AI.run(...)` in the Cloudflare Worker
- Former message path: mailbox → GitHub Actions Terminal Runner → Worker inference route → Worker reply route.

This was external AI inference and conflicts with the current owner requirement. Do not restore the binding, route, handler, model selection, or fallback.

## Current replacement on PR #121 branch

1. `DWInferenceEngine` defines the DW-owned inference boundary.
2. `LocalLoopbackInferenceEngine` uses only a model server on the same host as the DW process.
3. The Runner workflow provisions Ollama locally, configures the loopback endpoint, and uses a cached local model.
4. Cloudflare stores/forwards messages and notifications; it does not execute inference.
5. Real message-to-local-model-to-reply acceptance remains pending. Do not claim the replacement is operational until this is proven.

## Security and lifecycle

Preserve installation HMAC authentication, replay-protected nonces, AES-GCM mailbox encryption, rate limiting, audit, and least privilege. Do not remove Terminal Runner until its replacement passes end-to-end acceptance. Do not deploy or cut over as part of this source-level migration work.

Android/APK work is explicitly deferred until PR #121 is complete, runtime acceptance passes, and the owner separately authorizes starting Android work.
