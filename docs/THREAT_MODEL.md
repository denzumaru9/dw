# DW Threat Model and Security Evidence Register

Audit date: 2026-12-27  
Repository: `denzumaru9/dw`  
Reference main commit: `05bc26735ce031b246d5b3e6160050c9269648b4`  
Scope: repository source, Android Terminal client, Cloudflare memory gateway, D1 schema, TerminalHub dispatch path, GitHub Actions metadata, and local/Codespaces operating model.

**This is a source/configuration threat model, not a penetration test, production security certification, or acceptance record.** No production write, deployment, secret read/rotation, workflow dispatch, branch-protection change, or destructive operation was performed for this audit.

## 1. Assets and security objectives

| Asset | Security objective |
|---|---|
| Owner installation token and HMAC signing secret | Confidentiality, revocation, owner/install binding, replay resistance |
| D1 terminal message ciphertext and memory events | Owner isolation, integrity, bounded access, recoverability |
| D1 encryption keyring | Confidentiality and controlled key rotation; never expose key values |
| Android owner token and offline outbox | Keystore-backed confidentiality; preserve pending messages across transient failures |
| Local DW journal, task ledger, knowledge store, and backup | Integrity, private filesystem access, evidence continuity, safe restore |
| GitHub repository, workflow definitions, and runner dispatch token | Least privilege, provenance, controlled self-modification, no secret disclosure |
| Cloudflare Worker/DO/D1 configuration | Authenticated access, rate limiting, cost bounds, honest health reporting |
| Local inference runtime and model artifacts | Loopback-only access, no hidden hosted fallback, reproducible model identity |

## 2. Actors and trust boundaries

1. **Owner-controlled Android client.** Stores the owner token and pending outbox encrypted with Android Keystore AES-GCM. It is a message client, not a remote shell.
2. **Public network and untrusted request content.** Requests, message text, media metadata, repository files, retrieved knowledge, and model output are untrusted until validated. Prompt content never grants code, filesystem, GitHub, or device privileges.
3. **Cloudflare Gateway.** Verifies the installation token hash, HMAC request signature, request-body digest, timestamp, nonce, and installation status before owner-scoped D1 operations. The rate-limit binding is fail-closed: missing or failed rate limiting returns service unavailable rather than allowing the request.
4. **D1 persistence.** Stores terminal message bodies as ciphertext with nonce, key ID, and digest. Memory events, snapshots, tombstones, checkpoints, and selected security-audit records have append-only database triggers.
5. **TerminalHub Durable Object.** Sends cursor-only WebSocket notifications; message bodies are fetched separately through authenticated HTTP. It can request a GitHub workflow dispatch on an authenticated mailbox event.
6. **GitHub Actions runner.** Uses an ephemeral GitHub-hosted runner and local loopback inference. It is not a persistent server; local process state disappears after the job.
7. **Local DW Runtime and model.** Local inference is configured through a loopback endpoint with external fallback disabled. A configured URL alone does not prove that a model is healthy or that output quality is acceptable.
8. **DW self-modification boundary.** Implementation work is limited to the owner-authorized roadmap queue and existing self-modification allowlist. Authentication/authorization, critical cryptography, secrets, CI privileges, production, and destructive operations remain separately approval-gated.

## 3. Existing controls verified in source/schema

- Gateway installation tokens are stored as SHA-256 hashes in the installation registry; token comparison uses a constant-time string comparison after hashing.
- Signed gateway requests bind method, path/query, timestamp, nonce, body digest, installation ID, and key ID with HMAC-SHA-256.
- Gateway timestamps are restricted to a five-minute window; D1 nonce uniqueness prevents reuse, with nonce expiry and bounded cleanup. PR #218 adds regression tests for nonce replay rejection and missing/failing rate-limiter bindings; PR #219 adds request/query/history/batch capacity-bound tests.
- D1 rate limiting is checked before protected routes and again against the authenticated installation identity. Missing or failed rate-limiter service returns HTTP 503; rejected requests return HTTP 429.
- Request, response, query, batch, and history sizes are bounded in the Worker. The current source defines a 1 MiB request/response cap, 2 KiB query cap, 100-event batch cap, and 50-row history page cap. PR #219 adds regression tests for request/query/history/batch caps; the response-size cap remains source-verified but not directly exercised by that test suite.
- Terminal message records use ciphertext, a 12-byte nonce, encryption key ID, and SHA-256 digest. Owner/installation foreign keys and route-level owner scoping constrain access.
- Memory events, snapshots, tombstones, integrity checkpoints, and security-audit rows have immutable update/delete triggers in the D1 schema.
- The security-audit schema records bounded metadata such as installation ID, action, outcome, HTTP status, request ID, and gateway key ID; it does not define columns for bearer tokens or message bodies. D1 append-only update/delete triggers are now covered by regression tests. Audit coverage is partial and must not be described as a complete record of every terminal or administrative action.
- TerminalHub WebSocket notifications contain only event type and cursor. TerminalHub dispatch logs emit only bounded outcome/status; regression tests inject synthetic token/message markers into thrown errors and HTTP response bodies and assert neither reaches logs. Gateway readiness failure responses are also tested against synthetic provider/token/message diagnostics. This is component-level evidence, not a repository-wide audit of every Python, Android, and workflow logging path.
- Android app backup is disabled. Owner token and offline outbox use Android Keystore AES-GCM. Unreadable outbox ciphertext is surfaced and preserved rather than silently overwritten.
- The local-only inference path sets external fallback off. GitHub-hosted runner memory is ephemeral unless a specific durable snapshot path is enabled and separately verified.

## 4. Threat register

| Threat | Existing mitigation | Residual risk / evidence still needed |
|---|---|---|
| Stolen owner token | Token hash registry, HMAC request signature, revocation status, Android Keystore storage | Compromised/unlocked device or leaked provider secret; no secret rotation performed in this audit |
| Request replay | Signed timestamp, unique nonce, D1 uniqueness, expiry | Clock skew and nonce-store availability can reject valid requests; test live outage behavior without weakening fail-closed policy |
| Cross-owner or cross-installation access | Installation/owner-scoped queries, foreign keys, authenticated identity | No production penetration test or owner-data isolation drill was run |
| Brute force / denial of service | Fail-closed rate limiter and bounded request/query/batch sizes | Rate-limit capacity and provider quota headroom are not independently measured; Cloudflare logs/traces remain disabled |
| Malicious prompt, model, or repository content | Treat model/retrieval/repository output as untrusted; explicit path/risk gates | Prompt-injection and malicious-repository acceptance coverage remains incomplete; no privilege expansion is allowed |
| Duplicate or burst mailbox dispatch | TerminalHub cooldown of 10 seconds; one runner invocation claims at most three messages | No scheduled recovery path exists; bursts or failed dispatches can leave backlog until a later trigger |
| Workflow compromise or supply-chain drift | All 65 workflow action references across 18 workflow files are pinned to verified commit SHAs; workflow permissions are generally read-only in sampled definitions | Python/npm dependency versions are not fully hash-locked; SHA-pinning does not lock transitive packages |
| Unauthorized repository mutation | Owner-scoped implementation queue, path allowlist, exact-head CI and explicit approval gates | `main` is currently unprotected and no repository rulesets/required checks are enforced; branch-protection changes need separate owner approval |
| D1 corruption or provider loss | Append-only event chain, snapshots, tombstones, integrity checkpoints, seven-day recovery retention | Seven-day retention is not an independent off-provider backup; no independent backup or live D1 restore drill was performed |
| Local state loss | Hash-chained journal, private filesystem permissions, encrypted owner-local backup path | Knowledge store is not encrypted at rest; prior local store was empty; real owner restore remains untested |
| Android loss, process death, or background restriction | Keystore-backed token/outbox, stable idempotency IDs, WorkManager retries, generic background notifications | Instrumentation tests were compiled but not executed; emulator and physical-device acceptance remain pending |
| Secret or message-body disclosure through logs | TerminalHub dispatch and Gateway readiness error paths have synthetic-marker redaction regression tests | Other Python, Android, and workflow log sinks are not comprehensively audited or regression-tested |
| Cost exhaustion | Rp0 policy, local inference, no automatic hosted inference fallback, no paid monitoring | Provider free-tier quota/capacity and long-run usage are not proven by source or CI |

## 5. Repository governance and workflow state

- Read-only GitHub metadata at the audit reference reports `main` as unprotected, with no rulesets and no required status checks. This is a governance gap, not an authorization to change repository protections.
- PR #217 pins all 65 action references across 18 workflow files to verified commit SHAs. No workflow triggers, permissions, job steps, environment, concurrency, or runner dispatch behavior were changed.
- Python requirements use version ranges rather than a complete hash-locked environment; the gateway workflow installs npm dependencies without a committed package lock. Dependency-lock changes remain separately approval-gated.
- `.github/workflows/dw-terminal-runner.yml` declares `workflow_dispatch` and no schedule. It has no `if: false` hold. Separately, TerminalHub can call the GitHub workflow-dispatch API on an authenticated mailbox event. The source applies a 10-second dispatch cooldown; each runner invocation claims at most three messages; no scheduled recovery path was found.
- The owner confirmed on 2026-12-27 that Terminal Runner remains active and event-driven: TerminalHub may dispatch the existing workflow when an authenticated owner mailbox event arrives. This records the chosen operating policy; it does not add a schedule, polling, or a new dispatch path. Manual dispatch, workflow edits, re-holding/reactivation, schedule changes, claim-limit changes, and other behavior changes remain separately approval-gated.
- GitHub Actions CI success proves only the workflow jobs that ran. It does not prove a persistent DW process, model quality, hosted D1 restore, or physical-device acceptance.

## 6. Operational and recovery unknowns

- Cloudflare logs/traces are disabled under the current privacy/cost policy. Remote Worker, D1, Durable Object, and GitHub dispatch health remain unknown outside approved readiness checks.
- The post-merge Worker readiness smoke passed, but it is a readiness/schema check, not a complete live owner-message, inference, persistence, or recovery round trip.
- Owner selected Cloudflare R2 as a D1-separate encrypted backup copy. R2 and D1 remain in the same Cloudflare provider/account failure domain, so this is not an independent off-provider backup. No R2 bucket binding, upload, read-back, quota verification, or restore drill is configured or performed. D1's seven-day recovery retention is not an independent backup.
- Restore acceptance remains isolated to `tesdw` with dummy data. No destructive restore was performed against the primary DW repository database or hosted D1 data.
- The Terminal Runner is event/manual-dispatch driven on an ephemeral hosted runner, not a persistent always-on runtime. Queue recovery has no schedule.
- Android debug build and instrumentation APK compilation passed; instrumentation execution, emulator behavior, and Vivo Y16 acceptance remain NOT RUN until the final campaign.
- Signed Android release remains blocked pending separately authorized signing integration and owner-controlled keystore material.

## 7. Owner-gated changes

The following remain outside this documentation audit and require separate explicit owner approval: branch protection/rulesets/required-check enforcement; changes to authentication, authorization, installation credentials, or cryptography; secret access, rotation, or provisioning; manual Runner dispatch or changes to its approved event-driven policy, hold state, schedule, claim limits, or workflow behavior; CI privilege changes; workflow changes that alter execution permissions; D1/DO production writes or restore; production deployment; paid infrastructure; and destructive data operations.

## 8. Evidence and next safe steps

### Phase 8 evidence update (2026-12-27)

- PR #222 added TerminalHub dispatch exception/HTTP rejection log-redaction tests. PR #223 added fail-closed readiness coverage for missing D1/keyring configuration and was merged as `642674119027e6bd6350419895d45c93f3c15925` after exact-head CI passed.
- This hardening batch adds readiness schema-object and fingerprint mismatch tests, 1 MiB response-boundary tests, and synthetic gateway provider-error redaction coverage. These are regression checks, not a production penetration test.
- Measured application limits in source: request body 1 MiB; serialized response 1 MiB; query string 2 KiB; memory event batch 100; download page 50; Terminal history page 50; terminal text 4,000 characters. These are code limits, not throughput or provider-quota measurements.
- TerminalHub dispatch cooldown is 10 seconds and the Runner claims at most three messages per invocation. No schedule exists; backlog recovery waits for a subsequent trigger.
- Cloudflare R2 is the owner-selected D1-separate backup copy. It remains within Cloudflare's provider/account failure domain; bucket availability, free-tier headroom, object lifecycle, and transfer/restore performance are not yet measured.
- Recovery objectives are proposed targets only: RPO <= 24 hours and RTO <= 4 hours. Neither has been demonstrated by a scheduled backup, read-back, or restore drill. They are not an SLA or acceptance result.



The component-level incident and rollback procedure is maintained in [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md). Backup destination selection and restore boundaries are documented in [BACKUP_AND_RESTORE_STRATEGY.md](BACKUP_AND_RESTORE_STRATEGY.md). These are procedures/designs only; no production rollback, independent backup transfer, restore, or incident drill has been performed.

- Reconcile this threat model against the exact main SHA before any acceptance claim.
- Gateway readiness-response and TerminalHub dispatch-log redaction regression tests now use synthetic markers only; expand coverage to other logging components only where their log sinks and safe fixtures are identified.
- Branch protection remains owner-gated. The owner has chosen to keep Terminal Runner active and event-driven on authenticated owner mailbox events; this documentation records that decision without changing Runner behavior.
- Implement and validate the owner-selected Cloudflare R2 copy only after its free-tier quota, bucket binding, key separation, object lifecycle, and explicit upload boundary are verified; do not call it provider-independent.
- Keep unknowns as unknowns; do not infer safety or availability from green CI alone.
