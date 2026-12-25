# Legacy DW Terminal — Cloudflare Workers AI (Migration Blocker)

> **Status: legacy external-AI implementation. Not the target architecture.**
>
> The current Worker source still contains this route and the scheduled Terminal Runner still calls it. This conflicts with the owner's current requirement that DW use only its own local inference engine. Do not add new features to this path, enable new bindings, or treat this as the DW AI engine. It must be removed from the active message path after the local replacement is implemented and passes end-to-end acceptance. The existing Runner must not be removed before that replacement is proven.

## Legacy implementation (source inventory only)

- Model identifier: `@cf/zai-org/glm-4.7-flash`
- Route: `POST /v1/terminal/inference`
- Legacy call: `env.AI.run(...)` in the Cloudflare Worker
- Legacy message path: Android mailbox → D1 → GitHub Actions Terminal Runner → Worker inference route → Worker reply route → Android
- Authentication for the Worker route uses the existing installation HMAC and replay-protected nonce validation. This security contract must be preserved when the replacement is connected.

## Required migration

1. Implement and verify a local DW inference engine that is available to the actual message runtime.
2. Connect the engine to DW conversation/Brain and durable message history.
3. Prove real local inference, context continuity, idempotency, timeout/recovery, and authenticated response delivery.
4. Only after acceptance, remove the Workers AI binding/type, inference route/handler, Runner callback, and obsolete tests/configuration together.
5. Keep Cloudflare for gateway, authentication, encrypted mailbox, D1, rate limiting, audit, and persistence as appropriate. Cloudflare must not execute AI inference.

## Cost and security

This document is retained to explain the legacy source path, not to authorize its use. No new AI binding, deployment, paid resource, inference request, credential read, or security/authentication change is authorized by this document.
