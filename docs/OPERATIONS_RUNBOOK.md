# DW Operations Runbook

## Readiness versus health

- /health reports local repository boundary, journal integrity, filesystem permissions, local inference configuration, and known processor limits.
- A configured model URL is not proof that the model process is healthy.
- Remote Worker/D1/DO/Actions status is unknown unless separately checked through an approved, cost-safe procedure.
- Never use Cloudflare logs/traces as a default diagnostic.

## Safe startup

1. Use the repository's documented local start procedure.
2. Confirm the owner-authenticated Terminal connection without exposing token values.
3. Check /health and /status; retain only non-secret output.
4. Do not enable external inference fallback or paid services to clear a readiness warning.

## Queue and message recovery

- Android outbox messages have stable IDs; retry uses the same ID for gateway deduplication.
- HTTP 429 and transient server/network errors may retry with WorkManager exponential backoff; retry count is platform-managed, not a fixed application cap.
- Permanent 4xx, invalid token, invalidated Keystore key, or unreadable ciphertext require owner intervention.
- Do not clear app data or encrypted outbox before the owner understands that pending messages may be lost.

## Memory and recovery

- Knowledge content is local, permission-protected, and not encrypted at rest.
- /forget removes active knowledge rows and truncates the local WAL, but cannot guarantee erasure from backups/snapshots or storage remanence.
- The accepted D1 recovery retention is seven days; this is not an independent off-provider backup.
- Never perform a restore, migration, D1/DO write, or destructive cleanup without specific owner approval.

## Change and release controls

- One roadmap phase per PR; keep phase PRs sequential and allow at most one active roadmap PR.
- **Merge gate:** merge is pre-authorized only after DW is demonstrably ready for operational use. Verify reproducible evidence for security, stability, recovery, Android communication, memory/privacy, and operational procedures; also verify zero-cost compliance, DW/ENCEP isolation, exact PR scope, required checks, and repository protections. A green CI or implementation-complete status alone is insufficient. If any hard gate is failed or unknown, do not merge.
- Keep repository visibility public during development. Once operational readiness is established, privatization is a required readiness checklist action; do not change visibility before that point.
- Merge permission does not authorize deployment, production writes, D1/DO changes, secret changes, privilege expansion, paid services, destructive operations, or ENCEP resource changes. Each remains subject to its own authorization.
- Record the exact commit SHA, readiness evidence, unresolved limitations, and merge result for any accepted operational change.
