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


## Relationship-closure validation — 2026-12-25

**Validated code revision:** `933e40ee0317f21a39e96c20c0aa14880a838277`  
**Checkpoint state:** OPEN — the evidence below closes several concrete links but does not authorize claims of full autonomous capability or physical/live acceptance.

### Whole-repository inventory and Python caller analysis

The repository audit artifact from Native Engineering CI reports:

- 296 Git-tracked files; 218 code files.
- 0 unowned files; 0 missing files; 0 Python parse failures.
- 89 module paths explicitly represented in the integration component catalog.
- 331 internal Python import edges; 328 resolved import-reference edges; 282 resolved imported-alias call edges.
- 3 unreferenced internal-import candidates.
- 560 top-level Python definitions analyzed; 105 definitions have no statically resolved local/imported reference and are review candidates.
- 0 exact duplicate normalized-AST groups.
- 3,971 same-name call candidates remain a separate heuristic set and are **not** treated as proven call edges.

Import references and call expressions are source-level evidence, not runtime traces. Unreferenced definitions may still be public APIs or dynamically consumed; no function was automatically deleted. Exact-AST duplicate detection does not detect semantically equivalent implementations written differently.

### Cross-language contracts closed and tested

The new parity tests verify:
- local Python memory event fields and schema version against hosted-service Python and Worker TypeScript;
- the effective PostgreSQL migration constraint and Cloudflare D1 migration constraint against the same event allowlist;
- Kotlin Android terminal routes and Python Runner routes against Worker route literals;
- HMAC canonical field order across Kotlin, Python Runner and Worker signing code;
- the `dw-owner` installation identity and the Runner workflow's configured secret names.

The missing `verified_repair_pattern` event was the concrete mismatch: local Python and Worker accepted it while hosted-service Python/PostgreSQL did not. The hosted service contract now validates its bounded metadata, and the PostgreSQL change is ordered as `003_verified_repair_pattern.sql` after the existing migrations. The D1 side already has `0003_verified_repair_patterns.sql`.

These migrations were tested in disposable CI databases only. No hosted or production database migration was applied.

### One-scenario continuity acceptance

`tests/test_repository_lifecycle_acceptance.py` now exercises one scenario against the DW checkout and its real frozen benchmark-suite file:
- Native instruction preparation produces a reviewable proposal and a queued ledger record.
- The Brain reaches the capability-evaluation operation; the evaluator rejects an empty run-bundle set rather than inventing a score.
- A deterministic repair fixture produces a verified local learning record and outbox event.
- A deterministic fake sync peer accepts the upload and returns a remote verified-repair event.
- An interrupted task is recovered, then Runtime is restarted.
- The journal verifies, both ledger states persist, and Brain retrieves local plus hosted-style learning context after restart.

The fake peer makes this a local integration acceptance, not a claim that a live hosted sync write occurred. Hosted Service and Worker CI validate their own schema/runtime paths separately.

### CI acceptance evidence

All listed runs passed on the validated revision:

- Native Engineering, including full repository regression and uploaded-evidence verification: run `51728948047`.
- Engine Validation: run `51728947926`.
- Memory Service, including contract parity, PostgreSQL migration/schema tests and non-root container check: run `51728947967`.
- Memory Worker, including D1 schema, TypeScript type-check, Workers-runtime tests and read-only deployed readiness check: run `51728947977`.
- Terminal Android, including unit tests and online-only debug APK build: run `51728947896`.

The Native Engineering full regression suite reported **586 tests passed, 2 skipped**. CI build success is not a physical-device test.

### Remaining acceptance gates — intentionally not claimed

1. No physical Android device was connected or tested. APK build and unit tests do not prove live device authentication, message exchange or offline recovery.
2. The Terminal Runner workflow has a five-minute schedule and owner-mailbox secrets. It was not dispatched and no live mailbox message was read or processed. README now reflects the actual scheduled/manual workflow and its authorization boundary.
3. No native model benchmark score was produced: the evaluation gate correctly rejects missing run bundles. This pass proves the gate and evidence refusal, not parity with Qwen or any model capability score.
4. The continuity scenario uses a fake sync peer; a single live end-to-end hosted round-trip remains unproven.
5. Python caller analysis is now materially stronger, but dynamic imports/reflection and complete runtime caller traces for every TypeScript/Kotlin module remain outside this static pass.

PR #118 remains draft/open and unmerged. No production deployment, live mailbox processing, paid inference, secret access, or production database migration was performed.


## Specialist-engine synchronization sweep — 2026-12-25

The feature-history sweep traced the existing engine work through the merged mainline PRs for local conversation (#29), deterministic goal orchestration (#30), repository search (#31), owner-consented knowledge (#33), privacy-first media intake (#34), structured local conversation output (#51), Android llama.cpp bridge (#53), algorithm/coding knowledge foundations (#108), and debugging knowledge retrieval (#117). The current direct-runtime work remains on PR #121. The older unified-brain-complete-control-plane branch is 151 commits ahead and 228 behind main, so it is divergent historical work and is not safe to merge wholesale.

A gap in the prior integration catalog was corrected: the model-coding row was marked brain_bound because provider status was bound, even though the local coding-analysis module had no Brain operation. The catalog now separates provider inference from local coding, reasoning, algorithm verification, architecture analysis, SQL review, knowledge retrieval, request understanding, and media processing. Existing native patch/impact/review/regression-evidence functionality is composed through the Brain-bound native engineering pipeline rather than duplicated.

New Brain adapters expose the existing read-only/fixed-contract surfaces. The coding validator adapter accepts no caller-supplied command list. The algorithm verifier remains a trusted-callable utility and explicitly reports that it is not sandboxed or time-limited. The media component is correctly described as bounded intake and text-document extraction, not full image/audio/video perception.

Validation on code commit e40b22bb0a65a92663d1e7966bc92e7f3aaecc27:
- DW Engine Validation succeeded, including the complete 656-test standard-library suite.
- The full suite log contains and passes the new Brain specialist invocation test and the fixed coding-validator adapter test.
- DW Terminal Safe Acceptance succeeded.
- DW Native Engineering Validation was cancelled by workflow concurrency before its focused native-engineering stage completed; its separate benchmark/evidence campaign is therefore not claimed as passed here.

The checkpoint remains OPEN. This sweep closes the previously missing in-process Brain links for the named specialist engines; it does not prove unattended autonomy, general-purpose reasoning, semantic image/audio/video processing, or live terminal/hosted-service operation.


### Branch-only capability disposition

The branch sweep also found an experimental controlled self-development engine on feat/controlled-self-development-mode, with policy tests and PR #102 (closed unmerged); PR #103 merged its CI adjustment into the older phase-0 continuation branch, not main. It requires a hard-coded dedicated branch, explicit --self-development invocation, a clean canonical checkout, a detached disposable worktree, and a narrow allowlist. It exports a patch only and does not apply, commit, push, merge, or deploy. This capability is therefore recorded as branch-only and not represented as a mainline Brain capability. Porting it requires a separate review of its branch binding and owner-approval contract; the divergent branch is not merged wholesale.
