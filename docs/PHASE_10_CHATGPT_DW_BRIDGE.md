# Phase 10 — ChatGPT ↔ DW Direct Communication Bridge

**Status:** DESIGN BASELINE / IMPLEMENTATION NOT YET OPERATIONALLY ENABLED  
**Cost ceiling:** Rp0 / USD0  
**Scope:** This document refines Phase 10. It does not create another roadmap phase.

## 1. Objective

Allow the owner to address DW from a ChatGPT conversation and receive the actual DW-generated reply in that same interaction. The request must traverse an authenticated bridge into DW's existing mailbox/Brain/local-inference path. ChatGPT must not impersonate DW or silently substitute its own answer when the bridge fails.

The bridge is a transport adapter around DW. It is not a second Brain, a replacement mailbox, or a new autonomous execution path.

## 2. Target architecture

```text
ChatGPT conversation / approved ChatGPT app surface
                  |
                  | tool call: submit_task / get_task
                  v
       DW Chat Communication Bridge
       - protocol adapter (MCP-compatible boundary)
       - owner/session binding
       - request correlation + idempotency
       - bounded wait / status retrieval
       - response redaction and size limits
                  |
                  | authenticated, owner-scoped request
                  v
       Existing DW Cloudflare Worker / TerminalHub
       - existing owner authentication
       - existing mailbox and event-driven dispatch
       - existing rate limits and audit rules
                  |
                  v
       DW Brain -> local inference provider -> persisted DW reply
                  |
                  v
       Bridge retrieves the correlated reply
                  |
                  v
       ChatGPT displays the original DW reply + provenance
```

The Bridge must call the existing TerminalHub/mailbox contract. It must not call the Brain internals directly, create a parallel queue, dispatch GitHub Actions itself, or bypass TerminalHub's authenticated owner-event dispatch.

## 3. ChatGPT-side compatibility gate

A bridge endpoint alone does not make an ordinary ChatGPT conversation capable of calling it. The ChatGPT-side tool/app surface is a separate dependency and must be verified on the owner's actual account and client.

- Preferred integration shape: a reviewed ChatGPT app backed by a remote MCP-compatible server, if that app can be published and is actually callable by the owner's ChatGPT Free account on the intended Android client.
- Do not assume custom MCP configuration, GPT Actions, app-directory publication, mobile support, or streaming is available. Verify the exact capability in the live account/client before claiming compatibility.
- If the app surface is unavailable, the bridge service may be contract-tested, but Phase 10's ChatGPT round-trip remains **BLOCKED / NOT PROVEN**. Do not substitute a paid OpenAI API, a paid relay, a plan upgrade, or a separate chat UI and call it ChatGPT integration.
- The transport boundary should remain protocol-neutral enough to adopt another officially supported ChatGPT tool surface without changing the DW mailbox contract.

## 4. Minimal tool contract

Expose only owner-scoped conversational operations. Names below are logical contract names; final MCP schema and route names must be fixed in implementation review.

### submit_task

Input:
- text: non-empty UTF-8 request, bounded by a documented byte limit.
- client_request_id: client-generated UUID/idempotency key.
- session_id: opaque bridge session identifier; never a DW credential.

Output:
- request_id: bridge correlation UUID.
- message_id: DW mailbox message identifier, when accepted.
- status: accepted, processing, completed, failed, or needs_input.
- created_at: UTC timestamp.
- reply: present only when the original correlated DW reply is available.
- provenance: processor/provider class and evidence state; never expose secret values or internal credential identifiers.

### get_task

Input:
- request_id: UUID returned by submit_task.

Output:
- Same status and correlation fields; reply is returned only after the matching DW message is persisted as completed.
- Unknown, expired, unauthorized, or cross-session identifiers must fail closed without disclosing whether another owner's request exists.

### Semantics

- Repeating the same owner + session + client_request_id + request-body digest returns the original request state; a different body under the same idempotency key is a conflict.
- The bridge persists a mapping between bridge request, DW message, session, and owner scope. It does not persist raw credentials.
- A successful enqueue is **not** a completed answer. Only the persisted DW reply correlated to the submitted message may produce completed.
- Polling, if required, is bounded by a maximum duration and interval. Return processing when the bound expires; do not claim a live stream.
- A timeout does not cancel or duplicate the DW mailbox message. A later get_task may retrieve its eventual reply.
- Retry is safe only through the same idempotency key. Never create a second mailbox message to hide an uncertain first result.
- Preserve explicit DW states such as needs_input and failed; do not turn them into fabricated assistant answers.

## 5. Authentication and trust boundaries

Security implementation is a separate approval gate because it changes the authenticated attack surface.

Required design properties:
- Use a supported authorization flow for the ChatGPT app surface (prefer OAuth 2.1 authorization-code flow with PKCE if supported by the platform); do not embed an installation token, Worker HMAC key, or owner token in a prompt, tool schema, source file, transcript, or client bundle.
- Bind each ChatGPT principal/session to exactly one enrolled DW owner installation. Enforce owner scope on every submit and retrieval operation.
- Bridge-to-Worker authentication must use a server-side credential and the existing signed request contract. The bridge must not expose or accept caller-supplied HMAC material.
- Validate issuer/audience, token expiry, scopes, state/nonce, redirect URI, request size, content type, rate limits, and replay protection.
- Keep credentials in the approved secret store; never read them into model context or return them in diagnostics.
- Apply strict response redaction, no-store headers, bounded body sizes, and safe error codes.
- Fail closed when auth, rate limiting, mailbox access, or provenance verification is unavailable.
- Do not weaken existing Worker, TerminalHub, mailbox, Brain, GitHub, or Runner authorization to make the integration work.

No secret rotation, new production secret, OAuth client registration, Worker binding, D1/DO migration, auth/authz modification, privilege change, or deployment is authorized by this design document.

## 6. Runner and execution invariants

- Keep Terminal Runner active and event-driven on authenticated owner mailbox events.
- Do not change the existing 10-second cooldown, three-message claim limit, workflow trigger, schedule, polling behavior, or dispatch implementation.
- Bridge requests enter through the existing authenticated owner mailbox path. The bridge does not dispatch workflows directly.
- No shell/terminal execution tool is exposed through ChatGPT. The only initial capability is sending a DW conversational request and retrieving its correlated response.
- Any future capability to read files, modify repositories, run commands, or perform privileged operations requires its own explicit authorization and policy design.

## 7. Failure model and user-visible behavior

| Condition | Required result |
|---|---|
| Authentication unavailable/invalid | unauthorized or service_unavailable; no enqueue |
| Mailbox unavailable | failed / service_unavailable; no false acceptance |
| Accepted but not yet claimed | accepted or processing |
| Brain/local model unavailable | DW's actual failure state; no canned fallback |
| Reply not yet persisted | processing; no invented response |
| Duplicate idempotency key, same body | Return original request |
| Duplicate idempotency key, different body | conflict |
| Poll deadline reached | Return processing with correlation ID |
| Reply belongs to another message/session | Reject and emit redacted security evidence |
| Invalid/oversized upstream response | Safe upstream_error; discard body |

The ChatGPT surface must label the source as DW and include request/message correlation. If the DW reply is unavailable, show the honest status rather than answering as if DW had responded.

## 8. Implementation sequence inside Phase 10

1. **Contract freeze:** confirm the existing TerminalHub enqueue/history/reply semantics and record the exact source paths and schemas.
2. **Bridge core:** implement pure request validation, session/request correlation, idempotency, bounded status transitions, and safe response mapping. No external calls or secrets in unit tests.
3. **Protocol adapter:** expose only submit_task and get_task through the selected MCP-compatible app transport; keep transport code separate from DW mailbox logic.
4. **Security integration:** after explicit approval, implement the supported OAuth/client registration and server-side bridge credential path. Add threat-focused tests before any deployment.
5. **Runtime integration:** after explicit deployment/secret approval, connect to the existing Worker/TerminalHub owner mailbox API. Do not change Runner behavior.
6. **ChatGPT availability proof:** install/publish/connect only through a genuinely available, zero-cost ChatGPT surface; prove it can invoke both tools from the owner's Free account and intended Android client.
7. **End-to-end acceptance:** submit a synthetic marker, verify the exact mailbox message, Brain/local inference evidence, persisted reply, and original response returned to the same ChatGPT conversation. Repeat for multi-turn and failure cases.
8. **Cost and operational review:** record actual provider, request counts, latency, Worker/DO/D1 usage, quotas, and total incremental cost.

One integrated validation bundle is run after implementation is complete; avoid repeated CI/build cycles for small edits.

## 9. Acceptance evidence

Phase 10 can be accepted only when all are true:

- The owner can invoke DW from the intended ChatGPT Free account and intended Android client.
- The ChatGPT app/tool call reaches the real Bridge and existing authenticated DW mailbox.
- The exact submitted message is processed by DW Brain and the configured local inference provider.
- The exact persisted DW reply is returned to the same ChatGPT request/session.
- Correlation and idempotency tests prove no duplicate message on retry.
- Multi-turn, timeout, unavailable, malformed response, unauthorized, and cross-session tests pass.
- Evidence proves no mock/canned reply and no paid OpenAI API/relay.
- Actual incremental cost is Rp0/USD0.
- No secret appears in repository, logs, prompts, transcripts, tool output, or evidence artifacts.
- Runner behavior and all protected operational boundaries remain unchanged.

Until then, report separate states: design, implementation, ChatGPT surface availability, runtime round-trip, and cost. A green CI run proves only the tests that ran; it does not prove ChatGPT availability or live DW operation.

## 10. Current known constraints

- Existing memory Worker code is not automatically a ChatGPT bridge. Its routes and auth contract must be audited independently from the TerminalHub mailbox API.
- Existing TerminalHub WebSocket events are notifications/cursors; do not claim message-body streaming unless the authenticated reply retrieval path proves it.
- The current repository does not establish that a DW app is callable by ChatGPT Free on Android. This is a live-account compatibility gate, not a reason to build a paid fallback.
- The existing Worker/TerminalHub deployment, owner credentials, and Runner remain untouched by this document.

## 11. Approval boundary

This Phase 10 design work authorizes documentation and non-production, secret-free contract/unit tests only. Separate explicit approval is required before:
- changing authentication/authorization or trust relationships;
- creating, reading, rotating, or setting secrets/credentials;
- registering OAuth clients or changing external app configuration;
- changing Worker routes/bindings, D1/DO schema, hosted data, or production;
- deploying any Worker/app or modifying CI privileges;
- adding paid services, paid API usage, or infrastructure.

This is not a new phase. It is the implementation specification for **Phase 10**.

## 12. Existing TerminalHub contract audit (source: main, 2026-12-27)

The following is grounded in the current Worker source; it is an interface audit, not a live production request:

- Submit: POST /v1/terminal/messages with JSON {message_id: string, text: string}. message_id is 1–80 characters from the Worker allowlist; text is trimmed and limited to 4,000 characters. The route requires the existing installation-token + timestamp + nonce + body-digest + HMAC authentication and the existing installation rate limiter.
- Accepted response: HTTP 202 with message {id: integer, direction, client_message_id, text, created_at, status}. The numeric id is the canonical mailbox row ID; client_message_id is the caller-provided idempotency key.
- Idempotency: the Worker uses INSERT OR IGNORE on owner + installation + direction + client_message_id, decrypts the existing row, and compares its text. Same key + same text returns the existing row; same key + different text returns 409 message_id_conflict. The Bridge should derive a stable client_message_id from its own persisted request mapping and must not invent a new key on retry.
- Read: GET /v1/terminal/history?after=<cursor>&limit=<1..50> (or before= for reverse paging). Response contains messages and next_cursor. Rows are owner-scoped; the Bridge must additionally enforce its own session/request mapping and match the exact mailbox message IDs.
- Reply correlation: the Runner persists a DW-to-owner row whose client_message_id is reply:<numeric owner-message row id>. The Bridge should treat only that exact row as the answer to the request. The owner-message status alone is not proof that a reply exists.
- Notification: GET /v1/terminal/stream is an authenticated WebSocket cursor/notification channel. It does not carry message bodies. The Bridge must fetch the actual reply over authenticated history; bounded polling is the fallback when stream is unavailable.
- Runner dispatch: a newly inserted owner message emits message_available with dispatchRunner=true to TerminalHub. The Bridge must not dispatch GitHub Actions itself or alter TerminalHub's dispatch policy.
- The Runner claim/reply endpoints are internal worker operations and must never be exposed as ChatGPT tools.

Implementation consequence: the Bridge's request store must durably map (owner, session, client_request_id, request_digest) to (DW client_message_id, numeric mailbox message id). The bridge returns completed only after history contains the exact reply:<mailbox-id> row. It must reject a conflicting retry and retain the original mapping after timeout. Existing mailbox rows and hosted owner data are not modified by this audit.

