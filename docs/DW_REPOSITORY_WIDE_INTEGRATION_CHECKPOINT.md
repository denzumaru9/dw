# DW Repository-Wide Integration Checkpoint

## Purpose

This checkpoint defines the acceptance boundary for treating the complete `denzumaru9/dw` repository as one coherent system. Scope is the entire Git-tracked repository, not a hand-selected list of runtime modules.

## Inventory boundary

At the latest repository tree check, the branch contains 292 tracked files across Python, TypeScript, Kotlin, SQL, shell, GitHub Actions, configuration, benchmark fixtures, tests, and documentation. The preceding full runtime-preflight snapshot contained 291 files; the additional file is this checkpoint document. The exact count is intentionally discovered at runtime rather than hard-coded.

That preflight snapshot accounted for all 291 files, assigned 0 unowned files, found 0 missing files and 0 Python parse failures, indexed 214 code files and 2,260 Python symbols, and reported 311 internal Python import edges plus 3,861 same-name static call candidates. The candidates are deliberately not represented as proven runtime calls.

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

The repository-wide inventory and static dependency manifest are now implemented and wired into runtime preflight and CI. The native engineering workflow on the current checkpoint revision passed its focused checks, full 576-test standard-library regression suite (2 skipped), capability probe, manifest generation, artifact upload, and artifact verification. Engine preflight/regression, hosted memory gateway/service acceptance, and Android unit tests/build also passed on the same revision. This closes the earlier gap where only a subset of source files was catalogued.

This is **not yet a declaration that every capability is behaviorally integrated**. Static Python call candidates do not prove runtime execution; non-Python indexes are lexical; physical Android acceptance and live terminal processing require their own authorized environments. The checkpoint remains open until the acceptance gates above are evidenced.

## Change control

The checkpoint is developed on PR #118. It remains a draft and is not merged. Provider inference, secrets, security privileges, production services, paid infrastructure, destructive operations, and deployment remain outside this work's authorization boundary.


## First relationship-closure findings (2026-12-25)

### Hosted memory contract mismatch found and corrected in this PR

The local Python envelope contract and Cloudflare Worker TypeScript contract both define five event types, including `verified_repair_pattern`. The hosted PostgreSQL service's Python contract and initial SQL event-type constraint defined only four. That meant a verified-learning event could be accepted into the local outbox and pass the Worker contract, yet be rejected by the downstream hosted service. This was a real broken cross-language relationship, not a static-analysis possibility.

The PR now:
- adds `verified_repair_pattern` to the hosted service's Python allowlist and validates task ID, SHA-256 fingerprints, bounded classification metadata, and the verified-check count;
- adds forward-only migration `003_verified_repair_pattern.sql` to extend the PostgreSQL event-type constraint;
- adds a service contract acceptance case for valid and invalid verified-repair metadata;
- adds root cross-language parity tests comparing the local Python contract, hosted-service Python contract, Worker TypeScript event/field allowlists, schema versions, and the latest PostgreSQL event-type constraint.

These changes are repository changes only. The PostgreSQL migration has **not** been applied to any hosted or production database. The service workflow may test it against its disposable CI PostgreSQL instance.

### Terminal external-acceptance boundary corrected

The default-branch workflow file has `workflow_dispatch` plus a five-minute `schedule`; the job processes the authenticated mailbox and reads owner-provided secrets. README text previously claimed that the job was disabled and manual-only. README is corrected to reflect the actual workflow and to prohibit using ordinary acceptance as authorization to process live mailbox messages. The workflow itself is intentionally unchanged and has not been dispatched by this work.

### Remaining proof gaps

- The current memory tests exercise local journal/outbox replay, cursor atomicity, and service-side transaction primitives, but this audit has not yet produced one combined, end-to-end acceptance artifact that carries a single task identity through journal, ledger, verified-learning enqueue, sync round-trip, recovery, and final evaluation.
- Android CI build/unit tests do not prove a physical device can authenticate, send, receive, and recover an outbox item against the hosted gateway. No physical device was contacted.
- GitHub PR planning and CI evidence verification are not proof that every GitHub operation or protected-branch transition is behaviorally integrated.
- The Terminal Runner is an explicit external activation path. No live mailbox request was claimed, fetched, processed, or modified.

Checkpoint status remains **OPEN** until these gaps have reproducible artifacts and the remaining modules have real caller/consumer dispositions.
