# Phase 0 — Terminal Round-trip Audit

**Status:** Root cause identified; source fix and regression coverage are on the phase branch. CI passed for PR head `4de2898f5ed3d11f514af650b873afe2e2618b6b`; independent review and owner-device acceptance are pending.

## Intended message path

```mermaid
sequenceDiagram
    participant A as Android DW Terminal
    participant G as DW Gateway Worker
    participant D as D1 Mailbox
    participant H as Terminal Hub
    participant R as GitHub Actions Runner
    participant C as Local Conversation Runtime

    A->>G: POST /v1/terminal/messages (signed, stable message_id)
    G->>D: Encrypt and persist owner message
    G-->>A: 202 Accepted + message ID
    G->>H: Cursor-only message_available notification
    H-->>A: WebSocket cursor hint
    H->>R: Best-effort workflow_dispatch
    R->>G: POST /v1/terminal/runner/claim (signed)
    G->>D: Atomically claim pending message
    G-->>R: Claimed message
    R->>G: GET /v1/terminal/history?after=0&limit=50
    G-->>R: Bounded conversation history
    R->>C: Rehydrate history and process claimed message
    C-->>R: Reply
    R->>G: POST /v1/terminal/runner/reply (signed)
    G->>D: Persist reply and mark source processed
    G->>H: Cursor-only reply_available notification
    H-->>A: WebSocket cursor hint
    A->>G: GET /v1/terminal/history?after=N&limit=50
    G-->>A: Authenticated reply
```

## API contract observed on main

| Endpoint | Method | Contract |
|---|---|---|
| `/v1/terminal/messages` | POST | Authenticated owner message; stable client message ID; returns 202 |
| `/v1/terminal/runner/claim` | POST | Authenticated runner claim; batch limit 1–10 |
| `/v1/terminal/history?after=N&limit=L` | GET | Authenticated history; integer cursor >= 0; page limit 1–50 |
| `/v1/terminal/runner/reply` | POST | Authenticated runner reply for a claimed source message |
| `/v1/terminal/stream` | GET | Authenticated server-push WebSocket; cursor hints only |

The Android client requests history with a page limit of 50, which is accepted by the Worker.

## Root cause found

The hosted runner claimed messages, then attempted to rehydrate conversation history using `limit=100`. The Worker route rejects history limits above 50 with HTTP 400 `invalid_query`. Because history rehydration occurs before the runner's message-processing loop, this contract mismatch stops the runner before it generates or persists any reply. This is a deterministic source-level explanation for the no-reply path; it is not yet proof that this was the only cause of any production incident.

## Change on this branch

- Change the runner history request from `limit=100` to `limit=50`.
- Add a runner regression test proving it uses the gateway-supported limit and posts the generated reply.
- Add a Worker route regression test proving `limit=100` is rejected.
- Add a D1-backed integration test for send → claim → reply → history, including duplicate send/reply idempotency and conflicting-content rejection.
- No auth, authorization, secret, deployment, D1 schema, or production configuration changes.

## Acceptance still required

1. CI passes for the exact phase PR head, including Python and Worker gateway tests.
2. Independent review confirms complete changed-path coverage and no contract/security regression.
3. A permitted owner-device acceptance message is sent and one actual reply is observed in Android history with matching source/reply correlation.
4. Duplicate retry, reconnect/history fallback, and failure diagnostics are evidenced without exposing secrets or message bodies.
5. Operational observations are recorded against the exact commit. No production deployment or configuration change is included in this source-only change.

Until those checks are evidenced, Phase 0 remains **IN PROGRESS** and receives no final score.
