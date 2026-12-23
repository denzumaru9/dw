# Public Development and Memory Privacy Policy

## Repository visibility during development

- Keep `denzumaru9/dw` public while DW is being built.
- Public visibility is intentional and must not be treated as a development blocker.
- Normal CI, scheduled/manual engineering runs, branch creation, and PR workflows must not require the repository to be private.
- Do not change visibility during development.
- When DW is formally judged ready for operational use, changing the repository from public to private becomes a required readiness checklist item.

## Data that must remain private

Repository visibility never relaxes data-protection requirements. Never commit, push, publish, or upload these items to public branches or artifacts:

- SQLite memory databases and snapshots.
- SQLite WAL/SHM sidecar files.
- Tokens, API keys, credentials, private keys, or session material.
- User data, private context, or other non-public operational records.

Keep runtime memory under the ignored `.dw/` directory. CI uses runner-local ephemeral memory; do not upload it as a public artifact. Because hosted runners are ephemeral, continuity of SQLite memory between separate workflow runs is not guaranteed by this mode.

## Local durable memory

The external runner stores its SQLite journal and review artifacts outside the target checkout under `~/.dw/targets/`. It applies owner-only directory/file permissions where supported, rejects a symlink at the database/report path, uses WAL with FULL synchronous mode, and verifies the append-only hash chain before historical outcomes enter model context. This provides continuity across local runs on the same machine. The machine owner remains responsible for full-disk encryption, OS account security, backups, and retention.

Hosted GitHub runners are disposable. Their local SQLite memory is intentionally ephemeral; no hosted cross-run continuity is claimed or simulated. A private external persistence service, access credentials, encryption/key management, retention, and recovery policy must be configured before hosted memory can be considered durable. Do not put the encryption key in the repository or commit memory to a public branch.

## Optional durable memory

`dw_engine/github_memory.py` is an optional transport for storing a compressed SQLite snapshot on a Git branch. It is not part of the standard autonomous workflow. Its private-repository guard must remain in place: it must refuse both restore and save when the repository is public. Do not remove this guard merely to make the public development workflow run.

If durable cross-run memory becomes necessary before repository privatization, implement and review a separate encrypted/private persistence backend. Do not store plaintext SQLite snapshots in public branches, releases, caches, or artifacts.

## DW self-modification boundary

The prohibition covers the entire DW checkout, including src/, app/, lib/, and scripts/; path naming cannot turn a DW-owned repository into an external target. The worker refuses generation and execution when its selected root is the DW repository. External targets must be explicitly selected with the workflow CLI --root argument. High/critical-risk changes remain blocked inside the worker.

The public repository policy does not grant DW permission to modify itself. DW may inspect and diagnose its own code, but may not generate/apply/commit changes to its own implementation, security controls, policies, identity, CI, tests, documentation, or runtime protections. Only a separate, explicitly owner-authorized external engineering process may maintain DW.

## Operational readiness

Before DW is declared ready to run operationally:

1. Confirm memory persistence uses a private or properly encrypted backend.
2. Confirm no sensitive memory artifacts or credentials are present in public repository history; history cleanup, if needed, is an owner-controlled operation.
3. Change repository visibility from public to private.
4. Preserve the prohibition on DW self-modification unless the owner separately authorizes a specific change.

## Temporary GitHub runner hold and execution order (2026-12-23)

The owner has instructed that DW Terminal Runner remain disabled/not run during the current GitHub-first foundation work. Do not dispatch it or enable scheduled processing without separate explicit approval. A read-only GitHub API check currently reports the workflow as `active` and its YAML still contains a five-minute schedule; this means the workflow appears enabled/configured, not that a job is executing. Treat the mismatch as unresolved and do not claim the workflow is disabled at the GitHub level until verified.

Before Android/device testing, prove the DW runtime, real request/response, roadmap/task orchestration, actual model inference quality, Memory Service, and engineering pipeline in GitHub/Codespaces. Android/device acceptance is one consolidated final-stage campaign. Hosted runner memory must not be described as durable unless a private/encrypted persistence backend has been explicitly configured and verified.
