# DW Standalone Engineering Architecture

## Ownership and source of truth

This repository owns the complete DW engine and its operational state. No other repository is a source of truth or runtime prerequisite. DW must not read another repository's roadmap, task state, engineering memory, secrets, workflow artifacts, or local checkout unless a future target-repository integration is explicitly configured and authorized.

## Runtime components

1. **Deterministic Worker** — bounded task execution, exact patch application, path validation, and durable task outcomes.
2. **Repository Context Engine** — indexes the active checkout, extracts task metadata, ranks relevant source and test files, and produces evidence-grounded context.
3. **Local Coding Engine** — inventories languages and tools, runs deterministic analysis, and executes configured validators.
4. **Provider Adapter** — optional generation through a local OpenAI-compatible model endpoint. Hosted providers are disabled by default and require explicit opt-in.
5. **Independent Reviewer** — evaluates proposed changes separately from the coding step and records review evidence.
6. **Recovery Agent** — classifies failures, preserves logs, marks tasks blocked, and prevents unsafe retry loops.
7. **Roadmap Dispatcher** — selects work only from DW's own roadmap and execution state.
8. **Engineering Memory** — stores bounded task history, acceptance state, and explicit blocked-task records.

## Independence guarantees

- No hard-coded dependency on an external directory, package, workspace, database, API, repository, or workflow.
- No cross-repository checkout, clone, fetch, dispatch, or artifact restore.
- No inherited roadmap or completion claims. DW starts from its own roadmap and state.
- No ENCEP-specific environment variable, artifact name, branch prefix, PR prefix, or task identifier.
- Runtime defaults operate on the current repository root.
- Tests use temporary repositories and fixtures contained in the DW test suite.

## Provider and network policy

The deterministic engine, repository indexer, task dispatcher, memory store, and acceptance evaluator do not need network access. The optional local model endpoint must be an explicit HTTP loopback URL with a port. Redirects are rejected. No remote hostname, HTTPS endpoint, credentials, or cloud fallback is accepted for the local provider.

Hosted providers are excluded unless `DW_EXTERNAL_AI_ENABLED=true` is explicitly set by an authorized operator. Even with that flag, only providers with the corresponding credentials and explicit provider order are eligible. Secrets must never be written to source files, logs, artifacts, prompts, or generated patches.

## Local runtime contract

```bash
DW_EXTERNAL_AI_ENABLED=false
DW_LOCAL_MODEL_URL=http://127.0.0.1:11434/v1/chat/completions
DW_LOCAL_MODEL=your-local-coder-model
DW_REVIEW_LOCAL_MODEL=your-distinct-local-review-model
DW_RUNNER_LABEL=ubuntu-latest
```

The endpoint must bind to loopback. Independent review must use a distinct model identifier from the coding model. The engine does not install a persistent model server or download model weights on a developer's behalf.

## Repository safety

- Reject absolute paths, traversal, symlinks, untracked targets, and files outside the explicit allowlist.
- Reject ambiguous exact replacements and malformed unified diffs.
- Never alter secrets, credentials, lockfiles, deployment configuration, or security policy through generated patches.
- Preserve source and test evidence for every accepted change.
- Treat missing validators, unavailable infrastructure, timeouts, and failed checks as BLOCKED, never PASS.
- Keep task execution bounded; do not let model output determine its own acceptance.

## Validation and acceptance

A deterministic PASS proves only the commands actually executed. It is not a claim of product-level correctness. Required tests and independent review must pass before a change is eligible for merge. An unavailable check is not a pass. Blocked tasks remain recorded and are not silently retried.

## Operating model

The default operating target is the checked-out DW repository itself. Any future external target must be selected explicitly, have its own scoped credentials and permissions, and pass a repository identity check before changes are proposed. Cross-repository access is not implied by DW's own permissions.
