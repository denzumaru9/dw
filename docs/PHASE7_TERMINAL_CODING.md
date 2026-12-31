# Phase 7 — Owner Terminal Coding Route

## Command contract

The coding route is opt-in and is not triggered by ordinary conversation text.
An Owner must send an explicit command with a bounded list of existing files:

```text
/code --paths dw_engine/example.py,tests/test_example.py -- implement the requested bounded change
```

The runner requires a valid Terminal session identifier and the durable Phase 7
Owner roadmap grant. The request is tagged internally as Phase 7 and checked
against the repository self-modification allowlist. Wildcards, new files,
symlinks, path traversal, secret/credential paths, security/authentication paths,
the protected runtime/policy files, and workflow paths are rejected.

## Execution chain

1. Terminal runner claims one authenticated Owner mailbox message.
2. The explicit `/code` parser validates the session and exact target files.
3. Unified Brain assesses the durable roadmap grant and invokes local generative
   engineering to produce source-anchored candidate edits.
4. OwnerPolicy authorizes only the canonical `denzumaru9/dw` repository and the
   exact paths named in the command.
5. `Runtime.execute_request()` executes the task through TaskLedger, the
   preconditioned patch executor, the runtime quality gate, and evidence journal.
6. Only a successful quality result and completed TaskLedger record can proceed
   to PR persistence.
7. The runner checks that `main` has not moved and that there are no existing
   open PRs, then writes the exact changed files as a new branch and PR using
   the workflow token. No merge or deployment is performed.

## Workflow permission exception

Owner approved this narrowly scoped exception on 2026-12-31 for
`.github/workflows/dw-terminal-runner.yml`:

- `contents: write`: create a branch and commit through GitHub's Git Data API.
- `pull-requests: write`: open the resulting pull request.

The token is passed only to the Terminal runner step. Checkout credentials remain
disabled. No Actions administration, secrets access, branch-protection changes,
merge, deployment, production write, paid service, or other CI privilege is
authorized. The runner rejects a non-canonical repository, stale main SHA, an
unexpected working tree, and any pre-existing open PR.

## Failure behavior and limitations

- Any missing Owner session, roadmap grant, local inference, policy approval,
  source hash, validation result, or GitHub write permission fails closed.
- Failed or incomplete validation never creates a PR.
- A GitHub write failure does not report a successful PR; an already-created
  temporary branch is deleted when possible.
- The coding route uses the configured local inference provider only. No
  Inferway, hosted model fallback, or paid inference path is enabled.
- This integration is Python-only. It does not implement Android coding or
  change the existing Owner authentication mechanism.
- CI on the PR remains the repository-level regression check. Phase 7 is not
  accepted by implementation alone; the Terminal round-trip and acceptance
  evidence must pass before Owner acceptance.

## Validation

Focused tests:
- `tests/test_terminal_coding.py`
- `tests/test_terminal_runner_roundtrip.py`

The PR's CI result is the authoritative record for the commit under test.
