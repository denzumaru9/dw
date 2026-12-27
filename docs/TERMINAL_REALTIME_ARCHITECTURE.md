# DW Terminal near-real-time communication

## Status

Historical architecture note; current operational status is the event-driven TerminalHub mailbox path recorded in the 2026-12-27 audit. This document does not authorize Worker deployment, secret changes, D1 migration, or production changes.

## Message path

1. The native Android app opens `wss://<DW Worker origin>/v1/terminal/stream` using the existing installation-token HMAC contract.
2. The Worker applies the existing rate limit and installation authentication before routing the handshake to an owner-scoped SQLite Durable Object.
3. The Durable Object accepts a hibernatable WebSocket. It is a notification channel only; it never receives or sends message bodies.
4. Android sends owner messages over the existing authenticated HTTPS endpoint. The Worker encrypts and persists the message in the existing DW-only D1 mailbox.
5. For a newly inserted message, the Worker attempts a GitHub Actions `workflow_dispatch` using the optional `DW_TERMINAL_GITHUB_TOKEN` Worker secret. The dispatch is performed with `waitUntil`, after the durable mailbox insert. There is no scheduled runner or scheduled recovery polling path. If dispatch is unavailable, the mailbox message remains durable and waits for another authenticated owner event or an explicitly authorized existing trigger.
6. The existing bounded runner claims and processes the mailbox message. Its authenticated reply endpoint persists the encrypted reply and sends a cursor-only notification through the Durable Object.
7. Android receives the cursor hint and fetches the actual reply through the existing authenticated, owner-scoped HTTPS history endpoint.

## Security boundaries

- WebSocket handshake authentication is performed by the Worker before the Durable Object is reached.
- Owner credentials and HMAC headers are stripped before the internal WebSocket handoff.
- Durable Object identity is derived from the authenticated owner ID, not from client-supplied owner metadata.
- The WebSocket channel carries only `connected`, `message_available`, and `reply_available` metadata with a numeric history cursor. Message content remains encrypted at rest in D1 and is retrieved through the existing authenticated API.
- The WebSocket is server-push only; client payloads other than the small liveness ping are rejected.
- The GitHub token is optional at runtime. If it is absent or dispatch fails, the message remains in D1; no scheduled recovery path is configured.
- The GitHub token must be a fine-grained credential restricted to this repository with Actions: write permission. Store it only as the Cloudflare Worker secret `DW_TERMINAL_GITHUB_TOKEN`; never put it in Android, Git history, logs, or chat.
- Existing runner command allowlists and prohibition on shell execution / DW self-modification remain unchanged.

## Delivery and availability

- Near-real-time replies require the app to be active with a working WebSocket and a successful GitHub Actions dispatch.
- Android retains HTTP history polling as a fallback. A disconnected WebSocket does not block message history retrieval.
- GitHub Actions startup and queueing time are variable, so this is near-real-time best effort, not a hard latency guarantee.
- No background push notification is claimed. Android may suspend app networking when the app is backgrounded; the authenticated history fallback remains available while the app is active; no scheduled runner recovery is configured.
- The Durable Object uses SQLite storage and WebSocket Hibernation. It debounces workflow dispatch per owner to at most one attempt per ten seconds; a failed dispatch releases the cooldown for retry. Free-plan quotas apply; operations can fail when quotas are exhausted. The actual account billing/plan state is not asserted here.

## Activation gates

Before deployment, the owner must:
1. Create a repository-scoped fine-grained GitHub token with only Actions: write permission for `denzumaru9/dw`.
2. Configure that token as the Worker secret `DW_TERMINAL_GITHUB_TOKEN` without exposing its value.
3. Confirm the existing Cloudflare account is operating within a no-cost allowance; no paid plan, add-on, or resource is authorized.
4. Review and approve the new SQLite Durable Object class migration and Worker deployment.

Until those steps are completed, the existing Worker, D1 mailbox, Android app, and event-driven Terminal Runner remain the operational path.
