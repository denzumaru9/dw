# Phase 0 — Terminal Round-trip Audit

> **Current status (2026-12-30): COMPLETE / ACCEPTED by the repository owner.** The owner confirmed the 19/19 manual Phase 0 checklist and explicitly declared the phase complete. See [Phase 0 Manual Acceptance](PHASE_0_MANUAL_ACCEPTANCE_2026-12-30.md) and `roadmap_evidence.json`. The audit text below is retained as a historical snapshot; its earlier pending-acceptance and Runner-state statements are not the current status. This acceptance record does not claim final APK or physical Vivo Y16 acceptance.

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
    G->>D: Persist owner message
    G-->>A: 202 Accepted + message ID
    G->>H: Cursor-only notification
    H-->>A: WebSocket cursor hint
    H->>R: Best-effort notification (runner currently disabled)
    R->>G: POST /v1/terminal/runner/claim (signed)
    G->>D: Atomically claim pending message
    G-->>R: Claimed message
    R->>G: GET /v1/terminal/history?before=...&limit=50
    G-->>R: Latest bounded history pages, newest page first
    R->>C: Rehydrate latest 500 rows in chronological order
    C-->>R: Reply
    R->>G: POST /v1/terminal/runner/reply (signed)
    G->>D: Persist reply and mark source processed
    G->>H: Cursor-only reply notification
    H-->>A: WebSocket cursor hint
    A->>G: GET /v1/terminal/history?after=N&limit=50
    G-->>A: Authenticated history after the local cursor
```

## API contract

| Endpoint | Method | Contract |
|---|---|---|
| `/v1/terminal/messages` | POST | Authenticated owner message; stable client message ID; returns 202 |
| `/v1/terminal/runner/claim` | POST | Authenticated runner claim; batch limit 1–10 |
| `/v1/terminal/history?after=N&limit=L` | GET | Authenticated ascending history after cursor; limit 1–50 |
| `/v1/terminal/history?before=N&limit=L` | GET | Authenticated descending-page lookup before cursor; rows are returned ascending within each page; limit 1–50 |
| `/v1/terminal/runner/reply` | POST | Authenticated runner reply for a claimed source message |
| `/v1/terminal/stream` | GET | Authenticated server-push WebSocket; cursor hints only |

Exactly one of `after` or `before` is required. The `before` mode supports bounded retrieval of the newest history without scanning the entire mailbox. The runner requests up to ten 50-row pages, then replays the selected rows oldest-to-newest into its isolated local mailbox. Existing `after` pagination remains compatible for Android history polling.

## Corrected failure modes

1. The hosted runner previously requested history with `limit=100`, while the Worker accepts at most 50. That mismatch prevented rehydration before the message-processing loop. The runner now uses the gateway-supported page size of 50.
2. The runner previously started at `after=0` and stopped after 500 rows. That selected the oldest messages, not the newest, once the mailbox exceeded 500 rows. The current implementation uses reverse cursor pagination (`before`) and restores chronological order before replaying the latest bounded window.
3. Both cursor modes validate page ordering and cursor advancement. The runner fails closed on malformed rows, duplicate/out-of-order IDs, or a non-advancing cursor; it does not send a reply after a malformed history response.
4. The responder's hosted runtime uses an isolated ephemeral directory and does not point at the checked-out DW engine repository.

## Validation boundary

Automated regression coverage includes:
- Worker route validation for valid reverse cursors and rejection of ambiguous/invalid cursors.
- Runner pagination across multiple reverse pages, chronological replay of the newest rows, and rejection of non-advancing cursors.
- Existing contract tests for the 50-row page limit, reply idempotency, cursor pagination, and bounded local conversation context.

These tests are CI evidence only. They do not prove that the deployed Worker, D1 mailbox, GitHub runner, local model, or Android client completed a live request-response cycle.

## Acceptance still required

1. A permitted non-device runtime/request-response proof in the owner-controlled environment, with actual local inference identity and correlated source/reply IDs. The hosted runner must remain disabled unless the owner separately authorizes it.
2. Operational evidence for reconnect/history fallback, duplicate retry behavior, and actionable diagnostics using a safe, approved environment.
3. Final Android/device round-trip acceptance, deferred to the single consolidated final integration campaign.
4. Record observations against the exact tested commit and keep NOT RUN / BLOCKED / IN PROGRESS distinct from PASS.

No production deployment, Worker/D1 configuration change, secret access or rotation, runner activation, paid service, or ENCEP change is included. Independent review is not a mandatory Phase 0 merge gate; required CI, scope, security, and acceptance evidence remain mandatory for the specific PR.


## Superseding acceptance record — 2026-12-30

The historical acceptance gap described above was superseded by the owner's manual acceptance declaration on 2026-12-30. All 19 items in the Phase 0 manual checklist were owner-confirmed as passed:

- Login and connectivity: 4/4.
- Message communication: 5/5.
- Session and recovery: 4/4.
- Sidebar and presentation: 6/6.

Phase 0 is therefore recorded as `COMPLETE` in `roadmap_execution.json` and `accepted_phases=[0]`; the structured evidence and explicit limitations are recorded in `roadmap_evidence.json`. No claim is made here that the checklist was re-executed during this documentation update, or that final APK/Vivo Y16 device acceptance has passed.
