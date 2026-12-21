# DW Memory Gateway Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a dedicated Cloudflare Worker gateway that authenticates DW installations and securely forwards only versioned memory API requests to the dedicated Railway DW service.

**Architecture:** The Worker is a narrow authenticated edge gateway, not a database or general-purpose proxy. It validates installation credentials and request bounds, then signs a canonical request for the Railway API using a dedicated service secret. It must not reuse ENCEP Workers or secrets.

**Tech Stack:** Cloudflare Workers, TypeScript/JavaScript, Workers secrets, HMAC-SHA-256, provider-supported local tests.

**Spec:** `docs/DW_HOSTED_MEMORY_ARCHITECTURE.md`

## Global Constraints

- Worker name: `dw-memory-gateway`.
- Never reuse `encep` or `encep-auth-staging`.
- No paid resource, upgrade, deployment, route activation, or domain attachment without separate owner approval.
- No secrets in source, repository files, logs, URLs, or test fixtures.
- No arbitrary upstream URL, SQL, file path, patch, shell, or code-execution capability.
- Preserve the owner-controlled DW no-self-modification boundary.
- Gateway may route only to the dedicated Railway DW API.
- Keep `denzumaru9/dw` public during development.

## Review Focus

- The Worker signs timestamp and fresh nonce; the Railway API enforces timestamp skew and atomically rejects nonce replay in PostgreSQL before event persistence.
- The Worker rejects invalid/revoked edge-registry credentials and cross-installation event envelopes. The Railway API independently checks active installation status in PostgreSQL before persistence, covering stale edge-registry state.
- Oversized, malformed, unsupported-version, and disallowed-path requests fail closed.
- Upstream timeout or 5xx responses do not leak secrets or raw memory payloads.
- Gateway configuration cannot be changed by client-controlled host/header values.

---

### Task 1: Establish Worker contract and test harness

**Files:**
- Create: `services/dw-memory-gateway/package.json`
- Create: `services/dw-memory-gateway/cloudflare.config.ts` (current Cloudflare CLI configuration)
- Create: `services/dw-memory-gateway/vitest.config.ts`
- Create: `services/dw-memory-gateway/src/index.ts`
- Create: `services/dw-memory-gateway/src/contracts.ts`
- Test: `services/dw-memory-gateway/test/contracts.test.ts`

**Interfaces:**
- `Env`: `DW_API_ORIGIN`, `DW_GATEWAY_HMAC_KEY`, `DW_GATEWAY_KEY_ID`, `INSTALLATION_REGISTRY`, and `RATE_LIMITER`.
- Handler: `fetch(request, env)` with strict method/path allowlist.
- Canonical signature input: method, path+query, timestamp, nonce, body SHA-256, key ID.

- [x] Write failing tests for path allowlist, methods, body limits, schema version, and missing auth.
- [x] Run tests and verify expected failures.
- [x] Implement the smallest contract and validation layer.
- [x] Run focused tests; verify all pass.

### Task 2: Implement installation authentication and request signing

**Files:**
- Modify: `services/dw-memory-gateway/src/auth.ts`
- Modify: `services/dw-memory-gateway/src/signing.ts`
- Test: `services/dw-memory-gateway/test/auth.test.ts`
- Test: `services/dw-memory-gateway/test/signing.test.ts`

- [x] Test invalid, revoked, expired, unknown, and valid installation credentials.
- [x] Test signature mismatch, timestamp/nonce coverage, key-ID binding, and altered body digest. Stale timestamp and nonce-replay rejection are enforced and tested by the Railway API in its Task 2; the Worker generates a fresh nonce and does not introduce a separate Cloudflare replay store.
- [x] Implement credential verification and HMAC signing with Web Crypto.
- [x] Keep client credential and gateway-to-service key namespaces separate.
- [x] Verify tests pass.

### Task 3: Add bounded upstream forwarding and safe errors

**Files:**
- Modify: `services/dw-memory-gateway/src/index.ts`
- Upstream helpers remain in the narrow Worker handler in `src/index.ts`.
- Test: `services/dw-memory-gateway/test/gateway.test.ts`

- [x] Test only the configured Railway origin is used.
- [x] Test timeout, upstream 4xx/5xx, malformed upstream response, redirect rejection, and response-size bounds.
- [x] Implement fixed-origin HTTPS forwarding and response redaction.
- [x] Verify no arbitrary proxy behavior is possible.

### Task 4: Configuration and deployment readiness (no deployment)

**Files:**
- Create: `services/dw-memory-gateway/README.md`
- Create: `services/dw-memory-gateway/.dev.vars.example` (placeholders only)

- [x] Document local-only development, secret names, rotation, and emergency revocation.
- [x] Add configuration validation that refuses missing or placeholder production secrets.
- [x] Verify repository scans do not expose secrets (18 changed files scanned; no credential/private-key patterns found).
- [x] Stop before creating Worker resources, setting production secrets, deploying, or activating routes; those actions require separate explicit owner approval.

## Implementation decisions

- Use the current Cloudflare CLI `cf` and `cloudflare.config.ts`, not legacy Wrangler configuration.
- Installation tokens are checked against an owner-managed secret registry containing SHA-256 hashes only; PostgreSQL remains authoritative for active/revoked installation status.
- The Worker generates a fresh gateway nonce. The Railway API owns replay storage and timestamp-skew enforcement in PostgreSQL, avoiding an additional Cloudflare Durable Object/KV resource.
- Gateway HMAC signatures include method, path+query, timestamp, nonce, exact body digest, installation ID, and key ID. The service must support an overlapping key-ID rotation window.

## Global completion gate

- All gateway tests pass with fresh evidence.
- Security review confirms strict route/origin allowlists, upstream nonce replay protection (pending service Task 2), credential revocation, and no secret leakage.
- No ENCEP resource was read for secret values, changed, or reused.
- No cloud resource was provisioned or deployed without separate owner approval.
- DW runtime self-modification protections remain unchanged.
