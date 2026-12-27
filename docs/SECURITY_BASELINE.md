# DW Security Baseline

Audit reference: 2026-12-27, main commit `642674119027e6bd6350419895d45c93f3c15925`; Phase 8 follow-up is under PR review. This is a source/configuration baseline, not a penetration test or production security certification. See [Threat Model and Security Evidence Register](THREAT_MODEL.md) for detailed assets, controls, residual risks, and unknowns.

## Trust boundaries

- The owner-authenticated Android Terminal is a message client, not a remote shell. Device capability reporting is read-only; arbitrary shell/device-control actions are not exposed.
- The Gateway authenticates and authorizes installation requests. The local DW Runtime is the trusted adapter boundary for repository and memory operations.
- ENCEP and DW remain separate repositories and resource domains. DW may inspect and modify only its own repository within the owner-authorized roadmap scope and existing self-modification allowlist; external repositories and protected paths are not implicitly authorized.
- Model output, retrieved knowledge, media metadata, repository files, remote responses, and user message content are untrusted data.
- GitHub Actions runners are ephemeral hosted jobs, not persistent DW servers. Workflow enablement, triggers, run history, model health, and persistent runtime health are separate facts.

## Required controls

- **Zero cost:** no paid services, subscriptions, hosted inference fallback, or automatic upgrades. Do not activate paid monitoring or inference to clear readiness warnings.
- **Least privilege:** unknown Brain operations fail closed. Repository writes, merge, deploy, secret access, and worker modification are not granted by capability registration alone.
- **Owner approval:** high/critical risk work, protected paths, authentication/authorization, critical cryptography, secrets/credentials, CI privileges, production writes/deployments, and destructive operations require their own explicit authorization.
- **Secrets:** never print, log, request, or paste secret values into chat, source, PRs, or artifacts. Keep credentials in trusted provider secret stores. Rotate only through provider interfaces and explicit owner authorization.
- **Gateway authentication:** installation token hashes, HMAC-SHA-256 request signatures, body digests, bounded timestamps, unique nonces, owner/install scoping, and fail-closed rate limiting are implemented in the sampled gateway source. Regression tests cover missing/failing rate-limiter bindings, nonce replay rejection, append-only security-audit rows, and bounded request/query/history/batch limits.
- **Audit and redaction:** D1 security-audit rows are append-only and store bounded metadata (installation ID, action, outcome, HTTP status, request ID, key ID), not bearer tokens or message bodies. Coverage is partial; do not claim every terminal/administrative action is audited. TerminalHub dispatch-log redaction is regression-tested for exception text and HTTP response bodies using synthetic secret/message markers. Gateway readiness responses are regression-tested not to expose synthetic rate-limiter exception details. This does not prove every Python, Android, or workflow log sink is redacted.
- **Local persistence:** engineering journal is hash-chained; task ledger and knowledge store use private filesystem permissions. Knowledge content and descriptive metadata are encrypted at rest with versioned AES-256-GCM envelopes and HKDF-separated keys when the owner-local MEK is configured. Operational fields (for example record IDs, owner/consent/retention state, sequence/timestamps, and digests) remain visible as needed for indexing and audit; the engineering journal and task ledger are not thereby encrypted. SQLite file permissions and secure-delete do not guarantee erasure from backups, snapshots, or flash remanence.
- **Android:** owner token and pending outbox use Android Keystore AES-GCM; app backup is disabled. Stable message IDs support deduplication. Unreadable ciphertext is preserved and surfaced, not silently overwritten.
- **Media:** explicit owner consent, MIME/signature/size/digest bounds. Local PDF text extraction, image OCR, speech-to-text, offline text-to-speech, loopback VLM, and bounded video frame OCR exist; scanned-PDF OCR and semantic video understanding are not claimed.
- **Observability:** do not use Cloudflare logs/traces under the current cost/privacy policy. Local health/readiness must state what was actually checked; remote Worker/D1/DO/Actions health remains unknown unless checked through an approved cost-safe procedure.

## Known limitations and governance gaps

- Local inference configuration does not prove that a model process is running, responsive, or producing acceptable output.
- Android source, unit tests, debug build, and instrumentation APK compilation passed. Instrumentation execution, emulator acceptance, offline/background delivery, notifications, and Vivo Y16 device round-trip remain unaccepted until the consolidated final campaign.
- Signed Android release remains blocked pending separately authorized signing integration and owner-controlled keystore material. No keystore or signing secret is stored in the repository.
- D1 seven-day recovery retention is not an independent backup. R2 is selected as a D1-separate copy, but no provider-independent backup or live hosted restore drill is proven.
- Restore tests were run only in isolated `tesdw` with dummy data. No restore or overwrite was performed against the primary DW database or hosted D1 data.
- The GitHub `main` branch is currently unprotected; no rulesets or required status checks are enforced. Branch protection and required-check policy changes require separate owner approval.
- All 65 workflow action references across 18 workflow files are pinned to verified commit SHAs after PR #217. Triggers, permissions, job steps, environment, concurrency, and runner dispatch behavior were not changed by pinning. Python dependencies are not fully hash-locked and the gateway workflow does not commit an npm lockfile; dependency-lock changes remain separate.
- The Terminal Runner is an event/manual-dispatch workflow on an ephemeral GitHub-hosted runner, not a persistent always-on runtime. TerminalHub dispatch has a 10-second cooldown, each invocation claims at most three messages, and no scheduled recovery path exists.
- Remote Worker, D1, Durable Object, and hosted runner health cannot be inferred from local diagnostics or CI success.

## Incident handling

Use the detailed [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md) playbook. It distinguishes read-only diagnosis from owner-gated recovery and is not evidence that a production incident drill has been executed. Backup/restore boundaries are documented in [BACKUP_AND_RESTORE_STRATEGY.md](BACKUP_AND_RESTORE_STRATEGY.md); Cloudflare R2 has been selected as a D1-separate copy, but it shares Cloudflare's provider/account failure domain; no R2 bucket binding, upload, quota verification, read-back, or restore drill is proven.

1. Stop the affected workflow; do not retry destructive or high-risk operations.
2. Preserve non-secret request IDs, commit SHAs, timestamps, and bounded diagnostic types.
3. Rotate credentials only through trusted provider interfaces and explicit owner authorization.
4. Restore only from an owner-approved recovery point; verify integrity before resuming.
5. Record impact, containment, recovery evidence, and remaining unknowns in `WORK_LOG.md`.

## Capacity, quota, and backup evidence

- Source-enforced bounds: request 1 MiB; serialized response 1 MiB; query 2 KiB; batch 100 events; memory download 50; Terminal history 50; terminal text 4,000 characters.
- Runner work bounds: 10-second TerminalHub dispatch cooldown and at most three mailbox messages claimed per invocation. There is no scheduled recovery job.
- These limits do not establish sustainable throughput, R2 storage headroom, D1 request quota, or free-tier compliance. Cloudflare account usage and R2 quota have not been inspected; no paid-tier assumption is made.
- RPO <= 24 hours and RTO <= 4 hours are proposed objectives only, not measured or committed service levels. No automated backup cadence, R2 read-back, or restore drill has run.
- R2 is a separate storage service from D1 but shares Cloudflare's provider/account failure domain. Treat it as protection against D1-specific loss/corruption, not provider/account-wide loss.

## GitHub workflow and runtime-state distinction (audited 2026-12-27)

- Workflow `state=active` is GitHub's enabled/registered state; it is not evidence that a runner job is currently executing or that DW runtime is healthy.
- `.github/workflows/dw-terminal-runner.yml` declares `workflow_dispatch` and no schedule. It has no `if: false` guard. Separately, the Cloudflare `TerminalHub` can request a GitHub workflow dispatch when an authenticated mailbox event arrives.
- TerminalHub currently applies a 10-second dispatch cooldown. The runner claims at most three messages per invocation. No scheduled recovery path was found; a burst or failed dispatch can leave backlog until another trigger.
- The owner confirmed on 2026-12-27 that Terminal Runner remains active and event-driven on authenticated owner mailbox events. This baseline records the existing approved policy; it does not authorize manual dispatch, disablement, reactivation, workflow edits, schedule/claim-limit changes, or privilege changes.
- Do not claim live mailbox processing, model inference, memory continuity, or operational readiness from workflow metadata or CI results alone.
- All Android/device acceptance remains deferred to one consolidated final campaign after GitHub/Codespaces runtime and model-quality gates pass and the owner explicitly starts it with `uji`.
