# DW Incident Response and Rollback Runbook

Status: operational procedure draft, source-grounded 2026-12-27.  
Scope: GitHub/Codespaces runtime, local inference, Cloudflare Gateway/D1/TerminalHub, Android Terminal, and repository CI.

**Safety rule:** preserve evidence first. Do not expose credentials or message bodies, disable a security control to restore availability, or perform production/destructive recovery without separate explicit owner approval.

## 1. Incident handling sequence

1. **Classify.** Record the affected component, first observed time, user impact, and whether confidentiality, integrity, or availability may be affected.
2. **Contain safely.** Stop the affected non-production job or local process if safe. Do not manually dispatch Terminal Runner or alter workflow triggers, revoke credentials, change branch protection, deploy, or write/restore hosted data unless the owner explicitly authorizes that action. The existing authenticated owner-mailbox event path remains enabled under the owner's event-driven policy.
3. **Preserve evidence.** Record repository commit SHA, workflow/run/job IDs, request ID, status/error code, timestamp, and relevant non-secret configuration names. Never record token values, HMAC keys, message bodies, model prompts, or private owner data.
4. **Diagnose read-only first.** Use CI logs, local health/readiness, source/configuration, and request IDs. Distinguish CI/build success from a live runtime or hosted-data acceptance.
5. **Recover within the approved boundary.** Prefer a code revert through a normal PR or a local process restart. Use dummy data and isolated test databases for restore drills.
6. **Verify.** Re-run the narrowest relevant regression first, then one consolidated validation bundle. Do not repeat broad builds or benchmarks without a reason.
7. **Close out.** Record impact, containment, recovery evidence, unresolved risks, owner decisions, and follow-up work in `WORK_LOG.md`. Do not change `accepted_phases` or phase status without evidence-backed acceptance.

## 2. Severity guide

| Severity | Examples | Response boundary |
|---|---|---|
| SEV-1 | Suspected credential disclosure, cross-owner data exposure, unauthorized production write, corrupted owner data | Stop affected activity; preserve metadata; notify owner immediately. No self-directed credential rotation, production rollback, or restore. |
| SEV-2 | Gateway auth/rate-limit failure, D1 integrity mismatch, repeated runner dispatch failure, unexplained mailbox backlog | Read-only diagnosis; preserve request/run IDs; owner approval before workflow, secret, or hosted-data changes. |
| SEV-3 | Local inference process failure, Android outbox retry delay, CI test regression, stale documentation | Diagnose locally; keep data intact; fix through one scoped PR and exact-head CI. |

## 3. Component playbooks

### Gateway authentication and rate limiting

- `401`/`403`: inspect the error code and request ID; verify installation status and key ID metadata without reading or printing token values. Do not weaken HMAC, timestamp, nonce, or owner/install checks.
- `409 gateway_nonce_replayed`: treat as a replay or duplicate request. Preserve request ID and timestamp; do not disable nonce checks.
- `429`: treat as rate-limit enforcement. Do not raise limits or bypass the limiter to make a test pass.
- `503 rate_limiter_unavailable`: the system is intentionally fail-closed. Check binding/configuration and provider health through approved read-only evidence. Do not switch to allow-all behavior.
- If a secret may have leaked, stop using it and ask the owner to authorize rotation through the provider's secure interface. Never paste the secret into an issue, PR, chat, or log.

### Terminal mailbox and runner backlog

- Current runner model is event/manual-dispatch on an ephemeral GitHub-hosted runner, not a persistent service.
- TerminalHub has a 10-second dispatch cooldown; one invocation claims at most three messages; there is no scheduled recovery path.
- Preserve pending mailbox rows and request IDs. Do not delete messages or repeatedly dispatch to drain backlog.
- A burst, cooldown, or failed dispatch can leave messages pending until another trigger. Record the backlog size/time through approved metadata only.
- Manual dispatch, runner hold/reactivation, schedule changes, claim-limit changes, and workflow behavior changes require explicit owner approval.

### Local inference and Codespaces runtime

- Verify the local process, loopback endpoint, configured model path, model identity/hash, timeout, and resource availability. Keep inference bound to loopback.
- Keep external AI fallback disabled unless the owner explicitly authorizes a separate test. Do not trigger model benchmarks without the explicit `uji` instruction.
- Do not auto-download model weights or enable paid infrastructure as a recovery shortcut. If a model is absent, report `BLOCKED` and use the approved zero-cost bootstrap procedure.
- Distinguish endpoint readiness from an actual request/response and from model-quality acceptance.

### D1 integrity, memory, and restore

- Preserve the integrity error, request ID, checkpoint/event cursor, and non-secret schema metadata. Do not run repair or restore against the primary DW database or hosted D1 during diagnosis.
- D1 seven-day recovery retention is not an independent backup. Cloudflare R2 is a D1-separate copy but shares the Cloudflare provider/account failure domain; do not describe it as provider-independent.
- Restore acceptance remains limited to isolated `tesdw` with dummy data unless the owner separately approves another exact target and recovery point.
- Verify ciphertext/authentication, hash-chain/checkpoint integrity, owner/install scope, and record counts on the isolated copy before any later owner decision.
- Never overwrite the primary DW database, D1, or Durable Object state as a diagnostic step.

### Android Terminal and offline outbox

- Logout cancels queued inbox/outbox work and clears the locally stored owner token, but encrypted pending outbox messages are retained. A network request already in flight may still complete.
- If delivery is delayed, re-authenticate through the normal owner flow and allow the unique WorkManager retry path to resume. Stable message IDs are the deduplication boundary.
- Do not clear app data, uninstall the app, delete encrypted queue files, or invalidate Android Keystore keys as a troubleshooting shortcut; that may destroy pending messages.
- Background inbox refresh is periodic/best-effort while the Activity is stopped. Foreground entry cancels that background work. Force-stop and OEM battery policy can delay execution.
- Notifications are generic and do not include message bodies. If notification permission is denied, inspect message history in the app rather than changing notification privacy.
- Signed release is blocked until owner-controlled signing integration and keystore material are separately authorized and securely supplied.

### CI or workflow supply-chain incident

- All 65 workflow action references across 18 workflow files are pinned to verified commit SHAs. Python/npm dependency locking remains incomplete.
- Preserve the exact workflow run, job, action SHA, and failing step. Do not copy environment dumps or secret-bearing logs into reports.
- A suspected compromised action or workflow is an owner-gated incident. Do not silently change permissions, disable required jobs, alter triggers, or bypass checks.
- For an ordinary code regression, revert through a normal PR with exact-head checks. Do not force-push `main` or rewrite history.

## 4. Rollback boundaries

| Change type | Safe default | Owner approval required |
|---|---|---|
| Local Codespaces process/config | Stop process; restore prior local non-secret config | Any credential, hosted endpoint, or external-provider change |
| Repository code/docs | Revert with a scoped PR and CI | Protected-path, auth/crypto, privilege, or destructive change |
| GitHub workflow action pin | Revert via PR if the pinned action is incompatible | Trigger, permission, runner behavior, or CI privilege change |
| Cloudflare Worker | Read-only diagnosis and readiness check | Any deploy, rollback, binding/secret change, or production write |
| D1/DO data | Read-only integrity inspection | Any mutation, restore, overwrite, purge, or migration against hosted owner data |
| Android app state | Re-authenticate; preserve encrypted outbox | Clearing app data, deleting queue, key invalidation, or signed release |

## 5. Cloudflare R2 backup incident notes

- R2 object existence is not proof of a valid backup. Verify manifest schema, ciphertext digest, authenticated-encryption tag, key ID, object version/identifier, and read-back result.
- Never place the MEK, passphrase, gateway token, or recovery secret in R2 alongside ciphertext or in object metadata.
- A missing bucket binding, unknown free-tier headroom, quota error, or failed read-back must fail closed: retain the local encrypted snapshot and do not delete the previous known-good copy.
- R2 and D1 share a Cloudflare provider/account failure domain. If Cloudflare account/provider availability is the incident, R2 is not an independent recovery path.
- Proposed RPO <= 24 hours and RTO <= 4 hours are unverified targets only. Record actual last verified snapshot age and measured restore duration before making an availability claim.

## 6. Required incident record

Record only:

- incident ID and severity;
- component and environment;
- source commit SHA and relevant workflow/run/job IDs;
- UTC timestamp, request ID, status/error code, and non-secret diagnostic category;
- impact and affected owner/install scope, without message contents;
- containment/recovery actions and their authorization source;
- verification tests and exact outcomes;
- unresolved risks and next owner decision.

Do not include bearer tokens, HMAC secrets, private keys, keystore passwords, message bodies, model prompts, personal data, or full environment dumps.

## 7. Current unresolved owner decisions

- Whether to enable branch protection and required checks on `main`.
- Terminal Runner policy: remains active and event-driven on authenticated owner mailbox events, as confirmed by the owner on 2026-12-27. No scheduled recovery exists. Any change to hold state, dispatch behavior, schedule, claim limits, or workflow configuration requires separate owner approval.
- Cloudflare R2 has been selected as the D1-separate copy; bucket binding, quota check, upload, read-back, and restore still require separate execution approval and verification.
- Whether to authorize signing integration and supply owner-controlled Android release keystore material.
- Whether to authorize any live hosted D1 restore, production deployment, or paid/provider change.

Until those decisions and their evidence exist, retain the current fail-closed controls and keep Phase 8 `IN_PROGRESS`.
