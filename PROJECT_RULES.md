# DW Project Rules

These rules govern day-to-day engineering work in this repository.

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
