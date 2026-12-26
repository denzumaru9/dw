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

## Memory and recovery
- Report actual storage and encryption state; do not overstate protections.
- /forget may remove active knowledge rows and truncate local WAL but cannot guarantee erasure from backups/snapshots or storage remanence.
- Accepted D1 recovery retention is seven days; it is not independent off-provider backup.
- Never perform restore, migration, D1/DO write, rollback, or destructive cleanup without specific owner approval.
- Prepare recovery plan/evidence first; apply only after approval, then verify integrity and service function.

## Change, test, and merge controls
- Work lanes may proceed in parallel only within the currently authorized phase and implementation queue, where contracts, dependencies, ownership and approved scope allow. Phases remain ordered; do not start a later phase ahead of the execution authority.
- Critical paths get automated tests on each relevant change; noncritical paths use staged risk-based tests. Integration/regression/E2E are required at relevant integration and acceptance gates.
- Integration coordinator reviews every lane result; critical work also requires second-specialist cross-check.
- DW self-code changes require approved scope; P is not blanket permission. Iterative fixes/retests are allowed inside approved scope only.
- PR preparation/review may be parallel. Merge one PR at a time after its acceptance gates and required authorization; verify main after every merge and rebase/check next PR against current main.
- Merge never authorizes production deployment, security response, destructive actions, paid services, secret changes, or ENCEP resource changes.
- Repository remains public during development, but sensitive data/secrets must be protected from the start. Privatisation only after readiness evidence and specific authorization.
- Record exact SHA, evidence, status, blockers, approvals and unresolved limitations.

## Operational readiness
DW may self-declare Operationally Ready only with evidence for roadmap acceptance, functioning integrated components, required tests/no critical blockers, security/access, backup/recovery, monitoring, protected audit log, stable Android communication, independence from ChatGPT/Codespaces, current docs/runbooks, retrievable evidence/SHAs, Rp0, DW/ENCEP isolation, and honest capability status. Readiness does not authorize deployment.

## GitHub/Codespaces-first verification sequence

This is the current operating order. Do not start with Android/device testing.

1. Read `PROJECT_RULES.md`, `ROADMAP.txt`, `roadmap_execution.json`, and the latest relevant `WORK_LOG.md` entry. If phase definitions and execution metadata conflict, stop phase selection and record the mismatch; do not guess the active phase.
2. Record repository default branch, exact HEAD SHA, open PRs, changed paths, required checks, and relevant workflow metadata. An open PR is not automatically the active phase.
3. Inspect workflow enabled/disabled metadata separately from YAML triggers and run history. Do not dispatch or enable DW Terminal Runner while the owner instruction is to keep it disabled. A workflow reported `active` means enabled/registered, not that a job is currently executing.
4. Start DW only through an already-approved, zero-cost GitHub/Codespaces procedure. Confirm the process is actually running, then exercise a real request/response and verify correlation/persistence. CI green alone is insufficient.
5. Verify DW reads the roadmap and correctly resolves the authorized objective, dependencies, task status, and evidence. Do not alter execution authorization metadata just to make the status appear consistent.
6. Verify actual model inference in the available GitHub/Codespaces runtime. Record provider/model identity and actual output. Evaluate reasoning/coding quality, instruction following, consistency, error handling, latency, and resource use. Mark mock/canned/fixture output explicitly; it cannot pass the model-quality gate.
7. Verify Memory Service and engineering pipeline behavior. Keep local/hosted persistence claims separate and disclose ephemeral storage.
8. Continue the authorized phase until its acceptance gates are met. Android/device acceptance is deferred to one consolidated final campaign.

## Runner discrepancy recorded 2026-12-23
The owner says DW Terminal Runner was disabled. The read-only GitHub workflow endpoint returned state `active`, and the workflow YAML still declares a five-minute schedule plus manual dispatch. This is a discrepancy between owner intent and repository workflow metadata, not proof of an executing job. Do not dispatch, enable, or modify the workflow as a workaround. Confirm the intended disabled mechanism before relying on it or claiming it is disabled in GitHub.
