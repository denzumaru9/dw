# DW Standalone Engineering Architecture

## Ownership and self-modification boundary

This repository contains the DW engine, identity, policies, CI, tests, documentation, and runtime protections. The normal external-target workflow must never write into the DW repository. A separate, experimental controlled self-development path is available only when the owner explicitly invokes `--self-development` from the canonical repository's dedicated branch with a clean checkout and local loopback inference. It runs in a detached disposable worktree, enforces the allowlist in `dw_engine/self_development.py`, and exports a patch only. It cannot alter protected control-plane/security paths, credentials, CI, Android, services, deployment, or production configuration; it never applies, commits, pushes, merges, or deploys. See `docs/SELF_DEVELOPMENT.md`.

The worker can operate on an explicitly selected external target checkout. The target must be supplied through the workflow CLI --root argument. The default current working directory is not a sufficient authorization signal: the runtime detects the DW engine checkout and refuses patch generation and execution there. No cross-repository credentials are inherited or created by this mechanism.

## Runtime components

1. **Deterministic Worker** — bounded task execution, exact patch application, path validation, and durable task outcomes.
2. **Repository Context Engine** — indexes only the explicitly selected target checkout and ranks relevant source and test files.
3. **Local Coding Engine** — inventories target languages and tools, runs deterministic analysis, and executes configured validators.
4. **Local Provider Adapter** — optional generation through an explicitly configured loopback model endpoint.
5. **Independent Reviewer** — evaluates the actual target diff in a separate process and requires a separately configured reviewer model.
6. **Recovery Agent** — classifies failures, preserves logs, marks tasks blocked, and prevents unsafe retry loops.
7. **Roadmap Dispatcher** — selects work only from the selected target's roadmap and execution state.
8. **Engineering Memory** — stores bounded task history outside the target's tracked source files when an external memory path is configured.

## External target execution

Use the isolated runner:

```bash
python -m dw_engine.workflow run --root /absolute/path/to/target --task "Implement the requested feature"
```

The target must be an existing clean Git repository root. DW derives a stable private state directory under `~/.dw/targets/<target>-<identity-hash>/`, creates a detached disposable worktree at the target's current HEAD, and executes generation there. The selected checkout is never patched directly. The runner requires an explicit task, never clones a target, never infers a target from model output, and never commits, pushes, opens a PR, or deploys. It exports a patch plus a JSON evidence report only after deterministic validation, quality analysis, and independent review pass. Failed runs are recorded as BLOCKED and the temporary worktree is removed.

The runner passes a strict environment allowlist to generator and reviewer subprocesses. GitHub tokens, cloud credentials, and unrelated process environment variables are not inherited. The local provider remains restricted to an explicit HTTP loopback endpoint. The reviewer uses a separately configured model and receives the actual diff digest, base commit, changed paths, deterministic validation results, and quality findings; its report is rejected if those bindings do not match the live worktree.

The `--memory` option may select an absolute local path; when omitted, SQLite memory is stored in the private target state directory. Relative memory paths are resolved beneath that state directory, never inside the target checkout. The journal uses SQLite WAL, FULL synchronous mode, bounded lock waits, owner-only file permissions where supported, and a verified append-only hash chain. The same local state directory survives later local DW runs.

The hosted GitHub workflow still validates DW but does not run generated patches against the DW repository. Hosted runners are ephemeral, so cross-run memory continuity is local-only until a private external persistence service and its credentials are deliberately selected and configured.

## Provider and network policy

The deterministic engine, repository indexer, task dispatcher, memory store, and acceptance evaluator do not need network access. The optional local model endpoint must be an explicit HTTP loopback URL with a port. Redirects are rejected. No remote hostname, HTTPS endpoint, credentials, or cloud fallback is accepted for the local provider.

The coder and reviewer must have separately configured, distinct model identifiers. Missing reviewer configuration or identical model identifiers is a hard failure; the reviewer never silently falls back to the coder model.

## Repository safety and authorization

- Reject absolute paths, traversal, symlinks, untracked targets, and files outside the explicit task allowlist.
- Require the selected target to be the root of an existing Git repository; nested paths and non-repository directories are denied.
- Reject all writes to the DW engine repository through the normal external-target workflow. The separate self-development runner is the sole exception and requires the dedicated owner invocation, detached worktree, and self-development allowlist.
- Reject ambiguous exact replacements and malformed unified diffs.
- Never alter secrets, credentials, lockfiles, deployment configuration, or security policy through generated patches.
- Authentication, authorization, identity, session, cryptography, permission, RBAC, and security-policy paths are owner-controlled and blocked in worker execution.
- High- and critical-risk worker patches are always blocked. A boolean supplied by a caller or generated task cannot grant high-risk authorization.
- Protected DW control-plane and security maintenance remains outside this experimental self-development worker and requires separate owner authorization.
- Treat missing validators, unavailable infrastructure, timeouts, and failed checks as BLOCKED, never PASS.

## Validation and acceptance

A deterministic PASS proves only the commands actually executed. It is not a claim of product-level correctness. Required deterministic tests and quality checks must pass before a patch is considered validated. Independent review may be configured, but is not a mandatory workflow gate. An unavailable deterministic check is not a pass. Capability tests and benchmarks remain disabled until the owner explicitly issues uji.

## Memory and public development

The DW repository remains public during development. SQLite, WAL/SHM, credentials, tokens, and private user data must never be committed or uploaded as public artifacts. Hosted workflow memory is ephemeral; cross-run continuity is not claimed. The optional GitHub snapshot adapter remains disabled on public repositories. Repository privatization is a readiness action only after DW is judged ready for operational use.

## GitHub CI versus live DW runtime

A GitHub Actions workflow that validates the DW repository is not the DW application/runtime itself. A passing test suite proves only the tests executed against that commit. A workflow's API state `active` indicates it is enabled/registered, not that a job is currently running, that the mailbox runner is processing messages, or that a model is serving inference. Verify process/health, real request/response, task lifecycle, provider/model identity, and actual output quality separately. Do not use mock/canned/fixture output as evidence of real model quality.

The current owner-directed sequence is GitHub/Codespaces runtime and model-quality proof first; Android/device acceptance only in one consolidated final campaign. The owner has asked that DW Terminal Runner remain disabled/not run for now. If GitHub workflow metadata conflicts with that instruction, record the conflict and do not dispatch/enable it.
