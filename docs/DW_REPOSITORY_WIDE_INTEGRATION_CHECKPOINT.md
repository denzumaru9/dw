# DW Repository-Wide Integration Checkpoint

## Purpose

This checkpoint defines the acceptance boundary for treating the complete `denzumaru9/dw` repository as one coherent system. Scope is the entire Git-tracked repository, not a hand-selected list of runtime modules.

## Inventory boundary

At the checkpoint branch baseline, the Git tree contains 289 tracked files across Python, TypeScript, Kotlin, SQL, shell, GitHub Actions, configuration, benchmark fixtures, tests, and documentation. The exact count is intentionally discovered at runtime rather than hard-coded.

`dw_engine.repository_audit.audit_complete_repository` and `scripts/dw_repository_audit.py` enumerate every tracked path and produce:
- explicit file owner, role, and activation boundary;
- byte size and SHA-256 fingerprint for each tracked file;
- Python class/function definitions and import dependencies;
- statically inferred Python call-name candidates, clearly marked as candidates rather than runtime proof;
- non-Python symbol/import lexical indexes;
- unowned, missing, and Python syntax-parse gaps.

The CI workflow archives the full JSON report as `dw-repository-audit.json`. The runtime integration report includes the same full inventory.

## Meaning of integration

A file being present, fingerprinted, assigned an owner, or appearing in a static dependency graph is not evidence that its behavior is integrated. Every code-bearing capability must be classified into one of these states:

1. **Runtime-wired:** invoked through a defined composition root or contract.
2. **Explicitly activated:** invoked only after a provider, GitHub, patch, device, or sync authorization boundary.
3. **Test-only:** test fixtures, harnesses, and acceptance probes.
4. **Build/operations:** workflow, deployment packaging, migration, and operator scripts.
5. **Reference-only:** documentation, examples, and design records.
6. **Unresolved:** no owner, unclear purpose, missing consumer, dead/unreachable implementation, or undocumented activation boundary.

The first five states require a named owner and a test or rationale. The sixth state is a checkpoint blocker until dispositioned.

## Required acceptance gates

- [ ] Every Git-tracked file is enumerated exactly once, fingerprinted, and assigned an explicit owner and role.
- [ ] Every Python module parses; all internal imports resolve or are explicitly documented as optional.
- [ ] Every code module has a declared entry point, caller/consumer, explicit activation boundary, or test-only rationale.
- [ ] Cross-language contracts are checked between Python runtime, TypeScript hosted gateway, SQL schema/migrations, Kotlin Android client, and GitHub workflows.
- [ ] Each runtime capability has contract tests at its public boundary.
- [ ] The full instruction-to-evaluation engineering lifecycle has an end-to-end acceptance test with real repository artifacts.
- [ ] Memory journal, task ledger, verified learning, outbox/sync, and recovery are exercised as one continuity scenario.
- [ ] GitHub, terminal, Android, and hosted memory each have independent acceptance campaigns and a combined integration campaign.
- [ ] No unauthorized provider inference, external write, production mutation, deployment, or destructive action is used to satisfy acceptance.
- [ ] CI artifacts contain the inventory, dependency graph, test results, and acceptance evidence for the exact commit.

## Current state

The repository-wide inventory and static dependency manifest are now implemented and wired into runtime preflight and CI. This closes the earlier gap where only a subset of source files was catalogued.

This is **not yet a declaration that every capability is behaviorally integrated**. Static Python call candidates do not prove runtime execution; non-Python indexes are lexical; physical Android acceptance and live terminal processing require their own authorized environments. The checkpoint remains open until the acceptance gates above are evidenced.

## Change control

The checkpoint is developed on PR #118. It remains a draft and is not merged. Provider inference, secrets, security privileges, production services, paid infrastructure, destructive operations, and deployment remain outside this work's authorization boundary.
