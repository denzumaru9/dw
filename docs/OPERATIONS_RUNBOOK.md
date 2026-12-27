# DW Operations Runbook
**Status: Runbook operasional pada branch `main`; mengikuti aturan proyek yang disetujui.**

## Readiness versus health
- /health reports only checks actually implemented locally (repository boundary, journal integrity, filesystem permissions, local inference config, processor limits as applicable).
- A configured model URL does not prove the model process is healthy.
- Remote Worker/D1/DO/Actions status is unknown unless checked through an approved, cost-safe procedure.
- Never use Cloudflare logs/traces as default diagnostics.
- Capability status must be Implemented, Partially Implemented, or Planned / Blocked based on evidence; never infer function from code/docs alone.

## Safe startup
1. Follow the repository's documented local start procedure.
2. Confirm owner-authenticated Terminal connection without exposing token values.
3. Check /health and /status; retain only non-secret output.
4. Do not enable external inference fallback or paid services to clear readiness warnings.
5. Stop and report if a step requires an unapproved security, data, production, cost, or ENCEP action.

## Queue and message recovery
- Android outbox messages have stable IDs; retry the same ID for gateway deduplication.
- HTTP 429 and transient server/network errors may retry using WorkManager exponential backoff; do not invent a fixed retry cap if platform-managed.
- Permanent 4xx, invalid token, invalidated Keystore key, or unreadable ciphertext require owner intervention.
- Do not clear app data or encrypted outbox before the owner understands pending-message loss risk.

## Android Terminal lifecycle

- Foreground inbox history loads the newest bounded window (up to 500 messages) through the gateway reverse cursor; subsequent foreground polling advances the durable local cursor.
- When the Activity stops, WorkManager schedules a network-constrained inbox refresh at Android's minimum periodic interval (15 minutes). Returning to the foreground cancels that periodic work. This is best-effort background sync, not a real-time guarantee; force-stop and OEM battery policy may delay it.
- Background notifications are generic and never include message bodies. Android 13+ notification permission may be denied; in that case the cursor still advances and messages appear in the app history on next open.
- Logout cancels queued inbox/outbox work and clears the locally stored owner token. Encrypted pending outbox messages are retained for a later authenticated session; an HTTP request already in flight may still complete.
- Do not clear app data to recover a stuck outbox without the owner's informed approval; this discards pending messages and may make Keystore-encrypted state unrecoverable.
- The release-signing procedure is in [ANDROID_RELEASE.md](ANDROID_RELEASE.md). A signed release is BLOCKED until owner-controlled signing integration/material is authorized and supplied securely. Never put a keystore or password in the repository, PR, issue, or CI log.
- Android instrumentation APK compilation is part of full diagnostics. Emulator instrumentation execution and physical-device acceptance remain reserved for the consolidated final campaign and explicit owner command `uji`; CI build success is not device acceptance.

## Memory and recovery
- Report actual storage and encryption state; do not overstate protections.
- /forget may remove active knowledge rows and truncate local WAL but cannot guarantee erasure from backups/snapshots or storage remanence.
- Accepted D1 recovery retention is seven days; it is not independent off-provider backup.
- Never perform restore, migration, D1/DO write, rollback, or destructive cleanup without specific owner approval.
- Prepare recovery plan/evidence first; apply only after approval, then verify integrity and service function.

## Change, test, and merge controls
- Work lanes may proceed in parallel only within the currently authorized phase and implementation queue, where contracts, dependencies, ownership and approved scope allow. Phases remain ordered; do not start a later phase ahead of the execution authority.
- Critical paths get automated tests on each relevant change; noncritical paths use staged risk-based tests. Integration/regression/E2E are required at relevant integration and acceptance gates.
- Integration coordinator consolidates lane outcomes; do not treat an independent review as a mandatory acceptance gate unless a specific project requirement explicitly says so.
- DW self-code changes require approved scope. Each user message `p` or `P` authorizes one active work batch with a **target of up to 11,000 distinct, concrete, useful, and verifiable work steps** in that turn; continue as far as tools and permissions allow, do not stop after ten steps, and do not request another `p` mid-batch. Prioritize substantive repository work, tests, evidence, and independent safe tasks when another task is blocked. The 11,000-step figure is a maximum batch allowance, not a requirement to pad counts with duplicate, artificial, or meaningless actions: if safe, relevant work is exhausted or the environment/tooling imposes a real limit, stop safely and report the actual completed count and specific reason; never fabricate a count or claim background work. Continue independent work when one task is blocked. This batch authorization does not override explicit approval gates for secrets/credentials, authentication or privileges, critical cryptography, CI privilege expansion, production/hosted data, paid infrastructure, destructive operations, external repositories, or other separately restricted actions.
- Keep **at most one open DW pull request** at any time. Check open PRs before creating one; update the existing active PR if applicable. Do not create a second PR while one is open.
- The owner grants general permission to merge and deploy suitable DW changes. Merge only after exact-head validation and required checks pass, and verify `main` after the merge. Deploy only when the target, scope, cost, and rollback path are known and the change is within the granted scope. This general permission does not authorize changes to secrets/credentials, authentication/privileges, CI privileges, paid infrastructure, destructive operations, hosted D1 data, or production configuration/deployment where separate approval is required.
- After each merge, verify the resulting main SHA and re-check open PR state before starting another PR.
- Repository remains public during development, but sensitive data/secrets must be protected from the start. Privatisation only after readiness evidence and specific authorization.
- Record exact SHA, evidence, status, blockers, approvals and unresolved limitations.

## Operational readiness
DW may self-declare Operationally Ready only with evidence for roadmap acceptance, functioning integrated components, required tests/no critical blockers, security/access, backup/recovery, monitoring, protected audit log, stable Android communication, independence from ChatGPT/Codespaces, current docs/runbooks, retrievable evidence/SHAs, Rp0, DW/ENCEP isolation, and honest capability status. Readiness does not authorize deployment.

## GitHub/Codespaces-first verification sequence

This is the current operating order. Do not start with Android/device testing.

1. Read `PROJECT_RULES.md`, `ROADMAP.txt`, `roadmap_execution.json`, and the latest relevant `WORK_LOG.md` entry. If phase definitions and execution metadata conflict, stop phase selection and record the mismatch; do not guess the active phase.
2. Record repository default branch, exact HEAD SHA, open PRs, changed paths, required checks, and relevant workflow metadata. An open PR is not automatically the active phase.
3. Inspect workflow enabled/disabled metadata separately from YAML triggers, event-triggered dispatch paths, and run history. As verified on 2026-12-27, the Terminal Runner workflow has `workflow_dispatch` and no schedule, while TerminalHub can also request dispatch on an authenticated mailbox event. Do not infer manual-only behavior from the YAML trigger list. This runbook update does not authorize a manual dispatch or a change to runner behavior. For incident classification, safe containment, and rollback boundaries, see [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md). For backup/restore boundaries and the zero-cost design, see [BACKUP_AND_RESTORE_STRATEGY.md](BACKUP_AND_RESTORE_STRATEGY.md). A workflow reported `active` means enabled/registered, not that a job is currently executing.
4. Start DW only through an already-approved, zero-cost GitHub/Codespaces procedure. Confirm the process is actually running, then exercise a real request/response and verify correlation/persistence. CI green alone is insufficient.
5. Verify DW reads the roadmap and correctly resolves the authorized objective, dependencies, task status, and evidence. Do not alter execution authorization metadata just to make the status appear consistent.
6. Verify actual model inference in the available GitHub/Codespaces runtime. Record provider/model identity and actual output. Evaluate reasoning/coding quality, instruction following, consistency, error handling, latency, and resource use. Mark mock/canned/fixture output explicitly; it cannot pass the model-quality gate.
7. Verify Memory Service and engineering pipeline behavior. Keep local/hosted persistence claims separate and disclose ephemeral storage.
8. Continue the authorized phase until its acceptance gates are met. Android/device acceptance is deferred to one consolidated final campaign.

## Terminal Runner state and queue caveat (audited 2026-12-27)
The current workflow is registered active and declares `workflow_dispatch` only; no schedule is configured and the mailbox job is not guarded by `if: false`. This does not mean manual dispatch is the only dispatch path: the Cloudflare `TerminalHub` can call GitHub's workflow-dispatch API when an authenticated mailbox message arrives. Current source applies a 10-second dispatch cooldown and the runner claims at most three messages per invocation. No scheduled recovery path was found, so bursts or failed dispatches may leave backlog until another trigger. Seven runner workflow-dispatch runs were reported successful during the 2026-12-27 test campaign; their logs were not inspected in this audit.
The owner confirmed on 2026-12-27 that Terminal Runner remains active and event-driven on authenticated owner mailbox events. This runbook records the selected policy; it does not authorize manual dispatch, disablement, reactivation, workflow edits, schedule changes, claim-limit changes, or changes to authentication/permissions. Obtain separate owner approval before changing the existing runner behavior.
