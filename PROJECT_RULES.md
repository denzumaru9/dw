# DW Project Rules

These rules govern day-to-day engineering work in this repository.

## Repository visibility and data privacy

- Keep the repository public during development; public visibility is an intentional project decision, not a blocker.
- Do not switch the repository to private until DW is judged ready for operational use; then make privatization part of the readiness checklist.
- Never publish SQLite memory, WAL/SHM files, credentials, tokens, private keys, or user/private data in commits, branches, or public artifacts.
- Standard CI/workflows must not require private repository visibility. Runner-local ephemeral memory is acceptable while no private durable backend is configured.
- Optional GitHub-branch SQLite snapshot persistence must fail closed on public repositories. This restriction must not disable ordinary engineering workflows.
- Public visibility does not relax the prohibition on DW modifying its own code or protections.

## Worker target and authorization boundary

- DW must never generate, apply, commit, or approve changes to its own repository, including src/, app/, lib/, and scripts/.
- Worker generation must use an explicitly selected external checkout; the current working directory is not an authorization grant.
- High- and critical-risk patches are always blocked inside the worker. Caller-supplied booleans, task text, model output, and roadmap metadata cannot grant high-risk execution.
- Coder and reviewer model identifiers must be separately configured and distinct. Reviewer fallback to the coder is forbidden.
- Hosted workflows must not execute model-generated patches against the DW engine repository. Model installation/download steps must not run without a pinned and verified supply-chain design.
- DW self-maintenance remains an external owner-authorized engineering operation; the worker task command does not grant that authority.

## External runner and memory continuity

- Run only against an existing external Git repository root explicitly selected with `--root`; never clone or infer a target from model output.
- The standard `run` command requires a non-empty task and a clean target checkout, then uses a disposable detached Git worktree.
- Export a patch and evidence report only. Never automatically apply, commit, push, create a PR, or deploy from the local runner.
- Keep runner state and SQLite memory outside the target checkout, under a private per-target state directory by default.
- Generator and reviewer subprocesses receive only an explicit environment allowlist; do not pass GitHub/cloud credentials or unrelated secrets.
- Reviewer evidence must bind to the exact base commit, changed-path set, diff SHA-256, and deterministic validation/quality results. Missing or mismatched evidence is BLOCKED.
- Local SQLite memory is persistent and hash-chain verified. Hosted-runner memory is ephemeral; do not claim cross-run hosted continuity without a configured private persistence backend.
- Never upload local memory, artifacts, or reviewer reports as public workflow artifacts.

## Pull request and phase-by-phase merge policy

1. **One roadmap phase = one PR.** Each phase must have its own branch and PR containing only that phase's implementation, documentation, and relevant regression tests. Do not combine multiple roadmap phases into one PR.
2. **Sequential phase delivery.** Finish the current phase's implementation and source review, open its PR, and keep roadmap PRs sequential (at most one active phase PR). Do not begin implementation of the next phase until the current phase PR has been merged and the resulting commit on `main` has been verified.
3. **At most one active roadmap PR.** Never create overlapping or parallel phase PRs. A new phase PR may be opened only after the previous phase PR is merged.
4. **PR creation is allowed when the phase implementation is ready for review.** Opening a PR does not itself authorize tests, builds, CI, benchmarks, capability evaluations, device acceptance, deployment, or production changes. Follow the separate roadmap validation gate and current owner instructions.
5. **Operational-readiness merge authorization.** The owner pre-authorizes merge once DW is demonstrably ready for operational use. No separate per-PR merge command is required after every global readiness gate has passed with reproducible evidence and the exact PR has passed its own review/checks. A green CI, implementation-complete claim, or passing isolated test is not sufficient. Until the global operational-readiness gate is satisfied, do not merge. The general `p/P` command alone does not establish readiness.
6. **Before a readiness-authorized merge,** verify the exact PR head SHA, base, changed-file scope, mergeability, required checks and review evidence; resolve known critical defects and security regressions. Confirm global operational-readiness evidence covers security, stability, recovery, Android communication, memory/privacy, and operating procedures, while respecting the Rp0 ceiling and DW/ENCEP isolation. Never bypass repository protections or merge with a failed/unknown hard gate.
7. **After an authorized merge,** verify the merge commit is on `main`, update the work log and roadmap, then start the next phase from the updated `main`.
8. **Merge method.** Prefer squash merge unless the phase's technical history requires another method or the owner specifies one.
9. **Merge authorization is narrowly scoped.** It does not authorize deployment, production writes, D1/DO changes, secret changes, privilege expansion, paid services, destructive operations, or history rewrites. Those still require their own explicit approval.

## Work tracking

- Record implementation, decisions, validation evidence, blockers, and follow-up items in the project's work log.
- Keep the roadmap intentionally empty until its purpose and initial scope have been agreed.
