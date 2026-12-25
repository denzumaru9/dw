# DW Terminal Web Chat Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a secure browser chat at `/chat` using the existing owner-authenticated DW Terminal message and history APIs.

**Architecture:** The Cloudflare Worker serves a self-contained HTML page with a per-response CSP nonce. The browser signs same-origin requests with the existing HMAC-SHA256 protocol and calls the existing terminal send/history endpoints; the owner token remains memory-only.

**Tech Stack:** Cloudflare Workers, TypeScript, Web Crypto API, Vitest/Miniflare.

**Spec:** `docs/superpowers/specs/2026-12-26-dw-terminal-web-chat-design.md`

## Global Constraints
- Do not change database schema, credentials, secrets, GitHub Actions privileges, production settings, or paid infrastructure.
- Do not send live production messages during tests.
- `DW_EXTERNAL_AI_ENABLED=false` and `DW_WORKERS_AI_FALLBACK_ENABLED=false` remain unchanged.
- Use only the existing authenticated `/v1/terminal/messages` and `/v1/terminal/history` routes.
- Keep the owner token in page memory only; do not use browser storage or URLs.
- Do not deploy the Worker from CI.

## Review Focus
- Malformed or missing owner token: fail closed and do not begin polling.
- Revoked or unknown installation: clear credentials and stop polling.
- Message text containing HTML/script markup: render literally, never execute.
- API/network failure while polling: preserve the session only for transient errors and show a clear status.
- Mobile viewport and keyboard: composer remains usable without horizontal overflow.

---

### Task 1: Route boundary and secure page delivery

**Files:**
- Create: `services/dw-memory-gateway/src/chat-page.ts`
- Modify: `services/dw-memory-gateway/src/worker.ts`
- Test: `services/dw-memory-gateway/test/worker.test.ts`

**Interfaces:**
- Produces: `createChatPageResponse(): Response`.
- Worker serves only `GET /chat`; other methods return 405. Existing API routing remains unchanged.

- [ ] Write tests for GET /chat, CSP/no-store headers, and non-GET rejection.
- [ ] Run `npm test -- --run test/worker.test.ts` and confirm the new tests fail because /chat is not implemented.
- [ ] Implement the page response with per-request CSP nonce and no external dependencies.
- [ ] Wire `GET /chat` into `handleMemoryRequest` before API route resolution.
- [ ] Run `npm test -- --run test/worker.test.ts`; expect all tests pass.
- [ ] Commit Task 1.

### Task 2: Owner-authenticated chat interaction

**Files:**
- Modify: `services/dw-memory-gateway/src/chat-page.ts`
- Test: `services/dw-memory-gateway/test/worker.test.ts`

**Interfaces:**
- Browser sends `POST /v1/terminal/messages` with `{message_id, text}`.
- Browser reads `GET /v1/terminal/history?after=<cursor>&limit=50`.
- Both requests use `Authorization: Bearer <owner token>` and the same `x-dw-*` HMAC headers as `src/signing.ts`.

- [ ] Add tests asserting the served page contains the existing API paths, HMAC header contract, memory-only credential handling, and safe text rendering.
- [ ] Run the targeted Worker tests and confirm the new assertions fail before the interaction implementation.
- [ ] Implement browser-side SHA-256/HMAC signing with Web Crypto, login/logout, message sending, cursor polling, and safe DOM rendering.
- [ ] Run the targeted Worker tests.
- [ ] Run the full Worker suite, typecheck, and build.
- [ ] Commit Task 2.

### Final verification
- [ ] Verify the complete PR diff and all new tests.
- [ ] Confirm CI uses local/offline bindings and makes no production message writes.
- [ ] Do not deploy production Worker from this plan.
