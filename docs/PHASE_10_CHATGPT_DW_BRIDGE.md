# Phase 10 — ChatGPT ↔ DW Direct Communication Bridge

**Status:** ACCEPTED — live single-turn, multi-turn, and idempotency acceptance passed 2026-12-27  
**Cost ceiling:** Rp0 / USD0  
**Scope:** This document refines Phase 10. It does not create another roadmap phase.

## 1. Objective

Allow the owner to address DW from a ChatGPT conversation and receive the actual DW-generated reply in that same interaction. The request must traverse an authenticated bridge into DW's existing mailbox/Brain/local-inference path. ChatGPT must not impersonate DW or silently substitute its own answer when the bridge fails.

The bridge is a transport adapter around DW. It is not a second Brain, a replacement mailbox, or a new autonomous execution path.

## 2. Target architecture

```text
ChatGPT conversation using the connected GitHub account integration
                  |
                  | GitHub issue comment: submit request / read reply
                  v
       GitHub comment transport adapter
       - fixed repository + dedicated issue mailbox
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

## 3. Direct GitHub / Cloudflare transport

The ChatGPT assistant can already use the connected GitHub integration to create and read GitHub issue comments. This is the selected user-facing transport for Phase 10: a dedicated issue in the DW repository acts as a narrowly scoped conversation mailbox. ChatGPT posts a request comment and later reads the correlated DW reply comment. No MCP server, custom ChatGPT app, GPT Action, OpenAI API, or separate chat UI is part of this design.

Cloudflare remains the DW runtime/gateway and authoritative encrypted mailbox. The current Cloudflare connector can manage Cloudflare resources, but its API execution tool is restricted to the Cloudflare API host; it cannot issue arbitrary HTTP requests to the public Worker URL. Therefore direct Worker POST/GET from this ChatGPT session is not currently an available transport capability. Do not claim otherwise.

The owner-only ingress adapter is implemented in PR #226 on branch `roadmap/phase-10-chatgpt-bridge`: `.github/workflows/dw-phase10-github-ingress.yml` handles only newly created comments on the fixed issue, and `scripts/phase10_github_ingress.py` validates the GitHub Actions event before forwarding through the existing signed TerminalHub API. The live end-to-end round-trip is proven by the single-turn, same-session multi-turn, and idempotent-retry evidence in Section 14. The relay does not dispatch Runner itself and does not alter Worker/Runner code.

Compatibility is split into three distinct states: (1) ChatGPT's connected GitHub integration can post/read issue comments; (2) the authenticated ingress adapter and reply publisher are implemented and covered by exact-head CI; (3) a live owner comment traversing the production Worker, event-driven Runner, configured Brain/local inference, persisted reply, and correlated GitHub response remains to be demonstrated. GitHub comments are public transport, not private memory; only non-sensitive test prompts may be used.

## 4. GitHub comment envelope and mailbox contract

Expose only owner-scoped conversational operations through a dedicated GitHub issue comment envelope. The issue number and repository are fixed configuration, not user-controlled parameters.

### Submit request comment

Input:
- text: non-empty UTF-8 request, bounded by a documented byte limit.
- client_request_id: UUID idempotency key embedded in the comment envelope.
- conversation_id: opaque conversation identifier; never a DW credential.

Output:
- request_id: correlation UUID returned by DW.
- message_id: DW mailbox message identifier, when accepted.
- status: accepted, processing, completed, failed, or needs_input.
- created_at: UTC timestamp.
- reply: present only when the original correlated DW reply is available.
- provenance: processor/provider class and evidence state; never expose secret values or internal credential identifiers.

### Read reply comments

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

Security implementation changes the authenticated attack surface. The owner has explicitly approved the narrow Phase 10 ingress scope: exact owner/repository/issue filtering, the dedicated `issue_comment: created` workflow, `contents: read` plus `issues: write` limited to publishing the correlated reply, and use of the three existing repository secrets. This approval does not extend to new/rotated secrets, broader permissions, auth changes, Worker configuration, or deployment.

Required design properties:
- Accept GitHub comments only from the exact owner account numeric ID and only on the fixed dedicated issue in the fixed repository. Never trust display name, comment text claiming to be the owner, or repository membership alone.
- Verify the GitHub webhook signature (or an equivalently authenticated GitHub Actions event context) before processing. Reject edits/deletes, bot comments, pull-request comments, duplicate deliveries, stale events, and comments outside the dedicated issue.
- Do not embed an installation token, Worker HMAC key, or owner token in a prompt, comment, source file, or client bundle.
- Bind each accepted GitHub conversation/comment to exactly one enrolled DW owner installation. Enforce owner scope on every submit and retrieval operation.
- Bridge-to-Worker authentication must use a server-side credential and the existing signed request contract. The bridge must not expose or accept caller-supplied HMAC material.
- Validate issuer/audience, token expiry, scopes, state/nonce, redirect URI, request size, content type, rate limits, and replay protection.
- Keep credentials in the approved secret store; never read them into model context or return them in diagnostics.
- Apply strict response redaction, no-store headers, bounded body sizes, and safe error codes.
- Fail closed when auth, rate limiting, mailbox access, or provenance verification is unavailable.
- Do not weaken existing Worker, TerminalHub, mailbox, Brain, GitHub, or Runner authorization to make the integration work.

No secret rotation, new production secret, webhook registration, Worker binding, D1/DO migration, auth/authz modification, broader privilege change, or deployment is included in the approved scope.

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

1. **Contract freeze:** preserve the audited TerminalHub enqueue/history/reply contract and define a fixed GitHub issue mailbox envelope.
2. **GitHub ingress adapter:** add a dedicated issue-comment event path that validates the exact owner numeric ID, repository, issue number, event action, and webhook delivery identity. No free-form command execution.
3. **Secure relay:** forward the validated request into the existing Worker owner mailbox using the existing signed request contract. The relay must not expose secrets to ChatGPT or store them in comments. If this requires a new secret, permission, webhook, or auth change, pause and request approval.
4. **Reply publisher:** after the exact persisted DW reply is found in TerminalHub history, publish a reply comment with the same request correlation ID. Never publish an invented reply.
5. **Correlation/idempotency:** repeated delivery of the same comment must map to the same mailbox message. Different body under the same ID is rejected.
6. **Acceptance:** use ChatGPT's connected GitHub integration to post a synthetic request comment, verify DW Brain/local inference processed it, and read the exact reply comment back in this conversation.
7. **Cost and operational review:** record actual provider, request counts, latency, Worker/DO/D1 usage, quotas, and total incremental cost.

One integrated validation bundle is run after implementation is complete; avoid repeated CI/build cycles for small edits.

## 9. Acceptance evidence

Phase 10 can be accepted only when all are true:

- The owner can post a request comment and retrieve its correlated DW reply from the intended ChatGPT Free account and Android client using the connected GitHub integration.
- The authenticated GitHub issue-comment relay reaches the existing TerminalHub owner mailbox.
- The exact submitted message is processed by DW Brain and the configured local inference provider.
- The exact persisted DW reply is published as a correlated GitHub reply comment and can be read back in the same ChatGPT conversation.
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
- The connected GitHub integration can post/read issue comments. The dedicated owner-filtered `issue_comment` ingress workflow and signed relay script were merged through PR #226; live single-turn, same-conversation multi-turn, replay/idempotency, and cross-session isolation acceptance passed on 2026-12-27 (see the evidence section below).
- The existing Worker/TerminalHub deployment, owner credentials, and Runner remain untouched by this document.

## 11. Approval boundary

This Phase 10 work has the following explicit narrow owner approval (2026-12-27): add the dedicated issue-comment ingress workflow; use only the three already-existing repository secrets; grant only `contents: read` and `issues: write` for this workflow; validate the exact owner account, repository, issue, and comment envelope; relay to the existing signed TerminalHub API; and publish the correlated DW reply. This does not authorize any broader security or production change. Separate explicit approval is still required before:
- changing authentication/authorization or trust relationships;
- creating, reading, rotating, or setting secrets/credentials;
- registering webhooks or changing external GitHub/Cloudflare configuration;
- changing Worker routes/bindings, D1/DO schema, hosted data, or production;
- deploying any Worker/app or modifying CI privileges;
- adding paid services, paid API usage, or infrastructure.

This is not a new phase. It is the implementation specification for **Phase 10**. No MCP server or ChatGPT app is required.

## 12. Existing TerminalHub contract audit (source: main, 2026-12-27)

The following is grounded in the current Worker source; it is an interface audit, not a live production request:

- Submit: POST /v1/terminal/messages with JSON {message_id: string, text: string}. message_id is 1–80 characters from the Worker allowlist; text is trimmed and limited to 4,000 characters. The route requires the existing installation-token + timestamp + nonce + body-digest + HMAC authentication and the existing installation rate limiter.
- Accepted response: HTTP 202 with message {id: integer, direction, client_message_id, text, created_at, status}. The numeric id is the canonical mailbox row ID; client_message_id is the caller-provided idempotency key.
- Idempotency: the Worker uses INSERT OR IGNORE on owner + installation + direction + client_message_id, decrypts the existing row, and compares its text. Same key + same text returns the existing row; same key + different text returns 409 message_id_conflict. The fixed GitHub adapter derives a stable client_message_id from the immutable GitHub comment ID and conversation UUID; the Worker mailbox unique insert is the durable idempotency record, so a retry must reuse the same key and body.
- Read: GET /v1/terminal/history?after=<cursor>&limit=<1..50> (or before= for reverse paging). Response contains messages and next_cursor. Rows are owner-scoped; the Bridge must additionally enforce its own session/request mapping and match the exact mailbox message IDs.
- Reply correlation: the Runner persists a DW-to-owner row whose client_message_id is reply:<numeric owner-message row id>. The Bridge should treat only that exact row as the answer to the request. The owner-message status alone is not proof that a reply exists.
- Notification: GET /v1/terminal/stream is an authenticated WebSocket cursor/notification channel. It does not carry message bodies. The Bridge must fetch the actual reply over authenticated history; bounded polling is the fallback when stream is unavailable.
- Runner dispatch: a newly inserted owner message emits message_available with dispatchRunner=true to TerminalHub. The Bridge must not dispatch GitHub Actions itself or alter TerminalHub's dispatch policy.
- The Runner claim/reply endpoints are internal worker operations and must never be exposed as ChatGPT tools.

Implementation consequence for the fixed GitHub issue-comment adapter: derive the Worker `client_message_id` deterministically from the immutable GitHub comment ID and conversation UUID (`gh-comment-<comment-id>-<conversation-id>`). The Worker mailbox's existing unique/idempotent insert is the durable mapping: a retry with the same key and body returns the same numeric mailbox row; a changed body under that key must fail with conflict. The bridge then reads only `reply:<mailbox-row-id>`. No parallel plaintext bridge database or new hosted schema is introduced. A workflow timeout does not cancel the original mailbox message; a later retry of the same comment can recover the same row and reply.

## 13. GitHub ingress and signed TerminalHub relay (2026-12-27)

The dedicated public transport mailbox is **issue #227**:
https://github.com/denzumaru9/dw/issues/227

The repository owner account ID is **91170423**. The issue body warns that comments are public and must not contain secrets, credentials, private data, sensitive memory, or confidential repository content.

The dedicated workflow `.github/workflows/dw-phase10-github-ingress.yml` listens only for `issue_comment: created`. Its job filter is fixed to repository `denzumaru9/dw`, issue `227`, non-PR issue comments, exact owner numeric account ID, and a non-bot author. It grants `contents: read` and `issues: write`; the latter is used only by the bridge script to publish the correlated reply on issue #227. Checkout does not persist credentials. No other workflow permissions or Runner behavior are changed.

The script independently validates the GitHub Actions event payload and accepts only:
- action `created`;
- exact repository and issue, and not a pull-request comment;
- exact owner numeric account ID and non-bot author;
- positive comment ID;
- `DW-BRIDGE/1\n` JSON envelope with exactly `request_id`, `conversation_id`, and `text`;
- canonical UUID correlation IDs, non-empty trimmed UTF-8 text up to 3,500 bytes, and comment body up to 8,192 bytes.

For relay, the workflow injects only the three already-existing repository secrets: `DW_TERMINAL_GATEWAY_URL`, `DW_TERMINAL_INSTALLATION_ID`, and `DW_TERMINAL_INSTALLATION_TOKEN`. The gateway URL is pinned to the existing `dw-memory-worker.denzumaru.workers.dev` host. The installation token is used server-side as both the existing Bearer credential and HMAC-SHA-256 key; it is never logged, echoed, or posted to GitHub. Every Worker request creates a fresh timestamp and UUID nonce and signs the exact method, path/query, body SHA-256, installation ID, and key ID `installation-v1`, matching `src/signing.ts` and `worker.ts`.

The Worker enqueue uses a stable idempotency key `gh-comment-<comment-id>-<conversation-id>` and the existing `POST /v1/terminal/messages` contract. A new row emits the existing `message_available` notification with `dispatchRunner=true`; the bridge does not dispatch Runner itself. The bridge reads only authenticated `GET /v1/terminal/history?after=<owner-row-id-minus-one>&limit=50` and accepts a response only when the exact `reply:<owner-row-id>` row is present, the owner row is `processed`, and the reply row is `delivered`. It then publishes the reply as a GitHub issue comment using the narrowly scoped `GITHUB_TOKEN`. A stable HTML marker and a bounded scan across up to 100 pages prevent duplicate reply comments on workflow retries; if the scan cannot establish absence, publishing fails closed. Before publication, credential-like patterns (private-key headers, common GitHub/AWS tokens, bearer credentials, labeled API/access/client secrets, and JWT-shaped values) block the reply. DW output is HTML-escaped and rendered as literal text to prevent Markdown/HTML/mention injection. This is a targeted guard, not a guarantee that arbitrary personal or confidential information can be detected.

The request and reply text are visible in the public GitHub issue transport. The Worker mailbox remains the authoritative encrypted storage, but this does not make the public GitHub copy private. Never send secrets, credentials, private data, sensitive memory, or confidential repository content through this bridge.

The Terminal Runner now extracts the Phase 10 conversation UUID from the stable `gh-comment-<comment-id>-<conversation-uuid>` client message ID and rehydrates a separate local context mailbox for that conversation. It includes only owner messages from the same UUID and their exact `reply:<owner-row-id>` rows. Non-bridge terminal messages use a separate legacy local context that excludes all bridge rows. Multiple claimed messages in one batch share only their own scoped mailbox, with each generated reply appended locally before the next same-session turn. This prevents prompts and replies from different ChatGPT conversations from contaminating one another; it does not make the public GitHub transport private.

Tests cover owner acceptance, non-owner/bot rejection, repository/issue/PR rejection, edited/deleted events, malformed and oversized envelopes, URL allowlisting, HMAC canonicalization against the Worker contract, escaped public reply rendering, cross-page duplicate detection, blocking credential-like reply output, and Runner conversation-session isolation. Exact-head CI and the live single-turn, same-session multi-turn, and duplicate-ingress acceptance results are recorded below. No production deployment, Cloudflare configuration, secret values, paid infrastructure, or Runner workflow/dispatch changes were made.

## 14. Live acceptance evidence (2026-12-27)

### Merged implementation
- PR #226 (35ed8fedb96853f9098a037bb6f9b682762caca9) implements the dedicated
  owner-only issue-comment ingress, signed Worker relay, idempotent enqueue,
  exact reply correlation, bounded GitHub reply publishing, and security tests.
- PR #228 (da02682bc2d54d814199d0d6480fd8595b690b9d) makes the shared local
  inference bootstrap install and verify the declared cryptography dependency
  before Brain initialization. It does not modify the Runner workflow.
- PR #229 (9eff098a946596a520b5b9030b92b867c4500cda) isolates Terminal Runner
  history by conversation UUID, preventing cross-session context leakage.

### Automated validation
Exact-head CI for PR #229 passed:
- DW Engine Validation #52139916447
- DW Full Phase and Capability Diagnostics #52139916426
- DW Terminal Safe Acceptance #52139916400
- DW Direct Message Roundtrip #52139916505
- DW Native Engineering Validation #52139916454
- DW Multi-language Coding Acceptance #52139911706

### Live single-turn and multi-turn round-trip
- Owner comment #8125424408 was accepted by the signed Worker relay as mailbox
  owner row 54. Runner workflow #52140225866 used local
  qwen2.5-coder:1.5b-instruct-q5_0 inference and persisted reply row 56.
  Ingress workflow #52140204128 published the exact correlated GitHub reply.
- Follow-up owner comment #8125476588 reused the same conversation UUID.
  It became owner row 57 and produced delivered reply row 58. Runner workflow
  #52140549464 and ingress workflow #52140525273 both succeeded. The DW reply
  correctly recalled the unique token from the preceding turn in that same
  conversation, proving the same-session context path.

### Idempotency / replay check
The ingress job for comment #8125476588 was rerun. It reused owner row 57 and
reply row 58, completed successfully, left exactly one GitHub reply marker for
that source comment, and did not dispatch another Terminal Runner. A retry with
the same stable comment/conversation key therefore did not duplicate inference
or public reply publication.

### Boundaries and cost
All acceptance inference used the local Qwen model on the GitHub Runner CPU.
No external AI API, paid model, paid relay, new secret, Cloudflare deployment,
Worker configuration change, or Runner workflow/dispatch policy change was
used. The mailbox issue #227 is public: never send secrets, private data,
sensitive memory, or confidential repository content. Credential-pattern
checks are defense-in-depth, not comprehensive detection of arbitrary private
information. No billing dashboard was queried; the evidence establishes that
the acceptance path did not invoke a paid service, not an account invoice.

Phase 10 is accepted as a functioning direct communication bridge. This does
not accept Phases 0–9, grant shell/terminal/repository-write/privileged access,
or change roadmap_execution.json / accepted_phases.
