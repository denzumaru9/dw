# Context Recovery Protocol

## Purpose

Keep DW work recoverable across long conversations, runtime restarts, and context-window limits. A checkpoint is durable project state, not proof that the saved state is still current.

## Required checkpoint sections

- `project`: project identity and repository.
- `goal`: current outcome being pursued.
- `roadmap`: active phase, accepted phases, and relevant roadmap state.
- `implementation`: implemented work and remaining implementation.
- `integration`: integration state and dependencies.
- `git`: branch and exact commit SHA.
- `validation`: passed, failed, and pending tests with evidence references.
- `decisions`: explicit owner decisions and constraints.
- `permissions`: approved scope and actions that remain restricted.
- `next_tasks`: ordered next actions and dependencies.
- `unknowns`: facts not yet verified.

## Recovery sequence

1. Load and validate the last checkpoint.
2. Inspect the current repository branch, commit, working tree, and relevant files.
3. Read the current roadmap and execution metadata.
4. Reconcile saved phase and commit with live state.
5. Re-check test and acceptance evidence; do not promote pending checks to passed.
6. If material drift exists, stop automatic continuation and reconcile the checkpoint.
7. Resume only from verified current state and within the recorded approval scope.

## Storage and safety

The default location is `.dw/context/checkpoint.json`. Writes are atomic and owner-readable only (mode 0600). The module rejects traversal, symlink targets, incomplete records, unsupported schema versions, and credential-like fields. Never put secrets, tokens, credentials, private user data, or raw environment dumps in a checkpoint.

## API

Use `save_checkpoint`, `load_checkpoint`, and `recover_checkpoint` from `dw_engine.context_recovery`. The recovery function compares the saved Git commit and active roadmap phase against values freshly observed by the caller. It does not run Git commands, mutate the roadmap, restore files, or bypass approvals.

The module is a persistence and drift-detection foundation. Runtime/dispatcher integration must be added as a separate change with explicit call sites and end-to-end acceptance tests.
