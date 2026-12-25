# Direct DW Runtime Messaging

## Objective

Make DW reply directly to a client message through a continuously available or request-activated DW runtime. GitHub Actions scheduled Terminal Runner must no longer be on the primary message path.

The target is direct request/response messaging, not merely moving the existing polling schedule to another host.

## Binding constraints

- DW must use only the DW AI engine. Remove external AI providers and integrations from the target architecture; do not route inference to Cloudflare Workers AI, Inferway, or another external AI API.
- The DW AI engine is the sole reasoning/inference authority. Hosting the runtime must not introduce a second AI engine or external fallback.
- Cloudflare may remain infrastructure for gateway, authentication, encrypted mailbox, D1, memory metadata, and persistence; it is not the AI engine.
- Do not change or weaken existing security, HMAC authentication, authorization, encryption, rate limits, audit controls, or privilege boundaries.
- Do not introduce paid infrastructure, paid inference, or usage that can incur charges without separate approval. Prefer a verified zero-cost hosting/runtime design.
- Do not read, expose, rotate, or modify secrets as part of this work.
- Do not assume Railway is available.
- Do not delete or disable the existing Terminal Runner until the replacement passes end-to-end acceptance and a safe cutover is approved.
- No independent-review gate. Use automated validation and acceptance tests.

## Current architecture to verify

The currently documented path is:

1. Client submits an authenticated message to the Cloudflare Worker.
2. Worker persists it in the D1 mailbox.
3. GitHub Actions starts the Python Terminal Runner on a schedule.
4. Runner claims a pending message, invokes DW conversation/inference logic, and submits a reply.
5. Client retrieves the reply.

The exact current code paths, payload contracts, persistence semantics, provider configuration, and failure behavior must be verified from source before implementation. A processed status or successful workflow is not proof that inference succeeded.

## Target architecture

1. Client sends a message directly to a DW Runtime HTTP endpoint.
2. Runtime authenticates the caller using the existing security contract; no security downgrade or bypass is allowed.
3. Runtime loads the required conversation context and DW memory.
4. DW orchestration invokes only the DW AI engine. No external AI provider, API, proxy, or fallback is permitted.
5. Runtime persists the user message, execution state, and assistant response with idempotency and recovery semantics.
6. Runtime returns the DW-generated response to the client in the same request/response flow. Streaming may be added only if supported end-to-end and does not compromise recovery.
7. Existing Cloudflare gateway/storage services may remain where appropriate. GitHub Actions remains CI/development infrastructure, not the live message processor or AI engine.

## Work phases

### Phase 1 — Source and dependency audit

- Trace client -> Worker -> D1 -> Terminal Runner -> conversation engine -> DW AI engine -> reply -> client.
- Identify Python modules, environment assumptions, dependencies, startup requirements, and long-running process needs.
- Identify whether the current conversation and DW AI engines can run inside an HTTP service without being coupled to the Runner polling loop.
- Find all external AI provider adapters, endpoints, fallback paths, and configuration switches; plan their removal from the active DW architecture without exposing or changing credentials.
- Record current auth, encryption, message identity, ordering, retry, timeout, and error semantics.
- Identify runtime hosting candidates compatible with the actual dependency footprint and zero-cost constraint; do not create services or incur charges during this audit.

Deliverable: source-grounded architecture/dependency report, external-AI removal inventory, and hosting compatibility matrix.

### Phase 2 — Runtime boundary and API contract

- Define a transport-independent conversation service interface.
- Define direct message request/response schemas, correlation IDs, idempotency keys, timeouts, and error responses.
- Bind inference exclusively to the DW AI engine; reject external provider selection and external fallback.
- Keep memory and task-ledger operations behind existing DW abstractions where possible.
- Specify how the direct path avoids duplicate processing if a client retries.

Deliverable: documented API contract and component boundary tests.

### Phase 3 — Direct runtime implementation

- Implement an HTTP application/runtime adapter around DW's existing conversation and DW AI engine components.
- Remove external AI provider integrations and fallback routes from the active runtime path.
- Add health/readiness endpoints that do not disclose secrets or sensitive state.
- Preserve authentication, authorization, encryption, rate limits, and audit events.
- Persist durable state before acknowledging completion.
- Ensure DW engine failures return an explicit failure state, never a fabricated success or generic assistant answer presented as successful inference.
- Add graceful shutdown, bounded concurrency, timeout handling, and recovery behavior.

Deliverable: runnable runtime with automated unit and integration tests.

### Phase 4 — Hosting adapter and deployment readiness

- Select a host only after Phase 1 compatibility and cost checks.
- Support environment-based configuration without committing secrets.
- Provide reproducible build/start instructions and health checks.
- Keep the existing production route and Runner intact until cutover acceptance.
- Do not create paid resources or deploy to production without explicit approval.

Deliverable: deployable artifact/configuration and a documented zero-cost/usage-limit assessment.

### Phase 5 — End-to-end acceptance and cutover

Acceptance must prove all of the following:

1. A real client sends a new message to the direct runtime endpoint.
2. DW authenticates and accepts the request without bypassing existing security.
3. The DW AI engine actually runs and produces the response; evidence identifies the DW engine without exposing credentials.
4. No external AI API/provider/fallback is called during the exchange.
5. DW uses the intended conversation context and memory behavior.
6. The runtime returns a meaningful DW-generated response to the same client request.
7. The message and response are durably recorded and recoverable.
8. Retrying the same idempotency key does not duplicate the conversation turn.
9. DW engine timeout/failure is reported honestly and can be retried safely.
10. No GitHub Actions scheduled Runner execution is required for the direct exchange.
11. Existing security and authorization tests remain passing.

Only after these checks pass should a separate, explicit cutover decision retire the Runner from the primary path. The Runner may remain as a manual recovery/maintenance tool if it is still useful.

## Exit criteria

This work is complete only when direct client-to-DW-AI-engine-to-client communication is demonstrated by end-to-end acceptance evidence, with no external AI dependency and no scheduled Runner requirement. A healthy host, a successful deployment, a queued message, a processed flag, or a CI-green result alone does not satisfy the objective.