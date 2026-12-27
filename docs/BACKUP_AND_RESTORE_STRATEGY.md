# DW Backup and Restore Strategy

Status: owner-selected Cloudflare R2 copy; implementation and operational verification pending. This document does not configure a bucket, bind credentials, upload data, or perform a restore.

## 1. Selected destination and honest independence boundary

- **Selected medium:** Cloudflare R2 as a separate object-storage copy from the primary Cloudflare D1 data service.
- R2 and D1 are separate Cloudflare services, but remain within the same provider/account failure domain. This design can help against D1-specific logical corruption, accidental deletion, or database-level failure when a previously verified object remains intact. It does **not** protect against Cloudflare-wide outage, account suspension/compromise, account deletion, or loss of credentials affecting both services.
- Therefore this is a **D1-separate backup copy**, not an independent off-provider backup.
- R2 is not yet configured: no bucket binding, object write, read-back, quota check, or restore drill has been performed.
- Existing Cloudflare D1 seven-day recovery retention remains provider retention, not a separate backup.
- The already implemented encrypted SQLite backup format and owner-local MEK are the starting point. No plaintext owner data or key material may be uploaded.

## 2. Data and key boundaries

1. Encrypt the SQLite-consistent backup locally before transfer. R2 must receive ciphertext only.
2. Keep the MEK outside R2 and outside the backup object. No key escrow or automatic key provisioning is included.
3. Use a non-secret manifest containing only backup ID, schema/format version, creation time, ciphertext byte size, SHA-256 digest, key ID, and verification state. Do not include message bodies, tokens, prompts, or personal data.
4. Use immutable/versioned object keys or object-locking only if supported by the selected R2 plan and explicitly configured; no such retention property is currently verified.
5. Do not delete the prior known-good object until the new object has passed read-back digest verification and isolated restore acceptance.
6. Upload must fail closed when the R2 binding is absent, quota/cost headroom is unknown, the object exceeds the configured cap, or verification fails. Do not silently fall back to D1 or GitHub artifacts.

## 3. Quota and capacity evidence

| Boundary | Current evidence | Status |
|---|---|---|
| Request body | Source limit 1 MiB | Implemented |
| Serialized response | Source limit 1 MiB; exact and over-limit regression added in this batch | CI pending |
| Query string | Source limit 2 KiB | Implemented |
| Memory event batch | Source limit 100 events | Implemented |
| Memory download page | Source limit 50 records | Implemented |
| Terminal history page | Source limit 50 messages | Implemented |
| Terminal text | Source limit 4,000 characters | Implemented |
| Runner dispatch | 10-second cooldown; at most 3 mailbox claims per invocation | Source-audited |
| R2 object capacity / free-tier headroom | Cloudflare account usage and plan quota not inspected | UNKNOWN |
| D1 provider quota / sustained throughput | No load test or provider-usage evidence | UNKNOWN |
| Backup upload/read-back throughput | No R2 object exists to measure | NOT RUN |

The source limits are request/response guardrails, not proof of sustained throughput. Before enabling transfer, measure the encrypted snapshot size locally, verify current R2 free-tier/storage/operation headroom in the owner's Cloudflare account, and set a conservative per-object and total-storage ceiling. If the available free quota cannot be proven sufficient, keep uploads disabled; do not incur charges.

## 4. Recovery objectives (targets, not service commitments)

| Objective | Proposed target | Evidence |
|---|---:|---|
| RPO | <= 24 hours | NOT PROVEN; requires a verified backup cadence and timestamped last-good object |
| RTO | <= 4 hours | NOT PROVEN; requires timed isolated restore and integrity verification |
| Retention | At least one prior verified snapshot plus current verified snapshot | NOT CONFIGURED |
| Backup frequency | Daily target, subject to owner-approved scheduler and quota guard | NOT CONFIGURED |
| Read-back verification | Every uploaded object | NOT RUN |
| Restore verification | Isolated dummy database only until separately approved | tesdw local restore tests passed; R2 restore not run |

These are engineering objectives only. They are not measured results, an SLA, or a claim that automated recovery currently exists. The Runner workflow has no schedule and must not be repurposed as an assumed backup scheduler.

## 5. Transfer and restore procedure (future, gated)

1. Create a consistent encrypted local snapshot using the existing SQLite backup API.
2. Verify the local ciphertext digest and authenticated encryption envelope.
3. Check that R2 bucket binding is present and that account quota/cost headroom has been verified. If not, stop without uploading.
4. Upload ciphertext and a minimal non-secret manifest under a unique backup identifier. Never upload MEK or owner message bodies as metadata.
5. Read the exact object back and verify byte size and SHA-256 digest.
6. Restore only to a new isolated directory/database using the separately held MEK; verify schema, authentication tag, and integrity checks.
7. Preserve previous known-good object until the new snapshot passes the isolated restore test.
8. Record object ID, digest, timestamps, size, and test result in private owner evidence. Do not publish object paths or private data in the public repository.

**Current execution boundary:** no D1 export, hosted owner-data read, R2 upload, binding/secret provisioning, production deployment, or live restore is authorized by the destination selection alone. Those are separate operational actions requiring explicit approval naming the dataset, source, destination, retention, and rollback plan. The currently approved restore drill remains isolated tesdw dummy data.

## 6. Current evidence register

| Item | Status |
|---|---|
| Local encrypted SQLite backup format | Implemented; isolated dummy-data tests passed |
| Cloudflare R2 selected as D1-separate copy | OWNER SELECTED |
| Provider/account-level independence | NOT PROVIDED — same Cloudflare failure domain |
| R2 bucket/binding | NOT CONFIGURED |
| R2 quota and cost headroom | UNKNOWN |
| Encrypted upload | NOT AUTHORIZED / NOT RUN |
| Read-back digest verification | NOT RUN |
| R2 isolated restore drill | NOT RUN |
| RPO <= 24h | TARGET ONLY; NOT PROVEN |
| RTO <= 4h | TARGET ONLY; NOT PROVEN |
| D1 seven-day recovery retention | Provider retention only |
| Live primary DW or hosted D1 restore | NOT AUTHORIZED / NOT RUN |

## 7. Approval and safety boundary

Owner selection of Cloudflare R2 approves the destination choice for design work. It does not authorize bucket creation/configuration, binding or secret provisioning, reading/exporting hosted owner data, uploading real owner data, changing retention, production deployment, or live restore. Keep the system fail-closed until those actions are separately authorized and quota/cost headroom is verified.
