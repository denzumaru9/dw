# Direct DW Runtime Messaging

## Objective

Make DW reply directly to a client message through a continuously available or request-activated DW runtime. GitHub Actions scheduled Terminal Runner must no longer be on the primary message path.

The target is direct request/response messaging, not merely moving the existing polling schedule to another host.

## Non-goals and constraints

- Do not use Cloudflare Workers AI as DW's reasoning/inference engine.
- Cloudflare may remain infrastructure for gateway, authentication, encrypted mailbox, D1, memory metadata, and persistence.
- Preserve the configured DW inference provider contract (local-first where configured; an explicitly configured external provider may be used only under existing policy).
- Do not assume Railway is available.
- Do not introduce paid infrastructure, paid inference, or usage that can incur charges without separate approval.
- Do not read, expose, rotate, or modify secrets as part of this work.
- Do not weaken HMAC/authentication, authorization, encryption, rate limits, or privilege boundaries.
- Do not delete or disable the existing Terminal Runner until the replacement passes end-to-end acceptance and a safe cutover is approved.
- No independent-review gate. Use automated validation and acceptance tests.

## Current architecture to verify

The currently documented path is:

1. Client submits an authenticated message to the Cloudflare Worker.
2. Worker persists it in the D1 mailbox.
3. GitHub Actions starts the Python Terminal Runner on a schedule.
4. Runner claims a pending message, invokes DW conversation/inference logic, and submits a reply.
5. Client retrieves the reply.

The exact current code paths, payload contracts, persistence semantics, and failure behavior must be verified from source before implementation. A processed status or successful workflow is not proof that inference succeeded.

## Target architecture

1. Client sends a message to a DW Runtime HTTP endpoint.
2. Runtime authenticates the caller using the existing security contract (or a formally compatible, tested adapter).
3. Runtime loads the required conversation context and memory.
4. DW orchestration invokes the configured DW inference engine; Cloudflare Workers AI is not used as the model backend for this target.
5. Runtime persists the user message, execution state, and assistant response with idempotency and recovery semantics.
6. Runtime returns the assistant response to the client in the same request/response flow. Streaming may be added only if supported end-to-end and does not compromise recovery.
7. Existing Cloudflare gateway/storage services remain usable where appropriate. GitHub Actions remains CI/development infrastructure, not the live message processor.

## Work phases

### Phase 1 — Source and dependency audit

- Trace client -> Worker -> D1 -> Terminal Runner -> conversation engine -> provider -> reply -> client.
- Identify Python modules, environment assumptions, dependencies, startup requirements, and long-running process needs.
- Identify whether the current conversation and inference engines can run inside an HTTP service without being coupled to the Runner's polling loop.
- Record current auth, encryption, message identity, ordering, retry, timeout, and error semantics.
- Identify runtime hosting candidates compatible with the actual dependency footprint and the zero-cost constraint; do not create services or incur charges during this audit.

Deliverable: source-grounded architecture/dependency report and hosting compatibility matrix.

### Phase 2 — Runtime boundary and API contract

- Define a transport-independent conversation service interface.
- Define direct message request/response schemas, correlation IDs, idempotency keys, timeouts, and error responses.
- Keep provider selection inside DW's configured inference layer.
- Keep memory and task-ledger operations behind existing DW abstractions where possible.
- Specify how the direct path avoids duplicate processing if a client retries.

Deliverable: documented API contract and component boundary tests.

### Phase 3 — Direct runtime implementation

- Implement an HTTP application/runtime adapter around DW's existing conversation and inference components.
- Add health/readiness endpoints that do not disclose secrets or sensitive state.
- Preserve authentication, authorization, encryption, rate limits, and audit events.
- Persist durable state before acknowledging completion.
- Ensure provider failures return an explicit failure state, never a fabricated success or generic assistant answer presented as successful inference.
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
2. DW authenticates and accepts the request.
3. The configured DW inference engine actually runs (evidence includes provider identity and a successful inference result, without exposing credentials).
4. DW uses the intended conversation context and memory behavior.
5. The runtime returns a meaningful model-generated response to the same client request.
6. The message and response are durably recorded and recoverable.
7. Retrying the same idempotency key does not duplicate the conversation turn.
8. Provider timeout/failure is reported honestly and can be retried safely.
9. No GitHub Actions scheduled Runner execution is required for the direct exchange.
10. Existing security and authorization tests remain passing.

Only after these checks pass should a separate, explicit cutover decision retire the Runner from the primary path. The Runner may remain as a manual recovery/maintenance tool if it is still useful.

## Exit criteria

This work is complete only when direct client-to-DW-to-inference-to-client communication is demonstrated by end-to-end acceptance evidence. A healthy host, a successful deployment, a queued message, a processed flag, or a CI-green result alone does not satisfy the objective.