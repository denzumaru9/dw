# DW Inferway Qwen4 Coding Acceptance

This workflow performs live provider and DW self-coding acceptance against the
repository checkout on a GitHub-hosted runner. It does not write commits, push
branches, create pull requests, or merge generated changes.

## Trigger and execution

- On `push` to `main` when one of the configured inference, runtime,
  workflow, or acceptance paths changes, the workflow runs the live test.
- On `pull_request` to `main`, only the provider/inference unit job runs.
- `workflow_dispatch` runs the live test explicitly.
- The live job uses a temporary state directory and a bounded model budget.
  Generated source changes and evidence remain in the runner workspace and are
  uploaded as a short-lived workflow artifact.

The live job exercises:
1. Inferway authentication and non-streaming completion through DW Core.
2. Streaming completion through DW Core.
3. The DW roadmap dispatcher and self-coding lifecycle against the actual
   repository checkout.
4. Full regression and validation gates for any generated patch.
5. Export and digest verification of the generated diff and persisted evidence.

## Model and cost boundary

- Provider: Inferway only; no provider rotation or external fallback.
- Model: `qwen/qwen4-35b-a3b-uncensored`.
- API base: `https://api.inferway.ai/v1`.
- The self-coding lifecycle raises the output budget to 4,096 tokens and uses a
  bounded request timeout.
- HTTP 402 is a hard stop. The workflow does not switch to a paid fallback.

The workflow does not independently verify remaining free quota or the
provider account's spending cap. Keep the Inferway account spending cap at
USD 0 and confirm free quota is available before allowing push-triggered live
runs. If that account-side boundary cannot be guaranteed, remove the secret
from the repository environment before further live runs; unit checks remain
available without model access.

## Self-coding acceptance requirements

A model response or successful syntax/quality check alone is not sufficient.
The self-coding report is marked passed only when all of the following hold:

- The lifecycle reaches a completed terminal state.
- At least one `dw_engine/` source file changes.
- At least one Phase 7 integration test changes:
  - `tests/test_runtime_graph_integration.py`
  - `tests/test_unified_brain.py`
  - `tests/test_cross_language_runtime_callers.py`
  - `tests/test_terminal_runner_roundtrip.py`
- Persisted evidence marks both source and integration-test paths as validated
  and quality-passed.
- The evidence digest matches the lifecycle evidence reference.
- The final working-tree diff matches the lifecycle diff digest.

Generated patches are artifacts for subsequent integration and acceptance;
they are not automatically committed or merged into `main`. A passed live
workflow therefore proves that the bounded self-coding lifecycle produced a
validated candidate artifact, not that the candidate has been integrated into
the repository or that Phase 7 has been accepted.

## Secret handling

The live job reads `INFERWAY_API_KEY` from the GitHub Actions secret store.
A missing key fails before any model request. Never put the key in a file,
workflow input, issue, pull-request comment, or chat. The workflow does not
change repository secrets, account limits, provider defaults, or production
settings.
