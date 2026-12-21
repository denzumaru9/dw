# DW Standalone Engineering Architecture

## Ownership and self-modification boundary

This repository contains the DW engine, identity, policies, CI, tests, documentation, and runtime protections. DW is not allowed to generate, apply, commit, or approve changes to any part of its own repository. The prohibition covers the entire DW checkout, including application-looking folders such as src/, app/, lib/, and scripts/. Only a separate owner-authorized external engineering process may maintain DW itself.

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

Example:

```bash
python -m dw_engine.workflow preflight --root /absolute/path/to/target --memory /secure/path/dw-memory.sqlite
python -m dw_engine.workflow generate --root /absolute/path/to/target --memory /secure/path/dw-memory.sqlite
```

The target checkout must already exist locally and be selected by the owner. The CLI does not clone arbitrary repositories, broaden credentials, or infer a target from model output. The DW engine scripts are invoked from the trusted DW installation while their working directory is the selected external target. Memory and legacy JSON state should be placed outside the target checkout.

The hosted GitHub workflow currently validates code but intentionally does not run patch generation against the DW repository. A future hosted external-target adapter requires a separate design for target identity, narrowly scoped credentials, and private memory before it is enabled.

## Provider and network policy

The deterministic engine, repository indexer, task dispatcher, memory store, and acceptance evaluator do not need network access. The optional local model endpoint must be an explicit HTTP loopback URL with a port. Redirects are rejected. No remote hostname, HTTPS endpoint, credentials, or cloud fallback is accepted for the local provider.

The coder and reviewer must have separately configured, distinct model identifiers. Missing reviewer configuration or identical model identifiers is a hard failure; the reviewer never silently falls back to the coder model.

## Repository safety and authorization

- Reject absolute paths, traversal, symlinks, untracked targets, and files outside the explicit task allowlist.
- Require the selected target to be the root of an existing Git repository; nested paths and non-repository directories are denied.
- Reject all writes when the selected target is the DW engine repository, regardless of the requested path.
- Reject ambiguous exact replacements and malformed unified diffs.
- Never alter secrets, credentials, lockfiles, deployment configuration, or security policy through generated patches.
- Authentication, authorization, identity, session, cryptography, permission, RBAC, and security-policy paths are owner-controlled and blocked in worker execution.
- High- and critical-risk worker patches are always blocked. A boolean supplied by a caller or generated task cannot grant high-risk authorization.
- Owner-controlled maintenance of DW itself must happen outside the DW worker through a separately authorized engineering process.
- Treat missing validators, unavailable infrastructure, timeouts, and failed checks as BLOCKED, never PASS.

## Validation and acceptance

A deterministic PASS proves only the commands actually executed. It is not a claim of product-level correctness. Required tests and independent review must pass before a change is eligible for merge. An unavailable check is not a pass. Capability tests and benchmarks remain disabled until the owner explicitly issues uji.

## Memory and public development

The DW repository remains public during development. SQLite, WAL/SHM, credentials, tokens, and private user data must never be committed or uploaded as public artifacts. Hosted workflow memory is ephemeral; cross-run continuity is not claimed. The optional GitHub snapshot adapter remains disabled on public repositories. Repository privatization is a readiness action only after DW is judged ready for operational use.
