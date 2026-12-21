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

- Replayed or stale signed requests are rejected using timestamp and nonce enforcement.
- Invalid, revoked, or cross-installation credentials never reach the upstream service.
- Oversized, malformed, unsupported-version, and disallowed-path requests fail closed.
- Upstream timeout or 5xx responses do not leak secrets or raw memory payloads.
- Gateway configuration cannot be changed by client-controlled host/header values.

---

### Task 1: Establish Worker contract and test harness

**Files:**
- Create: `services/dw-memory-gateway/package.json`
- Create: `services/dw-memory-gateway/wrangler.toml` (or current Cloudflare-supported config)
- Create: `services/dw-memory-gateway/src/index.ts`
- Create: `services/dw-memory-gateway/src/contracts.ts`
- Test: `services/dw-memory-gateway/test/contracts.test.ts`

**Interfaces:**
- `Env`: `DW_API_ORIGIN`, `DW_GATEWAY_HMAC_KEY`, installation credential verifier/registry binding.
- Handler: `fetch(request, env)` with strict method/path allowlist.
- Canonical signature input: method, path+query, timestamp, nonce, body SHA-256, key ID.

- [ ] Write failing tests for path allowlist, methods, body limits, schema version, and missing auth.
- [ ] Run tests and verify expected failures.
- [ ] Implement the smallest contract and validation layer.
- [ ] Run focused tests; verify all pass.

### Task 2: Implement installation authentication and request signing

**Files:**
- Modify: `services/dw-memory-gateway/src/auth.ts`
- Modify: `services/dw-memory-gateway/src/signing.ts`
- Test: `services/dw-memory-gateway/test/auth.test.ts`
- Test: `services/dw-memory-gateway/test/signing.test.ts`

- [ ] Test invalid, revoked, expired, unknown, and valid installation credentials.
- [ ] Test signature mismatch, stale timestamp, replayed nonce, and altered body digest.
- [ ] Implement credential verification and HMAC signing with Web Crypto.
- [ ] Keep client credential and gateway-to-service key namespaces separate.
- [ ] Verify tests pass.

### Task 3: Add bounded upstream forwarding and safe errors

**Files:**
- Modify: `services/dw-memory-gateway/src/index.ts`
- Create: `services/dw-memory-gateway/src/upstream.ts`
- Test: `services/dw-memory-gateway/test/upstream.test.ts`

- [ ] Test only the configured Railway origin is used.
- [ ] Test timeout, upstream 4xx/5xx, malformed upstream response, and response-size bounds.
- [ ] Implement fixed-origin HTTPS forwarding and response redaction.
- [ ] Verify no arbitrary proxy behavior is possible.

### Task 4: Configuration and deployment readiness (no deployment)

**Files:**
- Create: `services/dw-memory-gateway/README.md`
- Create: `services/dw-memory-gateway/.dev.vars.example` (placeholders only)

- [ ] Document local-only development, secret names, rotation, and emergency revocation.
- [ ] Add configuration validation that refuses missing or placeholder production secrets.
- [ ] Verify repository scans do not expose secrets.
- [ ] Stop before creating Worker resources, setting production secrets, deploying, or activating routes; those actions require separate explicit owner approval.

## Global completion gate

- All gateway tests pass with fresh evidence.
- Security review confirms strict route/origin allowlists, replay protection, credential revocation, and no secret leakage.
- No ENCEP resource was read for secret values, changed, or reused.
- No cloud resource was provisioned or deployed without separate owner approval.
- DW runtime self-modification protections remain unchanged.
