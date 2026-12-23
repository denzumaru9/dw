# Phase 0 — Terminal Round-trip Audit

**Status:** Phase 0 continuation is **IN PROGRESS**. The current branch has real loopback Codespaces HTTP runtime evidence and isolated D1/Worker contract/integration evidence. Owner-device acceptance remains pending.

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
    H->>R: Best-effort workflow_dispatch
    R->>G: POST /v1/terminal/runner/claim (signed)
    G->>D: Atomically claim pending message
    G-->>R: Claimed message
    R->>G: GET /v1/terminal/history?after=N&limit=50 (paged)
    G-->>R: Bounded history pages
    R->>C: Rehydrate isolated runtime mailbox
    C-->>R: Reply
    R->>G: POST /v1/terminal/runner/reply (signed)
    G->>D: Persist reply and mark source processed
    G->>H: Cursor-only reply notification
    H-->>A: WebSocket cursor hint
    A->>G: GET /v1/terminal/history?after=N&limit=50 (paged)
    G-->>A: Authenticated reply
```

## API contract

| Endpoint | Method | Contract |
|---|---|---|
| `/v1/terminal/messages` | POST | Authenticated owner message; stable client message ID; returns 202 |
| `/v1/terminal/runner/claim` | POST | Authenticated runner claim; batch limit 1–10 |
| `/v1/terminal/history?after=N&limit=L` | GET | Authenticated history; integer cursor >= 0; page limit 1–50 |
| `/v1/terminal/runner/reply` | POST | Authenticated runner reply for a claimed source message |
| `/v1/terminal/stream` | GET | Authenticated server-push WebSocket; cursor hints only |

## Root cause

The hosted runner claimed messages, then requested history using `limit=100`, while the Worker rejects limits above 50. Rehydration happens before the message-processing loop, so HTTP 400 `invalid_query` prevents reply generation and persistence. This is a deterministic source-level failure path, not proof that it was the only cause of every observed no-reply incident.

## PR #39 correction

Current branch: `phase/0-runtime-roundtrip-continuation`. The exact current head and local evidence are recorded below.

- Runner requests pages of 50 and rehydrates up to 500 history rows using the returned cursor.
- Android history retrieval pages through up to 500 rows, bounded to ten pages.
- Conversation context reads a bounded 500-row local window and selects the newest configured turns rather than the first page.
- Runner regression covers two pages (50 + 1) and the reply sequence.
- Conversation regression covers a 120-message history and verifies the latest turns are selected.
- Worker tests cover the 50-row limit and D1-backed send → claim → reply → history, idempotency/conflicting content, expired-claim recovery, and cursor pagination.
- Runner diagnostics expose allowlisted metadata only; raw provider response bodies, message bodies, credentials, and exception text are not logged.
- Hosted responder uses an isolated ephemeral runtime directory, not the checked-out DW repository.

## CI evidence for exact head

- Android debug build: [run 51249343951](https://github.com/denzumaru9/dw/actions/runs/51249343951) — success.
- Memory Worker: [run 51249343964](https://github.com/denzumaru9/dw/actions/runs/51249343964) — success.
- Memory Service: [run 51249343989](https://github.com/denzumaru9/dw/actions/runs/51249343989) — success.
- Standalone Autonomous Engineering: [run 51249344025](https://github.com/denzumaru9/dw/actions/runs/51249344025) — validation success; autonomous job skipped by workflow design.

## Current continuation evidence

- Code/test commit `85162264f3402d89558d0b33cb575d75c99dab3b` hardens reply conflict atomicity, runner reply correlation, and safe terminal diagnostics.
- Local Codespaces validation: 19 Python terminal tests passed; 18 Gateway D1/Worker tests passed; Gateway TypeScript typecheck passed.
- The Gateway D1 test executes signed Worker requests against an isolated D1 runtime and proves send, claim, reply, history, duplicate idempotency, conflicting-content rejection, and stale-claim recovery.
- No live terminal runner workflow was dispatched or enabled, no production/D1 write occurred, no Android device was used, and no deployment or secret change occurred.

## GitHub state re-verification — 2026-12-23

- A prior GitHub state verification used head `6b42ec94d13ecf645fe3675e382103f0b1a9a12c`; it was not a runtime or test result for the later code/test commit.
- The exact current head has no GitHub Actions `push` workflow runs. This branch has no pull request, so the pull-request validation workflows have not run on this head.
- Four unrelated/open PRs remain in the repository (#58–#61). In keeping with the one-active-PR rule and prior instruction not to create another PR before resolving the existing work, no new PR was opened.
- GitHub Actions API currently reports DW Terminal Runner as `disabled_manually`. Its YAML still contains the five-minute schedule, but the workflow is disabled; it was not enabled or dispatched.
- The previous local Python/Gateway test counts are reported by the Copilot Codespaces session, not independently reproduced through GitHub Actions on this exact head.
- GitHub checks establish branch/ref and workflow configuration state only. The real loopback runtime proof below is a separate Codespaces process/HTTP result.

## Real Codespaces loopback runtime evidence

- Exact code/test commit: `00f28f9e8db5a2d604dc564ed07e0edebd72f10b`.
- Environment: Python `3.14.2`, loopback-only HTTP server started by `python -m dw_engine.terminal serve`, isolated temporary `HOME`, root, and SQLite database.
- Runtime command: `python -m unittest tests.test_terminal.TerminalHttpRuntimeIntegrationTests.test_codespaces_http_runtime_round_trip_and_reconnect` passed.
- A separate inline Python HTTP harness invoked the same CLI server and performed real `urllib` requests over loopback.
- Send request ID prefix `e04fd6ad…`, duplicate request ID prefix `dd286295…`, and conflict request ID prefix `15528211…`; full UUIDs are intentionally omitted.
- Source message ID `1`, client message ID `codespaces-evidence-1`, correlation ID `reply:1`, reply ID `4`.
- HTTP results: send `202`, duplicate send `202`, conflicting same-ID request `400 invalid_request`, history `200`, reconnect history `200`.
- Source status became `processed`; reply status became `delivered`; duplicate request reused source ID; exactly one reply existed.
- Reconnect page after source ID returned reply ID `4` and `next_cursor=4`.
- Runtime unavailable and responder failure tests persist safe type-only diagnostics; timeout tests prove the responder deadline aborts without leaking exception text.
- This is a local loopback runtime proof, not live production operation, live model inference, or Android device acceptance.

## Acceptance still required

1. Owner-device acceptance: send one permitted test message and observe the actual reply in Android history with matching source/reply correlation.
2. Live production operation remains outside scope; no deployment or production D1 write is authorized.

No auth/authz, secrets, D1 schema, production configuration, deployment, paid service, or ENCEP changes are included. CI success alone does not establish end-to-end operational readiness. Do not merge until Operationally Ready is independently demonstrated and every readiness gate is fulfilled.

## Updated execution boundary — 2026-12-23

The current owner-directed order is GitHub/Codespaces runtime proof first and Android/device acceptance last. The device acceptance item listed above remains pending and is deferred to the single consolidated final integration campaign; it is not a reason to ask for interim APK installation or GGUF import now. Phase 0 work before that campaign uses approved non-device evidence and must not dispatch/enable the scheduled Terminal Runner without separate approval. CI evidence remains CI evidence only; it does not prove a live runner, live model inference, or Android round-trip.

Runner status verified: read-only GitHub API on 2026-12-23 returned workflow state `disabled_manually`. The YAML retains a five-minute schedule, but the GitHub Actions workflow is disabled. Do not enable or dispatch it without separate owner approval. Scheduled mailbox processing is unavailable while disabled.
