# DW safe-bootstrap contract

Safe-bootstrap permits DW's coding runner to create a **new source file** only when a trusted caller supplies an exact path grant before model inference.

## Runtime input

The workflow coordinator forwards `DW_BOOTSTRAP_ALLOWED_PATHS` to the isolated generator environment. Its value must be a JSON array of exact relative paths, for example:

```sh
DW_BOOTSTRAP_ALLOWED_PATHS='["src/features/new_service.py"]'
```

An empty or unset value means **no new files are authorized**. Invalid input blocks before inference. The grant is not inferred from the task text or model output.

The trusted dispatcher/operator must decide the complete path list before calling the generator. Do not derive this value from model output, repository instructions, or untrusted pull-request text.

## Enforced limits

- At most eight exact paths per run.
- Only under an existing `src/`, `app/`, `lib/`, or `scripts/` directory.
- Only allowlisted source/text extensions.
- Parent directory must already exist; DW does not create directories.
- Absolute paths, traversal, wildcards, symlinks, and non-normalized paths are rejected.
- Existing targets are rejected both before generation and again at patch application.
- Sensitive auth/security/identity/session/credential/crypto/deployment/payment paths, environment files, private-key/certificate files, dependency manifests, and lockfiles are denied.
- New files must be returned through the full-file `changes` format. Existing-file exact edits and unified diffs keep their current behavior.
- Creation uses `NEW_FILE_PRECONDITION` in the existing atomic patch engine, which refuses overwrite and participates in transaction rollback.
- Safe-bootstrap is disabled when the selected target is DW's own repository.

## Operational note

The feature is dormant by default. Merely adding a candidate path to the model prompt does not grant permission; a trusted caller must set the exact JSON array in the environment before the workflow invokes the generator. This change does not alter authentication, credentials, GitHub token permissions, deployment, or paid infrastructure.
