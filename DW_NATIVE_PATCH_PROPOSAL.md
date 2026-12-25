# DW-native review-only patch proposals

`dw_engine/native_patch.py` provides a bounded IEC-6 patch proposal primitive. `dw_engine/native_patch_impact.py` adds conservative structural impact analysis for Python proposals.

## Patch proposal contract

- Accepts exactly one normalized repository-relative file path and caller-supplied original/proposed UTF-8 text.
- Requires the SHA-256 of the original text to match an explicit expected precondition; stale content is rejected.
- Rejects absolute paths, Windows drive/backslash paths, traversal components, NUL bytes, oversized content, and no-op changes.
- Emits a unified diff for one named file only and reapplies it entirely in memory to verify exact reproduction.
- Parses proposed Python source for syntax validity; this is parsing only, not execution or semantic verification.
- Does not read repository files, write files, apply patches to the working tree, execute generated code, access the network, or call a model.

## Structural impact report

- Requires the same trusted base-content SHA-256 precondition.
- Compares top-level function, async-function, and class definitions by normalized AST shape.
- Reports added, removed, and modified symbols, plus imports added or removed.
- Counts module-level statements and flags additional module-level executable statements.
- Emits a conservative `low`, `medium`, or `high` review-triage signal with explicit reasons.
- Parses source only; analyzed code is never imported or executed.

## Limits

This is not yet a repository-aware patcher. The caller must obtain the base content and expected hash from a trusted snapshot. Impact analysis currently supports one Python file and does not resolve merge conflicts, inspect cross-file references, prove behavior, detect all security issues, or run tests. AST shape changes are signals for human review, not correctness findings. Dynamic imports, reflection, runtime effects, and behavior changes that preserve AST shape can escape detection. A structurally applicable patch and a low-risk report are not approval to apply it.


## Native synthesis integration

`prepare_synthesis_patch_review` accepts only a `NativeEngineeringDraft` whose status is `ready_for_review`, whose single target path matches the task specification, and whose generated source is present. It then creates the hash-bound diff and structural impact report. The original file content and expected SHA-256 remain caller supplied; this function does not fetch repository files, apply the patch, or execute the generated source. Blocked, unsupported, and path-mismatched drafts are rejected.


## Regression evidence contract

`dw_engine/native_patch_validation.py` validates caller-supplied regression records against the exact source commit SHA, base-content SHA-256, and proposed-content SHA-256.

- Every test record must have a unique test ID, a non-empty command, and an explicit `passed`, `failed`, or `skipped` outcome.
- Evidence for another commit, base snapshot, or proposed patch is rejected. Duplicate test IDs and malformed records are rejected.
- Missing evidence remains `pending_validation`; any failed or skipped test produces `validation_blocked`.
- Even when all supplied outcomes are `passed`, the report is only `provided_unverified`. A GitHub Actions URL is syntax-checked, not fetched or authenticated.
- This contract cannot prove that a command ran, that a run URL is genuine, or that the supplied result is truthful. It cannot approve or apply a patch. A future trusted CI adapter must retrieve and authenticate actual workflow artifacts before any result can be called verified.


`validate_patch_review_regression_evidence` takes a `NativePatchReview` and derives the base/proposed hashes directly from its proposal, reducing caller mismatch risk. The report still remains unverified until a future trusted CI adapter authenticates the run and its artifacts.


## Read-only GitHub Actions evidence adapter

`scripts/verify_github_actions_evidence.py` is a separate, network-enabled adapter. It does not run inside the DW-native synthesis path. Given a public repository, workflow run ID, and pull request number, it retrieves the run, pull request, job steps, artifact metadata, and artifact archive from GitHub's read-only REST endpoints.

The verifier requires:
- The exact DW native engineering workflow path/name, pull-request event, successful completed run, and successful `native-engineering` job.
- The run head commit to match the pull request head; the manifest workflow/source commit to match the pull request merge commit and expected `refs/pull/<number>/merge` workflow ref.
- All required test/compile/benchmark steps to exist and succeed in GitHub job metadata, with matching successful outcomes in the manifest.
- Exactly one non-expired evidence artifact belonging to that run, plus an archive SHA-256 matching GitHub's artifact digest.
- The manifest repository, run ID/attempt/URL, workflow identity, job, suite ID, and suite hash to be internally consistent.

A successful result is labelled `verified_from_github_api` / `github_api_and_artifact_consistent`. The pull-request workflow runs this verifier in a dependent job after the native-engineering job has completed and uploaded its artifact; the verifier permits the overall workflow to still be in progress but requires the target job itself to have succeeded. This means the live API metadata and downloaded artifact agreed at retrieval time. It is not a cryptographic workflow attestation and does not prove semantic correctness. The adapter uses GitHub REST read endpoints with a short-lived workflow token granted only `actions: read` and `contents: read`; it does not dispatch workflows, mutate repository state, or execute artifact content. The DW-native engine remains offline.
