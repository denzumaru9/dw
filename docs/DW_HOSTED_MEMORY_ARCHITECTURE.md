# DW Hosted Memory Architecture

**Current target:** Cloudflare Workers + D1.  
**Status:** Worker and D1 provisioned; routine CI passed; live owner login and end-to-end operational acceptance remain unverified.  
**Cost ceiling:** Rp0 / USD 0.  
**Detailed design:** [DW_CLOUDFLARE_D1_DESIGN.md](DW_CLOUDFLARE_D1_DESIGN.md).

## System boundaries

DW remains local-first. Local SQLite is authoritative and must continue to operate when hosted memory is unavailable. The hosted service is a synchronized encrypted replica, not a dependency required for DW to start.

Target deployment consists of:
- one Worker named dw-memory-worker;
- one D1 database named dw-memory-db;
- one DB binding;
- per-installation HTTPS credentials and HMAC request signatures;
- AES-256-GCM encryption keys stored only as Worker secrets.

The previous FastAPI/PostgreSQL service is retained as a migration reference. Railway and PostgreSQL are no longer the target deployment. The D1 Worker and local client are implemented and routine CI/security review has passed; provisioning is complete, while backup acceptance, billing verification, and live operational acceptance remain open.

## API contract

The Worker exposes only:
- GET /v1/health
- GET /v1/ready
- POST /v1/memory/events:batch
- GET /v1/memory/events?after=N&limit=N
- GET /v1/memory/sync-state
- POST /v1/terminal/messages
- GET /v1/terminal/history?after=N&limit=N
- POST /v1/terminal/runner/claim
- POST /v1/terminal/runner/reply
- GET /v1/terminal/stream

Terminal routes use the owner installation's authenticated request contract. The WebSocket channel carries cursor notifications only; message bodies are fetched over the authenticated history endpoint.

There are no public routes for installation enrollment/revocation, snapshots, restores, tombstone administration, arbitrary SQL, shell execution, repository writes, or DW self-modification.

## Authentication and encryption

The local client sends its revocable installation token over HTTPS. The Worker verifies its SHA-256 digest against the installation registry and verifies an HMAC-SHA-256 signature over method, exact path/query, timestamp, UUID nonce, body digest, installation ID, and key ID. Nonces are unique per installation and expire after the replay window. No plaintext token is stored or logged.

Event and snapshot payloads use AES-256-GCM with authenticated metadata. The Worker stores ciphertext, nonce, key ID, payload digest, client digest, previous digest, and server event digest. Key rotation retains old decryption keys only during a controlled overlap.

## D1 consistency model

D1 is SQLite-compatible and does not support application-issued BEGIN/COMMIT through the Worker binding. Dependent writes use ordered DB.batch operations. Event ingestion validates the complete batch, compare-and-swaps the per-installation local sequence cursor, and inserts all events in the same batch. Event inserts are guarded by the CAS result; unique constraints prevent duplicate event IDs and local sequences. Any SQL constraint failure rolls back the batch.

Append-only triggers protect events, snapshots, tombstones, integrity checkpoints, and audit records. Snapshot version/head transitions are guarded by a BEFORE INSERT trigger and updated in the same D1 batch. Download pages recheck the tombstone cutoff and verify the event hash chain and AES-GCM payload before returning data.

Internal maintenance operations support integrity checkpoints, owner-directed tombstones, snapshot creation, and snapshot restoration. They are library operations only and are not exposed as HTTP routes.

## Offline sync guarantees

The local SQLite client retains:
- maximum 100 events per upload;
- maximum 50 events per download page;
- 1 MiB request/response limits;
- bounded retries with a fresh timestamp and nonce per attempt;
- no redirect following;
- idempotent event acknowledgements;
- monotonic cursors and lost-acknowledgement safety;
- fail-closed behavior on invalid signatures, revoked installations, integrity errors, or tombstone cutoff mismatch;
- explicit owner confirmation before local tombstone reconciliation;
- no physical deletion of historical local journal rows.

## Backup and recovery

D1 Free provides 7-day point-in-time Time Travel recovery. This is same-provider recovery, not an independent off-provider backup. Restore overwrites the D1 database in place and requires a separate owner approval, a preserved restore bookmark, stopped sync traffic, verified database identity, and intact local SQLite.

Do not enable R2, Workflows, or paid backup services. Independent encrypted backups or retention beyond 7 days require an approved private Rp0 destination. If 7 days is insufficient, hosted memory must remain non-production.

## Cost and resource isolation

Workers Free has 100,000 requests/day and 10 ms CPU per request. D1 Free has a 500 MB maximum per database, 5 GB total account storage, 5 million rows read/day, 100,000 rows written/day, and 10 databases per account. Daily quota exhaustion blocks queries until reset; storage exhaustion blocks new writes/schema changes. Append-only history has no automatic physical compaction, so the 500 MB per-database cap is a material capacity risk. Workers Paid has a USD 5 monthly minimum. No paid plan, add-on, or automatic upgrade is permitted. The Rate Limiting API is approximate and location-local, not a strict global quota; DW keys it by installation identity rather than IP.

The connected Cloudflare authorization does not expose Billing Read to this audit session, so the actual account plan and billing state remain unverified. Do not interpret the configured Rp0 target or Free-tier design assumptions as proof that the account cannot incur charges. No paid plan, add-on, or automatic upgrade is authorized.

The ENCEP Workers `encep` and `encep-auth-staging` remain outside DW's resource boundary and were not changed. DW uses its own Worker and D1 database. Do not delete ENCEP resources until DW resource separation, data preservation, and operational readiness are independently confirmed.

## Current delivery status — read-only audit, 2026-12-22

- GitHub repository: public as intentionally requested. Main branch head at audit: `993756d39b75316343d74d0cd86fd5111422a2ac`. PR #25 is merged; no open PRs were returned during this audit.
- Routine CI: all four PR workflows on source commit `b5dfadb7d214f501feb644697e83851f8397d762` completed successfully. The merge commit also passed the DW Memory Worker and DW Memory Service push workflows. This proves those configured checks passed, not live end-to-end operation.
- Cloudflare: dedicated Worker `dw-memory-worker` exists. Deployment #10 / version 10 is assigned 100% traffic. The deployment timestamp is close to the merge timestamp, but the Cloudflare metadata does not bind the deployed bundle to the Git commit SHA; exact source provenance is therefore unverified.
- Cloudflare D1: dedicated database `dw-memory-db` exists. A direct read-only schema query found 11 application tables and migrations `0001` and `0002`. The D1 database-list metadata reported `num_tables: 0`, which conflicts with the direct SQL result; use the database query as the table inventory evidence and treat the metadata field as stale/inconsistent.
- Owner enrollment: exactly one `dw-owner` installation row was found and its status is `active`. No token or credential value was read or exposed.
- Data activity at audit time: `dw_terminal_messages`, `dw_memory_events`, and `dw_security_audit` each contained zero rows. The cloud memory and terminal data paths therefore have no evidence of successful user traffic yet.
- Preview URLs: the Worker subdomain setting unexpectedly read back as enabled during this audit, despite the earlier disablement. It was disabled again under the owner's prior authorization and read back as `previews_enabled: false`. Recheck after future deployments because the setting regressed once.
- Observability: Worker `logpush` is false and the observability setting is unset. This audit did not enable logging because it can capture operational metadata and requires an explicit privacy/retention decision.
- Live acceptance: the public readiness URL could not be retrieved through the available read-only web access, and there is no successful Android owner-login or message round-trip evidence in D1. Live health, authentication, send/reply, and reconnect behavior remain NOT VERIFIED.
- CI/release: the Android workflow builds and uploads a debug APK with seven-day retention. It does not produce a signed release APK or store deployment. The Android workflow still uses version tags for several third-party actions rather than immutable commit SHAs.
- GitHub protection: repository rulesets returned an empty list. The branch-protection endpoint was not readable by the connected GitHub integration (403), so required branch protection is NOT VERIFIED.
- Recovery: the accepted D1 recovery window remains seven days. This is same-provider recovery, not an independent backup. No paid backup service was enabled.
- Billing: actual Cloudflare plan and billing remain unverified. The Rp0 target is a project constraint, not an account-billing attestation.
- Scope controls: no D1 writes, secret changes, production deployment, ENCEP resource changes, repository visibility change, or merge was performed as part of this audit. The Preview URL setting was the only Cloudflare mutation, using the owner's earlier explicit authorization.

## Operational blockers and continuous-risk register

1. **No ChatGPT-class reasoning engine is active by default.** README states external AI providers are disabled by default and the external-target runner requires a separately configured local model. The TerminalResponder returns a fixed acknowledgement for ordinary free text; it is not a general conversational model.
2. **No end-to-end operational proof.** Cloud resources and CI exist, but zero terminal/memory/audit rows and no successful Android login/message round trip mean the integrated service is not accepted as operational.
3. **No continuous production health monitoring.** Worker observability and Logpush are off; the scheduled autonomous workflow currently emits a safety notice rather than doing autonomous engineering work. The five-minute terminal mailbox workflow is a queue processor, not a service-health monitor.
4. **Android diagnostics were incomplete.** The merged source returned only a generic HTTP status even though the PR description claimed safe error-code/request-ID diagnostics. The current parity-audit PR corrects this mismatch using a bounded error-body read and strict allowlists.
5. **Documentation drift.** Previous sections claimed that no DW Worker or D1 database existed and described the local mailbox as the only terminal path. Those claims are no longer current; this section records the observed hosted resources and clearly distinguishes local development from hosted operation.
6. **Supply-chain hardening is incomplete.** Several Android workflow actions are referenced by mutable version tags rather than immutable commit SHAs. This is recorded for a dedicated reviewed hardening change; no workflow trust boundary was changed in this audit.
7. **Branch protection is unknown.** Rulesets were empty, while the branch-protection endpoint could not be read. Do not treat the inability to read it as proof that protection is absent.
8. **Backup and capacity remain bounded.** D1 Time Travel is seven days; no independent backup or compaction policy is verified. Free-tier quotas and actual billing status are not proven by this audit.

## Capability parity conclusion

DW currently has a promising deterministic engineering foundation: repository discovery, task planning, scoped patch contracts, validation/review gates, local hash-chained memory, recovery classification, GitHub coordination, encrypted hosted-memory primitives, and a native Android message client. These are useful building blocks, but they do not provide ChatGPT-equivalent general conversation, broad tool use, multimodal input/output, or model-level reasoning.

The audit's indicative score is **2.5/10 for ChatGPT capability parity** and **5.0/10 for engineering foundation maturity**. These are evidence-based readiness estimates, not benchmark scores. A fair parity assessment requires a separately approved model/runtime strategy and later owner-authorized capability testing (`uji`); no such optional capability test was run here.

The proposed next roadmap should be drafted from the gaps above and reviewed by the owner before replacing the intentionally reset `ROADMAP.txt`. Preserve the zero-cost constraint, external-only self-maintenance rule, and explicit deployment/merge/security approvals.
