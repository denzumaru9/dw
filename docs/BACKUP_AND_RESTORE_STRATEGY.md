# DW Backup and Restore Strategy

Status: design and evidence register only. No backup target is configured by this document, and no data is uploaded, copied, restored, or overwritten.

## 1. Current verified boundary

- DW has local encrypted SQLite backup support using owner-local key material and authenticated encryption. The backup/restore acceptance completed so far used only isolated `tesdw` with dummy data.
- A local backup snapshot in the private owner state directory was created during the Phase 5 implementation work. Its path, key, and contents are intentionally not recorded in repository documentation.
- Cloudflare D1 has a seven-day recovery retention window. This is provider recovery retention, **not an independent backup**.
- Cloudflare R2 is in the same provider/account boundary as D1 and therefore must not be described as an independent off-provider backup.
- No independent off-provider backup target, scheduled backup job, backup SLA, RPO, or RTO is currently proven.
- No restore or overwrite has been performed against the primary DW repository database or hosted D1 data.

## 2. Zero-cost design goals

1. Keep all backup payloads encrypted before they leave the owner-controlled device/runtime.
2. Keep the encryption key separate from the backup payload. Never store the MEK, passphrase, token, or recovery secret in the repository, workflow logs, or the same storage object as the backup.
3. Use an owner-controlled storage medium that already exists and has no new recurring charge. If no suitable independent medium exists, keep the backup status `BLOCKED`; do not silently substitute same-provider retention.
4. Do not auto-upload owner data. Any future transfer requires an explicit owner-selected destination, retention period, and authorization.
5. Keep a small non-secret manifest with schema version, snapshot format, creation time, byte size, SHA-256 digest, and backup identifier. Do not include owner message bodies or key material.
6. Preserve at least one prior known-good encrypted snapshot until the new snapshot has been independently verified.

## 3. Candidate storage options

| Candidate | Cost expectation | Independence | Current decision |
|---|---|---|---|
| Existing owner-controlled offline storage (for example, an already-owned removable drive) | Rp0 incremental if already owned | Independent of GitHub/Cloudflare when physically separate | Preferred design candidate; owner must select and approve the exact medium |
| Local encrypted copy in a separate owner-controlled device/profile | Rp0 incremental if existing storage is available | Better than a single Codespace, but not independent if same device/account failure domain | Secondary copy only; not a sole backup |
| Cloudflare R2 | May fit provider free-tier limits | Same provider/account failure domain as D1 | Not an independent backup; no upload authorized |
| GitHub repository or workflow artifact | May fit free limits but subject to retention and account policy | Same GitHub control plane and repository/account boundary | Not selected; never place owner backups in the public DW repository |
| New external cloud storage | Unknown and may introduce cost/provider dependency | Potentially independent | Not approved; do not create/connect a paid or new provider |

## 4. Backup creation procedure (future owner-approved operation)

1. Confirm the exact source database and owner scope. Do not include unrelated users, credentials, tokens, or temporary files.
2. Use the application's SQLite-consistent encrypted backup path; do not copy a live database file without its supported snapshot procedure.
3. Verify the backup authentication tag and SHA-256 digest locally before transfer.
4. Write the encrypted payload and non-secret manifest to the owner-selected independent medium. Keep the MEK separate.
5. Read the payload back from that medium and verify its digest again. A successful write without read-back verification is not a verified backup.
6. Record only the backup identifier, schema version, timestamp, byte size, digest, and verification result in the private owner record. Do not publish the path or payload.
7. Retain the previous known-good snapshot until the new one passes a restore test on an isolated target.

## 5. Restore and validation procedure

- Restore acceptance remains limited to isolated `tesdw` with dummy data unless the owner separately authorizes another exact target.
- Before restore, verify the manifest, digest, authenticated encryption tag, key ID, schema compatibility, and source/target identity.
- Restore into a new isolated database or directory; never overwrite the primary DW database or hosted D1 during a drill.
- Verify record counts, owner/install scoping, journal/hash-chain integrity, checkpoint continuity, and application readback.
- Test failure cases using dummy data: wrong key, altered ciphertext, truncated payload, unsupported schema, and interrupted restore. The expected result is fail-closed without replacing the prior valid target.
- Only after isolated acceptance may the owner consider a live restore. A live D1/production restore requires a separate approval naming the exact dataset, recovery point, target, rollback plan, and operator.

## 6. Key custody and recovery

- The owner-local MEK must not be committed, printed, uploaded with the backup, or placed in the same storage account/object.
- A key-recovery method must be selected and tested separately from the data-backup method. Losing the MEK can make an otherwise intact backup unrecoverable.
- No automated key escrow, secret rotation, external vault, or new credential integration is configured by this document.
- If the owner cannot retain the key safely in a separate existing zero-cost location, the backup design remains `BLOCKED` rather than weakening encryption.

## 7. Recovery objectives and current blockers

| Item | Current status |
|---|---|
| Encrypted local backup format | Implemented; isolated dummy-data tests passed |
| Independent off-provider destination | BLOCKED — owner has not selected/authorized a target |
| Automated scheduled backup | Not configured; no schedule authorized |
| RPO / RTO | Not defined; owner decision required |
| Read-back verification on independent medium | Not run |
| Restore drill on independent medium | Not run |
| Live primary DW or hosted D1 restore | Not authorized and not run |
| D1 seven-day recovery retention | Available as provider retention; not independent backup |

## 8. Approval boundary

This document authorizes no data movement or mutation. Separate explicit owner approval is required before selecting/connecting an external destination, enabling scheduled backup, reading or exporting hosted owner data, changing retention, provisioning credentials, or restoring/overwriting any primary DW or D1 data.
