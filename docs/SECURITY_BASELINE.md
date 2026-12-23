# DW Security Baseline

## Trust boundaries

- The owner-authenticated Android Terminal is a message client, not a remote shell.
- The Gateway authenticates and authorizes installation requests. The local DW Runtime is the only trusted adapter boundary for repository and memory operations.
- ENCEP and DW remain separate repositories and resource domains. DW does not inspect, modify, repair, or commit its own repository.
- Model output, retrieved knowledge, media metadata, repository files, and remote responses are untrusted data.

## Required controls

- Zero-cost policy: no paid services, subscriptions, hosted inference fallback, or automatic upgrades.
- Least privilege: unknown Brain operations fail closed; repository writes, merge, deploy, secret access, and worker modification are not granted by capability registration.
- Owner approval: high/critical risk work, protected paths, production writes, deployments, and privilege changes require their own explicit authorization.
- Secrets: never print, log, request, or paste secrets into chat. Keep credentials in trusted GitHub/Cloudflare secret stores.
- Local persistence: engineering journal is hash-chained; task ledger and knowledge store use private filesystem permissions. Knowledge storage is not encrypted at rest.
- Android: owner token and pending outbox use Android Keystore AES-GCM; app backup is disabled. Invalid ciphertext is preserved and surfaced, not silently overwritten.
- Media: explicit owner consent, MIME/size/digest checks; only local UTF-8 text/Markdown extraction is implemented. Unsupported processors remain unavailable.
- Observability: do not use Cloudflare logs/traces under the current cost/security policy. Health reports are local-only and must state unknowns.

## Known limitations

- Local inference configuration does not prove that a model process is running or responsive.
- Android round-trip, offline delivery, notifications, and device-specific behavior remain unaccepted until device tests are authorized.
- D1 seven-day recovery retention is not an independent off-provider backup. No independent paid backup is permitted.
- SQLite file permissions and secure-delete do not provide encryption at rest or guarantee erasure from backups, snapshots, or flash remanence.
- Remote Worker, D1, Durable Object, and hosted runner health cannot be inferred from local diagnostics.

## Incident handling

1. Stop the affected workflow; do not retry destructive or high-risk operations.
2. Preserve non-secret request IDs, commit SHAs, timestamps, and bounded diagnostic types.
3. Rotate credentials only through trusted provider interfaces and explicit owner authorization.
4. Restore only from an owner-approved recovery point; verify integrity before resuming.
5. Record impact, containment, recovery evidence, and remaining unknowns in WORK_LOG.md.
