# DW Operations Runbook
**Status: Aturan disetujui; perubahan dokumentasi berada di PR dan belum merge.**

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
- All roadmap phases/lanes may proceed in parallel where contracts, dependencies, ownership and approved scope allow.
- Critical paths get automated tests on each relevant change; noncritical paths use staged risk-based tests. Integration/regression/E2E are required at relevant integration and acceptance gates.
- Integration coordinator reviews every lane result; critical work also requires second-specialist cross-check.
- DW self-code changes require approved scope; P is not blanket permission. Iterative fixes/retests are allowed inside approved scope only.
- PR preparation/review may be parallel. Merge one PR at a time after its acceptance gates and required authorization; verify main after every merge and rebase/check next PR against current main.
- Merge never authorizes production deployment, security response, destructive actions, paid services, secret changes, or ENCEP resource changes.
- Repository remains public during development, but sensitive data/secrets must be protected from the start. Privatisation only after readiness evidence and specific authorization.
- Record exact SHA, evidence, status, blockers, approvals and unresolved limitations.

## Operational readiness
DW may self-declare Operationally Ready only with evidence for roadmap acceptance, functioning integrated components, required tests/no critical blockers, security/access, backup/recovery, monitoring, protected audit log, stable Android communication, independence from ChatGPT/Codespaces, current docs/runbooks, retrievable evidence/SHAs, Rp0, DW/ENCEP isolation, and honest capability status. Readiness does not authorize deployment.
