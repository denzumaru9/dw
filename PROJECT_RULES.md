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

## Pull request policy

1. **Keep one active PR for the same body of work.** Do not create multiple parallel or overlapping PRs for a single project objective or rebuild stream.
2. **Continue in the existing PR.** Add related implementation, fixes, tests, and documentation to the current PR branch so review and integration stay consolidated.
3. **Create another PR only when technically necessary.** Examples include a genuinely independent change that must ship separately or a platform constraint that makes consolidation unsafe. Record the reason before opening it.
4. **A PR may be merged when it is judged successful.** Do not hold a successful PR open merely because unrelated roadmap items or non-blocking follow-up work remain.
5. **Use evidence for the merge decision.** Check the latest head commit's required CI, relevant tests and validation, mergeability, and changed code for critical defects, security regressions, or destructive behavior. Resolve genuine blockers before merging.
6. **Merge method.** Prefer squash merge when it preserves a clear, consolidated project history, unless the repository's technical needs call for another method.
7. **After merge, continue remaining work from the updated main branch.** Reuse the existing PR until it is merged; then open a new PR only for the next distinct work stream, keeping no more than one active project-work PR at a time.
8. **Do not treat merge permission as permission for unrelated risky actions.** Production deployment, paid services, secret changes, privilege expansion, destructive operations, and history rewrites remain separately controlled.

## Work tracking

- Record implementation, decisions, validation evidence, blockers, and follow-up items in the project's work log.
- Keep the roadmap intentionally empty until its purpose and initial scope have been agreed.
