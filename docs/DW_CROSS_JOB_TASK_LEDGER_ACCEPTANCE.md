# DW cross-job task-ledger acceptance

This opt-in workflow proves persistence across **two distinct GitHub-hosted
Actions jobs**. Job 1 creates a synthetic task, completes it, and writes its
snapshot through the normal authenticated `MemorySyncClient` to the DW D1
snapshot endpoint. Job 2 starts on a fresh hosted runner, fetches that snapshot
through a new authenticated HTTPS request, and restores it into a newly-created
SQLite task ledger. It verifies status, evidence, and attempt count.

## Isolation requirement

Do not point this test at the normal owner/mailbox installation. It writes the
latest task-ledger snapshot for the installation it authenticates as.

Before enabling the workflow, provision a **dedicated acceptance-only
installation** in the DW D1 database. Its installation row must have:
- a unique installation ID used only for this test;
- a dedicated synthetic owner ID;
- `status = 'active'`;
- `token_sha256` equal to the SHA-256 digest of a newly generated,
  acceptance-only installation token.

Do not reuse the production installation ID or token. The test uses the
existing Worker's authenticated snapshot API and encryption keyring; it does
not create or modify Worker deployments, schemas, encryption keys, or
production mailbox messages.

## GitHub Actions configuration

Add these repository Actions secrets, all scoped to the dedicated acceptance
installation:

- `DW_ACCEPTANCE_GATEWAY_URL`: HTTPS origin of the DW Memory Worker.
- `DW_ACCEPTANCE_INSTALLATION_ID`: the dedicated installation ID.
- `DW_ACCEPTANCE_INSTALLATION_TOKEN`: its raw installation token.

Then add repository Actions variable
`DW_CROSS_JOB_ACCEPTANCE_ENABLED=true`.

The workflow is intentionally skipped until that variable is enabled. It can
run from `workflow_dispatch` or on pull requests touching the snapshot client,
task ledger, harness, or workflow. Its concurrency group serializes runs so
the single latest-snapshot slot on the acceptance installation is not raced.

## Pass criteria

- Job 1's authenticated snapshot write succeeds using compare-and-swap.
- Job 2 runs on a different GitHub-hosted runner and retrieves the same
  snapshot version from D1 (not from an Actions artifact).
- A fresh local ledger restores the synthetic task as `completed`, preserving
  its evidence reference and attempt count.
- No local database, artifact, or runner filesystem is shared between jobs.

A skipped workflow means the dedicated acceptance installation has not been
enabled/configured; it is **not** evidence that cross-job persistence passed.
