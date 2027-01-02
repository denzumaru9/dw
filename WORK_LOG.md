# DW Audit & Rebuild Work Log

## DW ROADMAP EXECUTION CONTEXT
- Historical owner instruction (2026-12-24): synchronize ROADMAP.txt, roadmap_execution.json, dispatcher, and WORK_LOG.md; DW implements phases 1–9 in order. Current checkpoint is recorded below.
- Phase 0 is COMPLETE and Owner-accepted from the 19/19 manual checklist dated 2026-12-30; do not redispatch it or extend its acceptance scope.
- Dispatcher mode is implementation_queue for phases 1–9. Merged task IDs are the durable source for skipping completed work. A task merge is not phase acceptance.
- DW reads this compact section plus the relevant roadmap phase before each task. Historical entries below remain evidence/history and must not override current roadmap or authorization.
- Android product and native Kotlin runtime are assigned to Phase 13; device installation and final device acceptance remain deferred to that phase.
- Target local model is below 0.5B: one bounded behavior per task, minimal source context, ideally one implementation file plus one focused test file. If capability is insufficient, report BLOCKED with evidence; never invent a pass.
- Keep Rp0: no paid inference, paid fallback, or paid infrastructure. Never read or expose secrets.
- Critical security/authentication/authorization/privilege, cryptography, secrets, CI privilege, deployment, production, and external repository changes still require specific owner approval.
- Phase 0 is the only accepted phase. All other phases require separate evidence-backed Owner acceptance.

- Current checkpoint (2027-01-02): Phase 7 implementation is complete on PR #374; task 01 is verified by PR #364 and task 02 by PR #374. Formal Phase 7 acceptance remains pending. Phase 8 is next in the implementation queue. Latest roadmap sync: PR #375. Main commit: `f77e60f8f8a01fef9cd1a1b99984bae766a59589`.

## Scope and operating rules
- Target: standalone repository `denzumaru9/dw`; no legacy roadmap or application assumptions are imported.
- Owner's rebuild order: DW Core Runtime; Repository Intelligence; Task Planning & Execution Engine; Validation Engine; Review & Quality Assurance; Engineering Memory & Recovery; GitHub Integration; Autonomous Operation.
- Historical note: the roadmap reset described in earlier entries was superseded by the owner-approved ROADMAP.txt (phases 0–9). This file remains implementation history/evidence, not an independent authorization source.
- Removed inherited 31-phase assumptions from dispatcher and phase-acceptance memory; future roadmap phase counts are data-driven and must be contiguous from phase 0; phase acceptance metadata accepts any non-negative phase number.
- No paid services, external AI fallback, secret access, deployment, or automatic merge are introduced.

## Baseline audit (2026-12-20)
- Main baseline: `174998c4e3ac9117248401e378e7649cfd44db49`.
- Nine large top-level Python modules, two GitHub workflows, eight test modules, and reset roadmap/task-state metadata.
- Baseline main deterministic-worker CI succeeded; the previous standalone PR had 102 passing unit tests. These are baseline results, not proof of a complete autonomous lifecycle.
- Findings: ~39 KB combined runner responsibilities; exact-text deterministic edits; reviewer input truncation at 30 KB; missing shared contracts; JSON-oriented memory; recovery diagnosis not tied to a controlled retry state machine; GitHub write orchestration coupled to workflows; remote Ollama installer not pinned/verified.
- Security boundaries: no external target repository, token expansion, secret access, external model fallback, remote deployment, or merge is authorized by this work.

## Implemented
- Core runtime package with typed task/run/result contracts and composition root.
- Repository intelligence: bounded inventory, language counts, symlink-safe traversal, ignored build/vendor directories, and manifest-based Python/Node/Rust/Go/Gradle/Maven toolchain detection. Suggested commands are reported, never auto-executed.
- Task planning: deterministic topological ordering, unknown dependency rejection, duplicate-ID rejection, and cycle detection.
- Task execution: task-level allowed path patterns; no execution when paths are not explicitly authorized; high/critical risk also requires a separate explicit authorization.
- Patch engine: existing-file-only writes, SHA-256 preconditions, bounded file/byte counts, atomic replacement, and rollback attempt.
- Validation: argv-only subprocess execution with `shell=False`, confined working directories, timeouts, and bounded returned output.
- Review QA: exact changed-file coverage; missing/extra/duplicate path evidence fails closed; findings prevent approval. The legacy independent reviewer now includes workflow/lockfile changes and refuses oversized diffs rather than silently truncating them; exact path enumeration is required for approval.
- Deterministic quality gate: checks high-confidence credential patterns, conflict markers, Python AST syntax, subprocess shell=True, and test-path evidence for source changes.
- Legacy patcher path safety: all source targets now reject symlinked parent components, including symlinks that point back inside the repository.
- Engineering memory: append-only SQLite WAL journal with FULL synchronous mode and hash-chain verification; bounded idempotent migration preserves legacy JSON records and metadata.
- Recovery: finite retry policy; high/critical risk escalates; exhausted attempts block; decisions are journaled by the runtime.
- GitHub integration: deterministic PR plan generation and stable idempotency keys without credentials or network writes in the core module.
- Autonomous operation: explicit state machine gates task authorization, path authorization, validation, review, required checks, merge authorization, and separate deployment authorization.
- CLI: read-only repository/toolchain discovery and engineering-memory integrity verification.
- Integrated pipeline now runs an explicitly authorized task through bounded patch execution, real validation commands, deterministic quality checks, exact review coverage, and a PR proposal; it stops at `ready_for_pr` and does not claim external CI completion or merge readiness.
- Legacy `gemini_runner.py` now routes accepted file changes through the new SHA-256-preconditioned patch transaction rather than direct per-file writes.
- Focused regression tests added for each deterministic subsystem, including a disposable-fixture task-to-PR-proposal lifecycle and a real regression test executed by the pipeline.

## Verification
- Latest code head `12fc03558b8348aff8173b45c76fd2c0fe4bed85`: GitHub Actions run `50648791045` passed. The suite reported 131 tests passing; Python compile and the legacy deterministic validator also passed (38 source files indexed, zero findings, no external network use).
- The autonomous scheduled job was skipped as expected because the roadmap intentionally remains empty and no task was authorized.
- A disposable-fixture task-to-PR-proposal pipeline is now tested locally in CI; this is not yet proof of a real GitHub PR creation/update cycle or full scheduled autonomous operation.

## Remaining rebuild work
- Migrate remaining legacy context gathering, provider orchestration, dispatcher and scheduled workflow entrypoints to the new runtime contracts. The dispatcher phase-count assumption is now data-driven and the legacy patch writer uses the transaction engine; broader orchestration migration remains.
- Improve repository intelligence with full dependency and symbol graphs, package-manager lockfile analysis, and per-project validation policy.
- Add isolated worktree execution and crash-safe transaction recovery.
- Extend reviewer beyond the current 30 KB fail-closed diff budget using complete per-file/chunk review, deterministic security policy checks, and reviewer provenance.
- Integrate SQLite memory migration and recovery journaling into scheduled workflow persistence so evidence survives ephemeral runners.
- Split GitHub workflow permissions by responsibility, pin and verify model-runtime provisioning, and connect idempotent PR/update operations to the GitHub host adapter.
- Run a real GitHub sandbox PR lifecycle with required checks and recovery; keep auto-merge and deployment disabled.


## Integration continuation (2026-12-20)
- Started the next consolidated integration stream from merged main (15c27733ccc0d794808e6593664a22bce482c7b0) on branch integration/dw-runtime-workflows; no other open project PR existed at branch creation.
- Added deterministic Python module dependency and top-level symbol-use graph indexing, bounded traversal, symlink avoidance, stable ordering, and truncation evidence; connected graph output and counts to Runtime.discover and its hash-chained journal.
- Added lossless unified-diff chunking with line boundaries, per-chunk SHA-256 evidence, and reconstruction invariant; oversized individual lines remain intact rather than being truncated.
- Added an idempotent GitHub CLI adapter that creates/updates PRs for the same branch, rejects overlapping active DW PRs, enforces the standalone repository boundary, and verifies the exact local HEAD SHA and base before reporting success. It never merges or deploys.
- Added regression tests for graph edges, deterministic bounded graph output, diff reconstruction/hashes, adapter PR creation/verification, duplicate-PR refusal, and runtime graph journaling.
- Still in progress: connect lossless chunks to the independent reviewer, migrate both workflow entrypoints to the new runtime/adapter, and persist SQLite memory artifacts across ephemeral runners. CI evidence will be recorded after the integrated changes are complete.

- Wired independent review to lossless, line-bounded diff chunks (20 KB each; hard maximum 50 chunks / 1 MB). Every chunk is reviewed; aggregate verdict fails if any chunk fails, and complete changed-path coverage is retained. Per-chunk SHA-256 and line ranges are written into the review report.
- Added workflow-memory restore/checkpoint utility: imports legacy JSON once into the hash-chained SQLite journal, verifies on restore, records run identity, and checkpoints WAL before artifact upload.
- Updated autonomous workflow to restore and persist SQLite alongside compatibility JSON for up to 90 days, preserving memory across ephemeral runners.
- Migrated both workflow PR creation paths to the shared idempotent GitHub adapter. Both workflows share one repository-level concurrency group; the adapter refuses overlapping DW PRs and verifies exact local HEAD and main base after create/update. It never merges.
- Remaining: move task selection, coding, validation and acceptance orchestration fully onto Runtime rather than legacy entrypoints; execute workflow integration end-to-end in GitHub CI and address findings.

- Replaced deterministic-worker implementation with a compatibility entrypoint that delegates registered exact-text tasks to Runtime task authorization, SHA-256-preconditioned transaction application, and SQLite journaling. Added traversal and transaction regression coverage.
- Added a shared Runtime-backed workflow preflight that performs repository inventory, dependency/symbol graph construction, toolchain discovery, and memory-integrity verification; both GitHub workflows now invoke it before task execution/validation.
- Remaining migration boundary: roadmap selection and model-driven patch generation still use their legacy specialist modules; they remain compatibility adapters until their task contracts and acceptance behavior can be moved without changing authorization or roadmap semantics. Full end-to-end CI and a subsequent artifact restore are still required.

- Completed the Runtime workflow coordinator: dispatch, model-driven generation, independent review, and preflight now enter through dw_engine.workflow. The existing roadmap parser, provider/coder, and reviewer remain narrow specialist adapters invoked by the coordinator; Runtime records dispatch, generation, quality-gate, and review evidence in the SQLite journal.
- Both workflow YAML entrypoints now call the coordinator for their applicable stages; deterministic task application is fully routed through Runtime worker.
- Note: the coordinator intentionally preserves existing roadmap reset semantics and independent-review fail-closed behavior. This is a staged migration of orchestration, not removal of specialist adapters.

- CI regression discovered and corrected: retained the legacy deterministic_worker import surface (TaskError/apply_next_task) as a compatibility shim while delegating actual writes to Runtime. The Runtime worker now also preserves the legacy tracked-file requirement and rejects traversal before resolving the target.

- Corrected the GitHub workflow adapter invocation to pass branch/title/body directly as command arguments; GitHub Actions GITHUB_ENV values are only visible to later steps and were not available to the same shell step. This closes the same-step environment propagation gap before end-to-end PR creation.

- Strengthened cross-run memory durability beyond the 90-day artifact fallback: added a dedicated same-repository dw-memory branch snapshot adapter. It checkpoints and verifies SQLite, gzip-compresses bounded snapshots, restores by GitHub Contents API, and updates the snapshot with normal fast-forward commits; no force-push/history rewrite is used.
- Added tests for snapshot integrity, restore from durable branch data, and artifact/local fallback when the durable branch is not initialized. Workflow wiring and a real subsequent-run restore verification remain to be completed.

- Wired the durable dw-memory branch restore/save into both autonomous and deterministic GitHub workflows. The 90-day Actions artifact remains a compatibility/fallback copy; the dedicated branch is now the long-lived source across ephemeral runners, using normal non-force commits and the existing contents-write scope.

- Tightened the single-active-PR guard: the coordinator now refuses to open a DW PR whenever any other open PR targets main (not only branches named dw/*), and autonomous dispatch skips when any main-targeted PR is already open. Existing same-branch PRs can still be updated idempotently.

- Tightened the worker contract: empty before-values are valid only for explicit new-file creation; existing-file edits must provide a non-empty exact-text precondition.

- Fixed a CI fixture that read the SQLite main database before checkpointing its WAL; the durable restore test now creates its snapshot through the same verified checkpoint path used by production persistence.


## Basic DW coding exercise (2026-12-20)
- Added an isolated end-to-end Runtime worker exercise: DW must create a Decimal-based shopping-cart total calculator and a separate unit-test module as two registered tasks in a disposable Git repository.
- The exercise covers normal totals, percentage discounts, an empty cart, negative-price rejection, and discount-range validation.
- The test executes the newly created unit-test module with Python unittest and requires all five tests to pass. No application source or repository task data is modified by the exercise.
- GitHub Actions result will be recorded against the exact commit after this test is added.


## Medium algorithm coding exercise (2026-12-20)
- Added a disposable-repository Runtime exercise requiring DW to create a Dijkstra shortest-path module and a separate nine-case unit-test suite through registered tasks.
- Cases cover optimal route selection, unreachable destinations, zero-weight edges, start-equals-goal, implicit neighbor nodes, missing endpoints, negative weights, and non-finite weights.
- The harness executes the generated tests with Python unittest and requires all nine to pass. It leaves the actual project tree unchanged apart from the test harness and this work-log entry.


## High-level DW algorithm design exercise (2026-12-21)
- Added an opt-in model-driven integration test that gives DW a natural-language specification for minimum-cost maximum-flow, starting from a tracked incomplete implementation in a disposable Git repository.
- DW must independently produce the implementation using a residual network and an efficient shortest-augmenting-path strategy that supports negative edge costs; a protected 10-case suite checks residual rerouting, negative costs, capacities, unreachable sinks, validation, immutability, and scaling.
- The harness verifies the acceptance tests remain unchanged and that only the implementation file is modified. This specifically exercises the LLM-backed generation path, unlike the earlier registered-task tests that supplied the implementation text.
- The integration test is opt-in because ordinary PR CI intentionally has no model runtime/provider configured; it must be run with an explicitly configured local model or authorized Gemini provider. A passing ordinary CI run alone does not count as passing this model-driven challenge.
- The PR validation workflow now runs this opt-in challenge automatically when the Gemini API secret is configured; otherwise it emits an explicit notice and keeps the normal CI path offline.


## DW identity contract (2026-12-21)
- Added a canonical, versioned DW identity contract: name/full name, standalone-worker profile, purpose, operating principles, responsibilities, authority boundaries, and explicit separation from ENCEP.
- Integrated identity loading and fingerprinted, idempotent identity establishment into Runtime's append-only hash-chained SQLite journal. Contract revisions create new events; previous identity evidence is not overwritten.
- Added bounded development-milestone journaling that accepts only an allowlist of metadata fields, avoiding arbitrary payload persistence. Task execution, dispatch, generation, repair, and review milestones are recorded in the same identity-linked history.
- Injected the canonical identity into the local coding prompt as trusted runtime context; the prompt explicitly distinguishes DW from ENCEP and requires the worker to stop on authorization conflicts.
- Added `python -m dw_engine identity` for deterministic self-identification and memory-integrity inspection; workflow preflight now reports DW identity ID/name/fingerprint.
- Added deterministic write-denial for known secret/credential paths, including `.env*`, sensitive directories, SSH private-key names, and private-key container extensions; a regression test proves an explicit task path allowlist cannot override this boundary.
- Protected the canonical identity module and charter from worker patch execution; only an owner-approved repository change can revise DW identity, with an auditable commit and new identity fingerprint event on the next Runtime initialization.
- Added an identity charter and focused regression tests. This establishes a machine-readable software identity contract; it does not imply consciousness or bypass runtime authorization gates.
- Validation status: tests were added but have not yet been executed in this change.


## Focused assessment switched to Low Level (2026-12-21)
- Replaced the PR validation workflow's focused High-Level algorithm assessment with `python tests/test_dw_basic_coding.py`.
- Removed the Ollama installation/model provisioning step from this focused assessment because the Low-Level registered-task Runtime test does not require a model endpoint.
- Kept the opt-in High-Level test file available but it is no longer invoked by the PR workflow.


## Human clarification protocol (2026-12-21)
- Added a structured `NEEDS_INPUT` response contract. The local coding engine can ask one actionable owner question when required information cannot be safely inferred; exhausted generation attempts now produce a pending question instead of silently guessing or retrying indefinitely.
- Pending questions are written atomically to `.dw/clarification-request.json` with a stable request ID, bounded question/reason/missing-information fields, and no implicit permission expansion.
- Added CLI commands to inspect and answer the exact pending request. Answers are request-ID-bound and injected into the next generation as owner-provided task context; stale answers are ignored.
- Updated the opt-in High-Level assessment to report `NEEDS_INPUT` (skip with the actual question) rather than count it as a pass or a generic failed implementation.
- Added regression coverage for question validation, persistence, answer matching, and stale-answer rejection. CI now runs the clarification contract checks and uploads any pending question artifact.
- Capability assessments were not run during implementation; routine CI validation is permitted. 


## Evidence-led recovery hardening (2026-12-21)
- Added deterministic failure classification for malformed JSON, summary metadata, stale/mismatched patches, scope violations, destructive rewrites, source-contract errors, assertion failures, runtime exceptions, timeouts, unavailable tooling, and authorization boundaries.
- Expanded the engineering reasoning protocol to require root-cause tracing, impact mapping, evidence/hypothesis separation, invariant repair, regression-case derivation, and explicit escalation criteria.
- Increased generation recovery from three to five materially different strategies. The retry context now emphasizes source re-anchoring, minimal invariant repair, and reconciliation of task/acceptance/source/validator evidence.
- Short/overlong summaries are normalized as deterministic metadata instead of wasting a full generation round.
- Exhausted attempts now create a task-specific question requesting expected production behavior and a verifiable example, with the failure class and concrete evidence attached. This replaces the previous generic "what should I confirm?" question.
- Added regression tests for failure classification, secret redaction, mechanical-vs-owner escalation, and authorization-safe behavior.
- Capability assessments remain disabled unless the owner explicitly issues `uji`; only routine CI validation is permitted.


## Public development and memory policy alignment (2026-12-21)
- Reaffirmed that the DW repository remains public throughout development; repository visibility must not block standard CI, scheduled/manual engineering runs, branch creation, or PR creation.
- Made privatization a readiness checklist action only, to be performed when DW is judged ready for operational use.
- Clarified that the standard workflow uses runner-local ephemeral SQLite memory and does not depend on private-repository access; cross-run memory continuity is not guaranteed in this mode.
- Kept the optional GitHub-branch SQLite snapshot adapter fail-closed on public repositories. This guard protects private memory and applies only to the optional snapshot transport, not normal DW engineering.
- Explicitly prohibited publishing SQLite/WAL/SHM files, memory snapshots, credentials, tokens, private keys, or user/private data in public commits or artifacts.
- Reaffirmed that public repository visibility does not grant DW permission to modify itself.
- No tests or capability assessments were run; this change updates policy/documentation and adapter documentation only.


## Critical audit remediation — external target and authority boundaries (2026-12-21)

- Made the entire DW checkout immutable to worker patch execution, including src/, app/, lib/, and scripts/; added a repository identity guard at the central executor.
- Required targets to be the top-level root of an existing Git repository, preventing nested-directory paths from resolving back into the DW worktree.
- Added deterministic protection for authentication, authorization, identity, session, cryptography, permission, RBAC, and security-policy path families; expanded task-risk classification for security-sensitive wording.
- Added a pre-generation guard so the generator refuses to run against DW itself before invoking a model.
- Changed workflow generation and independent review to run trusted DW entry-point scripts as subprocesses with the explicitly selected target checkout as their working directory. Relative memory paths now resolve against that target; legacy JSON and reviewer artifacts are directed to the configured memory directory outside tracked target files.
- Made reviewer model selection strict: the reviewer must be explicitly configured and its identifier must differ from the coder; silent coder fallback is rejected.
- Made high/critical risk execution unconditionally fail closed. The legacy boolean parameter is retained for compatibility but cannot authorize execution.
- Removed the hosted workflow's unpinned Ollama installer and model downloads. Hosted scheduled/manual runs now explain that generation against the DW engine checkout is disabled; local CLI execution must explicitly select an external checkout.
- Updated architecture, repository rules, README, and public-memory policy to state the supported boundary and avoid claiming unsupported hosted external-target automation.
- No capability tests, unit tests, integration tests, or benchmarks were run (pending uji). PR CI compilation and diff validation remain the verification gate.


## External runner, reviewer binding, and local memory continuity (2026-12-21)

- Added `dw_engine.runner` and the `dw-workflow run` command for an explicitly selected external Git repository. It requires a clean checkout, creates a detached disposable worktree, and emits a patch plus JSON evidence only after the existing deterministic validation, quality, and independent-review gates pass.
- The runner does not apply changes to the target checkout, commit, push, create a PR, or deploy. DW's own repository is rejected before generation.
- Generator and reviewer subprocesses now receive an explicit environment allowlist; unrelated process variables and GitHub/cloud credentials are not inherited.
- Bound reviewer evidence to the exact changed-path set, diff SHA-256, base commit, and the unified pipeline's validation/quality results. The reviewer now requires explicit passing evidence for every deterministic check and aggregates path attestations from its actual diff chunks rather than self-asserting full coverage. Reviewer reports are written outside the target checkout with owner-only file permissions and per-run names.
- Added a stable per-target state directory under `~/.dw/targets/`, private directory/database/report/patch permissions where supported, a persistent local SQLite journal, bounded SQLite lock waiting, and hash-chain verification before historical memory is supplied to generation.
- Relative memory paths resolve beneath the private state directory; absolute paths are accepted only when outside the target checkout. Legacy JSON memory and review reports remain outside the target.
- Hosted Actions memory remains ephemeral by design. A hosted durable backend still requires an owner-selected private storage service, credentials, encryption/key management, backup, and retention policy; none was fabricated or enabled.
- No capability tests, unit/integration tests, algorithm assessments, or benchmarks were run (pending explicit `uji`). CI compilation and diff checks are the permitted validation gate.


## Hosted memory service — gateway security and event API continuation (2026-12-21)
- Confirmed the consolidated PR #16 already contains the Task 2 implementation: constant-time HMAC-SHA-256 verification over the exact Worker canonical request, bounded timestamp skew, UUID nonce validation, PostgreSQL-atomic replay reservation, active-installation checks, key-ID overlap, and AES-256-GCM payload encryption with authenticated metadata.
- Added the FastAPI memory-service entrypoint with documentation/OpenAPI routes disabled, a narrow route allowlist, bounded request handling, generic error responses, no-store/security headers, and request IDs. It exposes only health, event batch upload, paginated event download, and sync-state routes; no admin, shell, repository, or self-modification surface.
- Added transactional event ingestion: strict envelope and installation binding, per-installation cursor locking, contiguous local sequence enforcement, idempotent same-ID/same-digest retries, conflict rejection for changed or cross-scope IDs, AES-GCM encryption before storage, append-only inserts, and cursor updates in the same transaction.
- Added owner-scoped download and sync-state reads. Download decrypts only for the authenticated owner, verifies client envelope digests and the server event hash chain, and advances the download cursor only for returned rows. Pagination now checks one extra row to report has_more accurately.
- Added PostgreSQL-backed event API regression coverage for encrypted persistence, round-trip download, idempotent retry, changed-content conflict, batch rollback on sequence gaps, installation isolation, and bounds. Tests have been added but not run locally; routine PR CI is the permitted validation path. No capability assessments were run.
- No infrastructure, secrets, deployment, ENCEP resources, repository visibility, or DW self-modification permissions were changed.

- Follow-up hardening after the first event-API CI run: the owner-isolation fixture exposed that an unknown owner/installation pair reached the cursor foreign key before a clean authorization result. Added explicit active-installation/owner checks before cursor creation on upload, download, and sync-state paths; the regression now requires a deterministic 403. Added accurate look-ahead pagination, per-event predecessor/hash-chain verification, API-side method/query/content-type allowlists, and a pagination regression. The failed CI run was caused by the cross-owner cursor check path; the corrected code is being revalidated by the new head run.

- Event API verification: GitHub Actions run for head `1fabbe0d088bb7118ba13415009f9d30602c1e5e` completed successfully. The dedicated PostgreSQL 16 job passed all 27 service tests; the standalone DW validation and standard-library suite also passed, and the autonomous job was skipped as expected. Follow-up: changed API POST body handling to enforce the 1 MiB cap while streaming rather than buffering an unbounded request before checking its size.


## Hosted memory snapshots and integrity continuation (2026-12-21)
- Added migration 002 for immutable snapshot version history, compare-and-swap snapshot heads, and append-only owner tombstones. Migration 001 remains unchanged; schema evolution is additive and checksum-protected.
- Added encrypted internal snapshot promotion with per-installation version locking, monotonically increasing coverage, authenticated metadata, previous-snapshot linkage, and fail-closed restore after event-chain verification. Snapshot operations are deliberately not exposed as public HTTP routes.
- Added hash-chain verification and idempotent append-only integrity checkpoints with bounded sequence ranges and metadata-only audit records.
- Added owner-directed tombstones as logical deletion markers; history remains immutable, but download pagination and sync state report the cutoff, old events are not redelivered, and retries for tombstoned event IDs are rejected. No public tombstone/admin endpoint was added.
- Added PostgreSQL regression tests for snapshot promotion/restore/CAS, tombstone invalidation, integrity checkpoints, and event-chain cursor rejection. CI validation is pending; no local capability assessments or manual tests were run.

- Task 4 CI result: GitHub Actions run `50776684488` passed all 36 PostgreSQL 16 service tests, including encrypted snapshot promotion/restore, compare-and-swap, tombstone invalidation, event-chain checks, and checkpoint idempotency. The standalone DW validation workflow also passed.
- Added tombstone-cutoff attestation to snapshot authenticated metadata and stored snapshot rows; a snapshot created after a tombstone must prove its materialized payload incorporated the current cutoff. Tombstone creation now locks the owner's installation rows in stable order to serialize with sync operations.
- Task 5 implementation: added a separate readiness probe, capped serialized API responses, aligned API and Worker download pages to 50 events under the 1 MiB response budget, and documented the owner-approved encrypted-backup/restore prerequisites. New middleware/response-bound tests are pending CI.

- Task 4 CI result: GitHub Actions run `50776684488` passed all 36 PostgreSQL 16 service tests, including encrypted snapshot promotion/restore, compare-and-swap, tombstone invalidation, event-chain checks, and checkpoint idempotency. The standalone DW validation workflow also passed.
- Added tombstone-cutoff attestation to snapshot authenticated metadata and stored snapshot rows; a snapshot created after a tombstone must prove its materialized payload incorporated the current cutoff. Tombstone creation now locks the owner's installation rows in stable order to serialize with sync operations.
- Task 5 implementation: added a separate readiness probe, capped serialized API responses, aligned API and Worker download pages to 50 events under the 1 MiB response budget, and documented the owner-approved encrypted-backup/restore prerequisites. New middleware/response-bound tests are pending CI.

- Task 5 CI result: head `25f139d33831fe5b4abdbd43750525f0c3c535a2` passed all 39 PostgreSQL 16 service tests, the Cloudflare Workers gateway type-check and runtime tests, and standalone DW validation. The earlier failure was one snapshot fixture missing the required tombstone marker; corrected and revalidated.
- Added explicit liveness/readiness non-disclosure coverage and a Worker regression for rejecting pages above 50 events. Final CI for these two additional regressions is pending.

- Latest service CI for `7e7155c9ce3d9b3dcf2629d98bfd3dba8c825319` passed all 40 PostgreSQL 16 service tests; the Workers gateway type-check/runtime tests and standalone DW validation also passed. Added an image-only Docker build and non-root runtime-user assertion to CI; the image is not pushed or deployed.

- Final hosted-memory validation on `9c2f21b687f7e60b2baf9228cd301b60279d6ebd`: PostgreSQL 16 service suite passed 40 tests; Cloudflare Workers type-check/runtime suite passed; standalone DW validation passed; Docker image built successfully and its configured runtime user was verified as `10001:10001`. No image was pushed, no Railway/Cloudflare resource was provisioned, no production secret was written, and no deployment was made.
- Clarification: snapshot tombstone metadata is an authenticated caller attestation that the materialized state incorporated the current owner cutoff; it is not physical erasure. Immutable event ciphertext remains retained, and clients must honor the returned cutoff before using local materializations.
- Task 1–5 source implementation and CI packaging gates are complete in the consolidated PR #16. Remaining work is owner-controlled operational setup (secrets, backup provider/retention approval, cloud provisioning, and deployment), deliberately not performed.


## Post-merge sync contract audit (2026-12-21)
- Reviewed the merged hosted-memory API, Worker route contract, and local sync client together rather than treating their individual CI suites as proof of end-to-end compatibility.
- Found and corrected a concrete download-page mismatch: the API and Worker cap downloads at 50 events, while the local client accepted 500 and the orchestrator defaulted to 100. The client, orchestrator, and CLI now enforce the shared 50-event maximum; all three defaults are 50. Upload batches remain independently capped at 100 across the client, Worker, and service.
- Added routine CI regression coverage for rejecting page sizes above 50 and for the orchestrator's default.
- Follow-up risk: the service returns an owner tombstone cutoff and advances its server-side delivery cursor to that cutoff. The local client now validates the cutoff and the sync orchestrator fails closed before upload/download whenever any non-zero owner cutoff exists, reporting `tombstone_reconciliation_required` and the cutoff; the CLI prints this as a blocked result and returns a non-zero exit code. This prevents a silent skip or upload of potentially stale pending data. The local cutoff is not yet persisted as an owner-visible reconciliation record, so sync remains blocked for any non-zero cutoff until a separately designed owner-visible reconciliation flow is implemented; full tombstone reconciliation and operational hosted sync readiness remain incomplete.
- No manual tests, capability assessments, algorithm assessments, or benchmarks were run. Routine PR CI is the validation path. No cloud resources, production secrets, deployments, repository visibility changes, or ENCEP resources were touched.

- Added regression coverage for malformed tombstone metadata, empty pages carrying a cutoff, and sync blocking before any upload/download when local reconciliation is required. This is a fail-closed guard, not a claim that logical deletion is fully reconciled on local materializations.
- CLI regression coverage confirms tombstone-blocked sync is reported as not OK with a non-zero exit code; pending uploads remain untouched.\n
- A second cross-layer mismatch was found during PR validation: the service's successful upload response contains per-event `duplicate` metadata and a last-accepted cursor, but no `rejected` array because invalid batches fail atomically via HTTP errors. The local client now accepts and validates the optional boolean duplicate marker and treats an omitted rejected array as empty, matching the service's actual success contract. Regression cases cover the native service response and malformed duplicate metadata.
- The same audit found that service download records include `previous_event_digest` and `event_digest`, while the local client previously required a two-field record. The client now accepts the service's four-field record and validates both digest encodings before normalizing the event for local processing; a regression test covers the native API response shape.\n- Download replay audit found a cursor-safety issue: the service persisted a monotonic server delivery high-water mark and returned it as the next cursor even when a retry request supplied an older local cursor and received only an earlier page prefix. A client could then skip unseen events. The API now returns the cursor for the page actually returned (or the tombstone-adjusted request cursor for an empty page) while retaining the monotonic server-side high-water mark separately. Added a PostgreSQL regression for a lost local acknowledgement and retry.\n

## Owner-confirmed tombstone reconciliation (2026-12-21)
- Replaced the permanent sync stop with an explicit local owner-confirmation flow. Sync remains blocked whenever the authenticated hosted cutoff exceeds the locally acknowledged cutoff, and fails closed if the server cutoff regresses.
- Added additive local SQLite acknowledgement and tombstoned-event tables. The reconciliation transaction verifies the append-only journal, records affected downloaded and already-uploaded events as logically tombstoned, advances the local cursor to the confirmed cutoff, records a metadata-only journal event, and preserves all historical rows and payloads.
- Added an active downloaded-event query that excludes locally tombstoned records while retaining the immutable audit journal.
- Added `memory-sync reconcile-tombstone --confirm-cutoff N`: it re-reads authenticated server state and only reconciles when the supplied exact non-zero cutoff matches. It performs no action on a mismatch.
- Added regression coverage for idempotency, monotonic cutoff handling, invalidation of inbox/outbox records, preserved history, exact CLI confirmation, sync resumption after confirmation, and fail-closed server cutoff regression.
- No hosted service route, cloud resource, production secret, deployment, or repository visibility setting was changed. Standard PR CI will validate the changes; no manual/capability/benchmark tests were run.
- Added a per-download-page tombstone cutoff recheck. If the owner cutoff changes after the initial sync-state read, the client now refuses to apply that page and returns a reconciliation-required result; a regressed page cutoff fails closed. This closes the sync-state/download TOCTOU window for local materialization.\n
- Post-merge documentation consistency pass: updated hosted-memory architecture status/baseline and documented exact owner-confirmed tombstone handling and separate liveness/readiness routes; removed a duplicated service operations section; removed the obsolete duplicate Task 3 block and aligned plan completion markers with verified CI and the explicit no-provisioning approval gate.


## CI and documentation checkpoint (2026-12-21)
- Confirmed the post-merge `DW Memory Service` workflow for main commit `a0e9dca10bae066fe16a4641577949cfeb20d6d9` completed successfully (run `50784276584`); the PostgreSQL schema-tests job, migration/schema checks, image build, and non-root runtime-user verification all passed.
- Confirmed there are no open PRs and the repository remains public.
- Aligned the hosted-memory architecture status and plan completion marker with the verified owner-confirmed tombstone reconciliation implementation and CI evidence. Cloud provisioning, production secrets, backup-provider selection, and deployment remain gated by explicit owner approval.


## 2026-12-21 — Cloudflare Workers + D1 migration checkpoint (PR #19)

- Approved target architecture: one DW-only Cloudflare Worker + one DW-only D1 database, replacing the planned Railway API + PostgreSQL deployment. Local SQLite remains authoritative; hosted memory is a synchronized replica.
- Audited the legacy FastAPI/PostgreSQL API, event contract, encryption, gateway authentication, snapshot, integrity checkpoint, tombstone, and sync behavior. D1 migration now includes the corresponding core tables, indexes, constraints, append-only triggers, snapshot-head version guard, and a schema-version fingerprint.
- Implemented the direct Worker API for health/readiness, signed installation authentication, bounded request parsing, AES-256-GCM event ingestion/download, cursor CAS, nonce replay protection, sync-state, owner-scoped downloads, tombstone cutoff checks, and event hash-chain validation. D1 dependent writes use ordered `DB.batch` operations; zero-row CAS outcomes are checked explicitly and concurrent identical uploads are reconciled idempotently.
- Added internal D1 maintenance operations for integrity checkpoints, snapshot create/load/restore, and owner-directed tombstones. These operations are not exposed as administrative HTTP routes.
- Integrated per-installation HMAC signing into the local SQLite sync client and CLI. Added a local-only enrollment generator that writes credentials to ignored mode-0600 files and keeps raw tokens out of SQL seeds and logs.
- Added D1/Workers integration tests for schema migrations, readiness, CAS, append-only protections, signed upload/download, replay rejection, concurrent idempotency, revocation, snapshot versioning, checkpoints, and tombstone behavior. Added a SQLite schema/CAS validation script and Python HMAC contract test.
- Updated the legacy PostgreSQL service documentation to migration-reference-only and replaced the old hosted-memory architecture note with the approved D1 target.
- CI evidence on the previous PR head: D1 schema validation passed; the existing DW standard validation passed and the autonomous job was skipped; the Worker workflow failed at TypeScript resolution for `cloudflare:workers`. Added a local module declaration after that run. A fresh latest-head Worker CI run is still required to verify type-check, Worker build, and D1 runtime tests.
- Backup review: D1 Free Time Travel provides a 7-day point-in-time recovery window, but this is not an independent off-provider backup and restore overwrites the database in place. Owner acceptance of the 7-day window remains pending; no R2 or paid backup service is permitted.
- Cost/isolation gate: Cloudflare Billing Read is unavailable to the connected authorization, so the account plan and billing state cannot be verified. No DW Worker/D1 resources, production secrets, deployment, traffic switch, or ENCEP resource changes have been made. Existing ENCEP Workers remain untouched.
- Manual capability/benchmark tests remain disabled until explicit `uji` authorization. DW self-modification remains prohibited; the autonomous workflow job was skipped.

### Next safe actions
1. Trigger and pass latest-head Worker CI; fix only routine engineering defects found by those checks.
2. Complete security review and verify the final D1 migration/schema fingerprint and Worker route contract.
3. Obtain owner acceptance of 7-day Time Travel recovery, or stop production readiness until a private zero-cost longer-retention backup exists.
4. Obtain Billing Read or owner-verifiable evidence that Cloudflare is Free and cannot incur charges; do not provision before this gate passes.
5. Provision only DW-named resources after the cost gate, verify isolation and functionality, and only then evaluate the already-approved ENCEP Worker cleanup. Never delete the Cloudflare account or any ENCEP resource before DW is independently verified.


## 2026-12-21 — D1 implementation and CI completion (PR #19)

- Completed the Cloudflare Workers + D1 migration implementation: direct Worker API, D1 schema and append-only protections, schema-version readiness marker, encrypted event upload/download, HMAC installation authentication, nonce replay protection, cursor CAS, owner-scoped downloads, internal snapshot/checkpoint/tombstone maintenance, and signed local SQLite client integration.
- Added owner-operated local enrollment generation. Raw tokens remain only in ignored mode-0600 local files; the SQL seed contains only the SHA-256 token digest. No public enrollment or revocation route exists.
- Added a shared HMAC fixture consumed by both Python and TypeScript tests, plus cross-owner event-download isolation coverage.
- Latest PR-head validation: DW Memory Worker type-check, Worker build, D1 schema/CAS validation, and all 33 Workers/D1 tests passed. DW Memory Service PostgreSQL schema tests passed. DW Standalone validation passed; its autonomous job was skipped. No manual capability tests, benchmarks, or DW self-modification were run.
- Security review completed for token hashing, HMAC canonicalization, timestamp/nonce replay protection, AES-256-GCM AAD, bounded request/response parsing, pre-auth and per-installation rate limits, owner scoping, cursor integrity, append-only triggers, error redaction, and internal-only maintenance operations. Rate limiting uses a separate numeric namespace reserved for DW; read-only inspection found no rate-limit bindings on the existing ENCEP Workers.
- Cloudflare Free-tier capacity review: Workers Free is limited to 100,000 requests/day and 10 ms CPU/request. D1 Free is limited to 500 MB per database, 5 GB total account storage, 5 million rows read/day, 100,000 rows written/day, and 10 databases/account; Time Travel recovery is 7 days. Append-only history means the 500 MB per-database cap and daily write ceiling are material constraints. Performance at maximum batch size remains unverified because benchmarks require explicit `uji` authorization.
- Backup review: 7-day provider-managed Time Travel is not an independent off-provider encrypted backup, and restore overwrites the D1 database in place. Owner acceptance of this retention window remains pending; no R2 or paid backup service was enabled.
- Cost gate remains blocked: Cloudflare Billing Read is unavailable to the connected authorization, so account plan and billing state cannot be verified. The D1 binding still uses a non-production sentinel ID; local migration command is pinned to that ID with `--local`. No DW Worker/D1 resource, production secret, remote migration, deployment, or traffic switch has been created/performed.
- Isolation: DW code/config uses dedicated names and a unique rate-limit namespace. Existing ENCEP Workers `encep` and `encep-auth-staging` remain unchanged. Full resource-level isolation verification can only occur after DW resources are provisioned. Do not delete ENCEP resources before that verification.

### Remaining gates
1. Verify the Cloudflare account is Free and cannot incur charges (Billing Read or equivalent owner-verifiable evidence).
2. Obtain owner acceptance of the 7-day Time Travel recovery window, or keep production blocked until an approved independent private backup exists at Rp0.
3. After both gates pass, provision only DW-named Worker and D1 resources, set DW-only secrets, run operational acceptance, and verify resource isolation.
4. Only after DW is operational and independent, evaluate the already-approved cleanup of `encep` and `encep-auth-staging`. Never delete the Cloudflare account.


## 2026-12-22 — Four-level algorithm and coding assessment
- Added `tests/test_four_level_algorithm_coding.py` to assess DW Runtime task execution across four increasing tiers in a disposable Git repository.
- Level 1 (basic): run-length encoding and binary search; Level 2 (intermediate): Dijkstra shortest path; Level 3 (advanced): deterministic topological sorting and cycle detection; Level 4 (expert): min-cost maximum-flow with residual rerouting and negative edge costs.
- Each tier has eight protected acceptance cases. The harness creates implementation and test files through registered Runtime tasks, executes each tier's test suite with bounded subprocess timeouts, and verifies the expected files exist.
- The exercise never targets DW source, project memory, production data, credentials, or external repositories. This is a deterministic registered-task/runtime assessment, not proof of model-driven independent coding or full autonomous intelligence.
- Validation status: added to the existing PR branch; execution and CI result are pending.


## 2026-12-22 — Elite-level algorithm and coding assessment
- Added `tests/test_elite_level_algorithm_coding.py` as Level 5 (Elite), extending the existing four-level assessment without rewriting its earlier tiers.
- Elite problem: multi-objective constrained route search over time, cost, and risk; maintain Pareto labels, enforce cost/risk budgets, avoid cycles, validate malformed/non-finite/negative metrics, preserve input, and return deterministic lexicographic results.
- Eight acceptance cases cover feasible-route selection, objective tie-breaking, cost and risk constraints, Pareto-frontier preservation, zero-metric cycles, unreachable/infeasible routes, validation, and input immutability.
- The Runtime exercise creates implementation and acceptance files only in a disposable Git repository through registered tasks, with a bounded subprocess timeout. It does not target DW source, project memory, production data, credentials, or external repositories.
- Execution status: NOT RUN by design. The user requested adding the assessment, not running it; optional capability/algorithm assessments remain gated by explicit `uji` authorization. No claim of Elite-level capability or passing results is made.


## Unified Brain control-plane completion stream (2026-12-22)
- Owner explicitly authorized an integrated remediation of the Unified Brain audit findings. Work is performed externally on `feat/unified-brain-complete-control-plane`; DW worker self-modification remains prohibited.
- Added a fail-closed authority policy for canonical DW identity, external-target isolation, zero-budget enforcement, high/critical risk denial, secret denial, and separately disabled merge/deployment/paid-resource operations.
- Added an objective engine with duplicate/unknown dependency rejection, cycle detection, deterministic readiness, explicit activation, and evidence-backed acceptance.
- Added a specialist orchestrator that requires both declared capability metadata and an explicitly bound trusted handler; every invocation passes through policy and records a bounded outcome in the Brain journal.
- Reworked UnifiedBrain to expose objective selection, lifecycle, capability invocation, last observation/decision, consistent status mapping, and fail-closed error recording while retaining Runtime specialists as the implementation adapters.
- Added focused regression coverage for policy denial, objective dependency lifecycle, adapter binding/invocation, and Brain audit journaling.
- This is a bounded control-plane integration, not permission to enable unattended worker execution. Full workflow lifecycle, durable checkpoint restore, cross-process session recovery, resource telemetry, and end-to-end external-target lifecycle remain separate proof obligations until implemented and validated.
- Validation: pending CI on the PR head. No capability benchmark, algorithm assessment, merge, deployment, paid resource, credential access, or production data mutation was performed.


## Unified Brain control-plane integration follow-up (2026-12-22)
- Extended the integrated PR with verified global task-state reconciliation from the append-only journal and bounded local checkpoint create/restore.
- Checkpoint restoration now rehydrates objective definitions, dependency links, lifecycle states, acceptance evidence, prior decision, and Brain status; invalid checkpoint structures fail closed.
- Corrected empty/ineligible mission handling so an empty or unresolved objective set reports NEEDS_OWNER rather than falsely claiming COMPLETE.
- Tightened external execution policy to require an explicit target repository for write/patch/task operations; canonical DW self-target remains denied.
- Added regression coverage for checkpoint rehydration and empty mission state. CI remains pending/not yet observed; optional capability and algorithm assessments remain unrun.


- Added `run_cycle()` as a single bounded observe → reconcile → decide → checkpoint tick. It never starts worker execution automatically; task execution remains a separate explicit, policy-gated adapter call.
- Hardened the policy further: DW budget is fixed at zero, non-finite cost values are denied, self-modification and secret access cannot be enabled through policy configuration, and merge/deployment require both explicit policy enablement and operation-scoped owner approval.
- CI evidence for commit `27de6a7c515773548a98d24a67919b3259a2baa7`: DW Standalone Autonomous Engineering run `50880604929` completed successfully; runtime preflight, compile/diff validation, and complete standard-library test suite all passed. Autonomous job was skipped as designed. DW Memory Service run `50880604663` was still running when recorded; it is separate from Brain unit validation.


- Replaced free-form objective acceptance strings with structured evidence records containing criterion, source, SHA-256 digest, verifier label and pass state. Checkpoint restoration revalidates evidence structure, acceptance-criterion coverage, and dependency acceptance. This is provenance metadata, not cryptographic proof of verifier identity.


- Connected UnifiedBrain to the Runtime composition root through a lazy `runtime.brain` property. Workflow preflight now observes/reconciles via Brain, and the existing explicit-target generation entrypoint consults Brain's external-target policy before execution.
- Bound trusted deterministic Runtime specialists behind the registry/orchestrator for repository discovery, dependency planning, quality assessment, bounded recovery, memory verification/evidence, and gated lifecycle transitions. Model generation, patch writing, GitHub writes, merge, and deployment remain outside the Brain handler registry.


## Unified Brain integration validation checkpoint (2026-12-22)
- Final code head before this log-only update: `86d8af97fa50397e82622a316b303b22004aa30b`.
- DW Standalone Autonomous Engineering PR run `50881339166` passed: Runtime preflight, `git diff --check`/Python compile validation, and all 259 standard-library tests passed (1 pre-existing opt-in test skipped). Autonomous job was skipped as designed.
- The Brain control-plane regression suite covers authority denials, objective DAG and evidence acceptance, checkpoint restoration, explicit handler binding, Runtime specialist adapters, bounded control cycle, workflow preflight integration, and high-risk transition denial.
- No capability/algorithm benchmark, unattended worker cycle, merge, deployment, paid resource, secret access, or production data mutation was performed. PR #22 remains open; no merge is claimed.


## Mission linkage and capability registry checkpoint (2026-12-22)
- Objectives now support explicit task-ID links. Brain plans only the linked task set for an active objective and delegates dependency ordering to Runtime; missing task IDs fail closed.
- Observation now includes policy state and per-capability handler-binding health. Health is deliberately limited to local registered handler completeness, not remote service or process health.
- CI evidence for commit `1d85dcc35933554c4298de7a2274b7dfa3a9a9d7`: DW Standalone Autonomous Engineering run `50881640252` passed Runtime preflight, compile/diff validation, and all 261 standard-library tests (1 opt-in test skipped). Autonomous job skipped by design.


## 2026-12-22 — Unified Brain hardening and DW Terminal Android

- Hardened `AuthorityPolicy` with an explicit known-operation allowlist and fail-closed denial for unknown operations. Added the declared in-process Runtime adapter operation names to the safe allowlist; target, budget, risk, secret, self-modification, merge, and deployment restrictions remain in force.
- Reworked EngineeringMemory verification to stream the complete journal; added bounded ascending/descending sequence-cursor pages. Learning context now retrieves the newest matching repair evidence across the full history.
- Reworked global-state reconciliation and checkpoint restoration to scan every page of the verified journal instead of only the newest 1,000 events.
- Added focused regression coverage for unknown-operation denial, more-than-1,000-event pagination, historical task reconciliation, old checkpoint restore, and old learning evidence.
- Added the owner-authenticated DW Terminal WSGI mailbox using private SQLite WAL storage, bounded message payloads, token comparison, idempotent message IDs, and separate owner-to-DW / DW-to-owner directions. The bundled responder only handles `/help`, `/status`, `/memory verify`, and `/brain cycle`; free text is acknowledged without shell execution or repository modification.
- Added native Kotlin Android app scaffolding with HTTPS-only API client, encrypted owner-token storage via Android Keystore, message send/inbox polling, and a GitHub Actions debug-APK build workflow. The workflow retains the debug APK for seven days; it does not sign or publish a release.
- Documented local setup and deployment boundaries. No cloud resource, domain, production secret, paid service, merge, deployment, or production data write was performed.
- Validation status: focused tests and the Android build workflow have been added but their latest-head CI results are pending. No optional capability/algorithm assessment was run. The debug app polls only while active; background notifications, remote HTTPS endpoint provisioning, trusted cryptographic verifier identities, and cross-host recovery remain open work.


### Verification update — 2026-12-22

- Added a trusted evidence-verifier callback to ObjectiveEngine and UnifiedBrain. Acceptance and restoration of accepted objectives now fail closed when no verifier is configured or when the verifier does not return an explicit `True`. The record digest and verifier label alone are not treated as proof of authenticity.
- UnifiedBrain now attempts to restore its newest verified local checkpoint during initialization. A malformed or unverifiable checkpoint blocks startup rather than silently resetting the Brain. This is local SQLite restart recovery only, not cross-host recovery.
- Latest DW Standalone Autonomous Engineering PR run `50886248915` passed Runtime preflight, standalone validation, and all 273 standard-library tests (1 opt-in capability/algorithm assessment skipped).
- Latest DW Memory Service PR run `50886248898` passed schema tests, migration/schema validation, container build, and non-root runtime-user verification.
- DW Terminal Android debug APK build run `50886248882` was still running at this checkpoint; no APK artifact is claimed until the build and upload steps complete.
- No deployment, production secret setup, cloud resource creation, merge, optional capability assessment, or production data write was performed.


### Additional control-plane and communication integration

- Expanded the default UnifiedBrain registry with deterministic bindings for state reconciliation, checkpoint create/restore, objective decision/activation/planning/acceptance, one bounded control cycle, and review-coverage verification. Model generation, patch writing, arbitrary shell, GitHub writes, merge, deployment, and self-repository modification remain deliberately unbound.
- Added persisted DW-to-owner notifications for task dispatch, accepted external-target generation, and generation blocked by validation/review. The Android app retrieves these from chronological mailbox history while active; this is not push/background delivery.
- Hardened the mailbox further: private database directory required, 0600 database file, loopback-only HTTP bind, and 60-request-per-minute client throttling. Added regression tests for notification delivery, public-directory rejection, and rate limiting.
- The most recent full Python CI before these final registry/notification changes passed 273 tests (1 opt-in test skipped); the latest head's rerun is pending. A debug APK artifact was successfully built and uploaded by run `50886538950` (artifact `dw-terminal-debug-apk`, approximately 9 MB, seven-day retention); a newer run is being built for the latest branch head.


### Latest-head CI confirmation — 2026-12-22

- PR #22 head `2941a5582f3d39d30ef6203a0f5ca63743aedbcf`: DW Standalone preflight and validation passed; **276 standard-library tests passed, 1 opt-in test skipped** (run `50887452517`). This includes the expanded capability registry, terminal notifications, mailbox privacy checks, and rate-limit regressions.
- DW Memory Service run `50887452554` passed PostgreSQL schema/migration tests, container build, and non-root runtime-user verification.
- DW Terminal Android run `50887452525` was still building the debug APK at the time of this entry; the earlier build `50886538950` succeeded and uploaded the installable debug APK artifact.
- No deployment, resource provisioning, production secret creation, merge, optional capability assessment, or production data write occurred.


### Final verification confirmation — 2026-12-22

- Latest code head tested: `2941a5582f3d39d30ef6203a0f5ca63743aedbcf`; subsequent commit `04e675d3b1b1489d82a3240fcb2b48c3204ae51f` changed only this work log.
- DW Standalone run `50887452517`: preflight and validation passed; 276 tests passed, one opt-in test skipped.
- DW Memory Service run `50887452554`: schema/migration tests, container build, and non-root runtime-user verification passed.
- DW Terminal Android run `50887452525`: Kotlin native debug APK build and artifact upload passed. Artifact ID `17476080418`, name `dw-terminal-debug-apk`, size 9,061,733 bytes, SHA-256 `1c3810c5784bc768f658890369accf80f364ff4f5c73a21bdbc938d1d99137b0`, expires 2026-12-28 20:06:41 UTC.
- The APK is a debug build, not a signed release. No public HTTPS endpoint, Cloudflare Worker/D1 provisioning, production secret, merge, or deployment was performed.


## 2026-12-22 — DW Terminal remote mailbox implementation (in progress)

- Owner confirmed the architecture: reuse the dedicated DW Memory Worker + D1, with a short-lived GitHub Actions runner polling the mailbox every five minutes. No new paid service or ENCEP resource is involved.
- Disabled Worker Preview URLs on the existing `dw-memory-worker`; re-read the subdomain settings and verified previews are disabled while the primary workers.dev endpoint remains enabled.
- Read-only D1 inspection confirmed the dedicated `dw-memory-db` contains migration 0001 and the existing memory tables, with no owner installations or memory events. No owner data was written.
- Added migration 0002 for an owner-scoped terminal mailbox, HMAC-authenticated send/history/claim/reply routes, bounded claims, ten-minute abandoned-claim recovery, and an Actions runner. Android client now signs gateway requests using the existing canonical HMAC contract.
- Added route-boundary tests and extended the SQLite migration checker. Added setup documentation and a five-minute scheduled/manual GitHub Actions workflow with contents:read only.
- Important remaining work: verify the latest PR-head CI; inspect and fix any compile/runtime issues; update Worker readiness to require migration 0002 (implemented in code); deploy/migrate only after all validation is green and only within the approved DW Worker/D1 resources; create owner enrollment locally and have the owner configure GitHub Actions secrets without exposing the raw token in chat.
- No merge, deployment, remote D1 migration, owner enrollment, secret creation, or production message writes have occurred in this session. No ENCEP resource was accessed or changed. Billing Read remains unavailable; do not claim account-wide zero-cost status, and do not use paid resources.
- The scheduled runner provides best-effort delivery about every five minutes, not instant or guaranteed background delivery. Android foreground history polling is every five seconds. No push notification or continuous hosted process is claimed.

## 2026-12-22 — DW Terminal near-real-time transport (in progress)

- Owner approved the near-real-time communication architecture. Work is isolated on branch `feat/dw-terminal-realtime`; no production deployment, D1 migration, secret creation, paid resource, merge, or DW self-modification by the DW runtime has occurred.
- Added a SQLite-backed Durable Object class for owner-scoped, hibernatable WebSocket sessions. The channel is notification-only and carries message-history cursor hints; message bodies remain in the existing encrypted D1 mailbox.
- Added an authenticated `GET /v1/terminal/stream` route. The Worker authenticates the existing installation HMAC contract and strips bearer/HMAC credentials before handing the WebSocket request to the Durable Object.
- Added best-effort `workflow_dispatch` from the Worker after a new owner message is durably inserted. The dispatch uses optional Worker secret `DW_TERMINAL_GITHUB_TOKEN`; if unavailable or rejected, the five-minute scheduled runner remains the fallback.
- Added owner reply notifications after the runner persists the encrypted reply. Android now opens an HMAC-authenticated WebSocket and fetches message bodies through the existing authenticated HTTP history API; the existing polling loop remains in place as fallback.
- Added route-boundary tests for stream authentication and method restrictions, plus architecture/activation documentation.
- Remaining before review: inspect all changed files, correct any compile/runtime defects, complete WebSocket/dispatch regression coverage, and obtain latest-head CI evidence. Android WebSocket reconnection behavior and deployment activation remain to be verified.
- Activation still requires the owner to configure a repository-scoped GitHub token with Actions: write as Worker secret `DW_TERMINAL_GITHUB_TOKEN`, and separately approve deployment of the new SQLite Durable Object class. No token value is requested in chat. Cloudflare Free quotas apply; no paid usage is authorized.

### Near-real-time follow-up

- Android now retries the WebSocket connection after a close or connection failure, while its existing five-second HTTP history polling remains active.
- Runner dispatch now goes through the owner-scoped Durable Object and is debounced to one dispatch attempt per owner per ten seconds. Failed dispatches release the cooldown; missing token or unavailable Durable Object leaves the scheduled runner as fallback.
- The dispatch token is consumed only by the Durable Object runtime and is never sent to Android or included in WebSocket messages.
- Current PR: #23, draft, branch `feat/dw-terminal-realtime`. CI was queued for the preceding head; the latest commits require fresh latest-head results. No test/build pass is claimed yet.

## 2026-12-22 — Runner 403 diagnosis and isolation hardening

- Inspected failed manual runner execution 50954288650 on commit 28c24c5: checkout and Python setup succeeded; failure occurred on the first authenticated POST to `/v1/terminal/runner/claim`.
- The runner previously discarded the gateway response body, preventing distinction between Worker authorization errors and an upstream edge denial. Updated diagnostics to expose only a bounded stable error code and request ID; response bodies and credentials are never printed.
- Read-only D1 inspection confirmed the `dw-owner` installation row is active and has a 64-character SHA-256 token hash. This does not prove that the GitHub Actions installation token matches the stored hash.
- Main Worker source maps HTTP 403 on this claim path to `installation_revoked`; a token-hash mismatch maps to HTTP 401. The next runner attempt will capture the safe error code to resolve the remaining discrepancy.
- Found a separate boundary defect: the hosted runner passed the checked-out DW repository as Runtime's repository root, contrary to PROJECT_RULES.md. Changed the runner to use a private ephemeral context directory under RUNNER_TEMP instead, preventing the terminal responder from treating DW's own source tree as its runtime target.
- These fixes are committed to the existing PR #23 branch only. No deployment, merge, production D1 write, secret read, or paid resource use occurred.


## 2026-12-22 — Latest PR #23 CI and runner diagnostic follow-up

- Reviewed PR #23 head `451dacd180165e70579012226c7fce4e462b693a`; the branch is 24 commits ahead of main and has no base-branch divergence.
- Latest-head GitHub Actions all completed successfully: DW Memory Service run 50956266345, DW Memory Worker run 50956266311, DW Terminal Android run 50956266536, and DW Standalone Autonomous Engineering run 50956266343. The standalone autonomous job was skipped by design because the roadmap remains empty and no task is authorized.
- Android debug APK workflow completed successfully for this exact head. This is a CI artifact, not a signed release and not proof of a live Worker/WebSocket connection.
- Reviewed the runner's new bounded HTTP error classification: it records only allowlisted content type, server family, stable error code, and request/cf-ray identifier; response bodies and credentials remain excluded. The runner runtime root is isolated under RUNNER_TEMP rather than the DW checkout.
- Reviewed the new Durable Object notification channel and Android WebSocket transport. The channel carries cursor-only events; message bodies continue through the authenticated encrypted-history API. The five-minute HTTP/Actions fallback remains.
- Remaining blocker: the prior manual mailbox runner attempt returned HTTP 403 with no useful response metadata. The latest diagnostic code has not yet been exercised by a new manual workflow run, so the edge-vs-Worker cause remains unresolved.
- PR #23 remains open and draft. No merge, deployment, Durable Object activation, D1 write/migration, secret read/change, ENCEP resource change, or paid service was performed.


## 2026-12-22 — Cloudflare 403 envelope diagnosis

- Reviewed manual runner run 50956968430 on PR #23 head `1c41ab9`. The gateway returned HTTP 403 with `content-type=application/json`, `server=cloudflare`, and Cloudflare Ray ID `a6dbcb89fcc1a159-IAD`; the response did not match the DW Worker's `{error, request_id}` envelope.
- Read-only Cloudflare Worker architecture inspection confirmed the deployed `dw-memory-worker` is still on the 2026-12-22 02:26 deployment, with observability logs/traces disabled and without the PR #23 Durable Object binding. This is a separate deployment-state finding; it does not by itself prove the source of the runner 403.
- Updated the runner to recognize Cloudflare's standard `{success, errors, messages}` envelope and expose only a bounded numeric upstream error code, never provider message text or response body. Added unit coverage for both Cloudflare envelope errors and normal DW Worker errors.
- Latest PR #23 branch now includes the diagnostic enhancement and tests. A new manual runner execution is still needed to obtain the numeric Cloudflare error code.
- No Cloudflare settings, Worker deployment, D1 data, secrets, ENCEP resources, or paid services were changed. No merge or Durable Object migration was performed.


## 2026-12-22 — Runner 403 response-shape diagnostics

- Confirmed the latest PR-head CI completed successfully across DW Memory Service, DW Standalone Autonomous Engineering, DW Memory Worker, and DW Terminal Android; the Android debug APK was built and uploaded as artifact `dw-terminal-debug-apk` (artifact ID 17503374676, SHA-256 `d400f94f93a7b61ee8cd19c0719e07224177cfd9aeb5234602c358cf03beb7f9`).
- The latest manual runner attempt on the diagnostic commit still returned HTTP 403 from Cloudflare with JSON content type, but the bounded parser could not identify a known error envelope. The response body and credentials were not logged or exposed.
- Added redacted response-shape metadata only: bounded byte count, truncated SHA-256 fingerprint, JSON top-level shape, allowlisted key names, and allowlisted nested error-key names/types. No response values, provider message text, tokens, or request bodies are emitted.
- Extended the runner regression test to assert the new safe shape metadata and continued non-disclosure of provider message text.
- No production Worker, D1, secrets, Durable Object binding/migration, deployment, or merge was changed. PR remains draft; latest diagnostics CI is pending.


## 2026-12-22 — Cloudflare workers.dev Error 1010 root-cause fix

- Identified the exact 403 cause from Cloudflare documentation: Error 1010 Browser Integrity Check can block the default Python `urllib` User-Agent on `workers.dev` hostnames. Cloudflare's documented remedy is a descriptive application User-Agent; no Access policy, token rotation, or security bypass is needed.
- Updated the GitHub Actions runner request to send `User-Agent: DW-Terminal-Runner/1.0`, preserving the existing HMAC authentication, endpoint, and all security controls.
- Added a regression assertion that the outbound request carries the descriptive User-Agent. CI is the next validation gate; no local tests or capability assessments were run in this session.
- No Cloudflare security settings, secrets, D1 records, Worker deployment, paid services, or ENCEP resources were changed. No merge or deployment was performed.


### CI confirmation for Cloudflare User-Agent fix — 2026-12-22

- PR #24 head `ab083c506c9cf97e860ee3c7b2c03bc54ae29ce3` passed the DW Standalone Autonomous Engineering validation workflow (run `50962809077`): Runtime preflight, standalone validation, and **278 standard-library tests passed; 1 opt-in test skipped**. The new `test_terminal_runner` diagnostics tests passed, including the descriptive User-Agent assertion.
- DW Memory Service workflow run `50962809038` passed PostgreSQL migration/schema tests, container build, and non-root runtime-user verification.
- The live mailbox runner has not yet been manually dispatched against this PR branch, so the end-to-end Cloudflare request is still awaiting confirmation. PR #24 is mergeable with no reported base conflict; no merge or deployment is claimed.


## 2026-12-22 — DW Terminal owner login usability follow-up

- Android login screen now pre-fills the dedicated DW Worker HTTPS origin and labels the credential as an Owner enrollment token, explicitly distinguishing it from a GitHub PAT. The token remains password-masked and is saved only through the existing Android Keystore-backed vault.
- Added `docs/DW_TERMINAL_OWNER_LOGIN.md` describing safe owner-token recovery: generate a replacement token/hash in a trusted local terminal, update only the existing `dw-owner` D1 token hash, set the three runner GitHub Actions secrets, then enter the same raw owner token in Android. It warns not to paste secrets in chat or repository content and requires exactly one D1 row to be updated.
- This change does not reveal or recover the existing raw token, does not write production D1, alter GitHub secrets, deploy Worker/DO, or claim end-to-end login. Owner must perform the secure token reset/configuration steps. CI and a fresh Android APK artifact remain pending.


### Owner login verification follow-up — 2026-12-22

- Corrected the Android access action: it now performs an authenticated inbox request before saving the owner token to Android Keystore. A failed authentication is displayed as a login failure and the token is not persisted.
- Renamed the action to “Hubungkan & simpan” and updated owner setup documentation to explain the verification-first behavior.
- Changes are in PR #25; latest branch head: 12a800ed453f5de783b147f44db45b49480d474a.
- CI for this latest head has not yet been observed. No D1 writes, GitHub secret changes, Worker/DO deployment, merge, or paid resources were performed.


### Verified owner-login APK build — 2026-12-22

- Latest PR #25 head `0b81f0c9b8485294e2b47b518af93493b9a08881` completed CI successfully: DW Standalone Autonomous Engineering run `51017792587`, DW Memory Service run `51017792582`, and DW Terminal Android run `51017792861`.
- Android job `build-debug-apk` completed both Build debug APK and Upload debug APK successfully. Artifact `dw-terminal-debug-apk`, ID `17530300581`, size 9,614,100 bytes, SHA-256 `4c0d167eb74f1214c399fbf8bda227167e09516ab6d8342b5d0a3bf00050e301`, expires 2026-12-29 09:07:36 UTC.
- Downloaded and inspected the artifact archive; it contains `app-debug.apk` (10,027,601 bytes). This confirms the APK build artifact exists, not live owner authentication.
- PR #25 remains open and mergeable. No D1 writes, GitHub Actions secret changes, Worker/DO deployment, merge, paid service, or production login verification occurred.


## 2026-12-22 — DW Terminal Matrix login theme

- Reworked the native Android Terminal login into a minimal Matrix-inspired screen: pure black background, neon-green DW monospaced mark centered above a centered masked owner-token field, and a compact icon-only connect action.
- Removed visible server URL, login headings, explanatory copy, status text, chat history, and message composer from the login state. The DW command/message composer is rendered only after successful owner authentication.
- Applied a black/green Matrix palette to the authenticated terminal screen as well. Logout returns to the minimal login screen and clears the local token.
- The HTTPS gateway remains preconfigured in code; the owner token remains protected by Android Keystore and is persisted only after authenticated inbox verification succeeds. Login errors are transient Android toasts rather than additional login-page text.
- Android CI/build evidence for this UI revision is pending; no deployment, D1 write, secret change, or merge was performed.


## 2026-12-22 — DW Terminal one-command owner enrollment

- Added `scripts/setup-dw-terminal-owner.sh` to reduce owner provisioning to one Codespaces command. It verifies the active repository and exact existing `dw-owner` row, creates a replacement random token locally, updates only that row's SHA-256 token hash, verifies the hash, and configures the three existing GitHub Actions secrets through authenticated `gh` CLI calls.
- The raw token is never included in SQL, passed as a command-line argument to `gh`, committed, or printed until all provisioning steps succeed. Temporary token/environment/SQL files use mode 0600 under ignored `.dw/enrollments/`; successful setup removes them and prints the token once for entry into the Android app. Failed setup retains private recovery files.
- Extended `create_installation.py` with an explicit `--replace-existing` mode while preserving the default new-installation INSERT behavior. Added standard-library regression tests for the rotation SQL, token/hash separation, and private file permissions; CI now syntax-checks the setup shell script.
- Android now attempts automatic authentication using the token already stored in Android Keystore. If the network is temporarily unavailable, the saved token remains available for a manual retry. The first successful login still verifies the gateway before storing the token.
- Updated the owner-login guide and Worker README to document the one-command setup. No production D1 update, GitHub secret mutation, Worker/DO deployment, paid service, merge, or ENCEP resource change was performed by this implementation.
- Latest implementation head: `eb622a8f5a42bf31b77ca5862023abef318eb783`. CI results and a fresh APK artifact are pending.


- Enrollment ordering was hardened: GitHub runner secrets are configured before the D1 token-hash rotation, so a failed CLI setup does not invalidate the currently working Android token. D1 is rotated only after all three secret updates succeed, and the exact hash is then verified.


### Final verification — one-command owner setup and Matrix APK (2026-12-22)

- Implementation code head `e79260d515fd43995ab3e62870517befb6690872` passed all four PR workflows:
  - DW Standalone Autonomous Engineering run `51022493293`: repository preflight, shell syntax validation, Python compile, and **280 standard-library tests passed; 1 opt-in test skipped**.
  - DW Memory Worker run `51022493451`: D1 schema validation, TypeScript typecheck, non-deploying build, and Workers runtime tests passed.
  - DW Memory Service run `51022493389`: PostgreSQL migration/schema tests, container build, and non-root runtime check passed.
  - DW Terminal Android run `51022493561`: debug APK build and artifact upload passed.
- Fresh APK artifact `dw-terminal-debug-apk`: ID `17530952687`, size 9,619,905 bytes, SHA-256 `d1872b41e61429dd379f017989d1db01b07a8dcd7dd8c783d6c9c97621b6d8cf`, expires 2026-12-29 09:31:10 UTC. Downloaded and verified as an Android APK; local path `/mnt/data/dw-terminal-matrix-owner-login-verified/app-debug.apk`, size 10,027,601 bytes, SHA-256 `acc11f1b4e061bb2eaf9f2752793f015432c496a3a124cdd1c2dced1b445d19a`.
- PR #25 remains open and mergeable. The setup script has not been run against production; no D1 write, GitHub secret mutation, Worker/DO deployment, merge, paid service, or ENCEP resource change occurred. Live owner login therefore still awaits the owner running the single setup command and entering its one-time token in the APK.


## 2026-12-23 — Owner-approved integrated DW roadmap

- Owner explicitly approved a new integrated roadmap for general intelligence, Unified Brain, coding intelligence, controlled autonomous execution, knowledge/memory, multimodal, Android/device integration, security/reliability, and continuous evolution.
- Replaced the intentionally empty reset baseline with an evidence-led roadmap (Fase 0–9). Every phase defines goal, scope, dependencies, deliverables, validation, acceptance criteria, risks, and initial status.
- Fase 0 prioritizes the Android no-reply issue and requires owner-accepted end-to-end message/reply evidence. Login success and CI success are not proof of message delivery.
- Preserved Rp0/USD0, secret non-disclosure, no unapproved production writes/deployments/merges/paid services, ENCEP resource separation, and external-only owner-authorized DW maintenance. DW worker may not modify its own repository.
- Continued the sole active PR #26; no duplicate PR was opened. This commit changes roadmap/work-log documentation only; implementation work remains pending in the same approved program.
- Capability/algorithm benchmarks remain NOT RUN until the owner explicitly says "uji". Routine CI and regression validation remain permitted.
- Initial phase states are based on current audit evidence; no phase is declared complete.


## 2026-12-23 — Owner update: sequential one-phase/one-PR policy

- Owner instructed that each roadmap phase must be delivered in its own PR.
- The current phase PR must be explicitly merged by owner command before implementation of the next phase begins; verify the merge commit on main before continuing.
- Keep at most one active phase PR and do not combine multiple roadmap phases in one PR.
- PR creation/review readiness and the general P/P command are not merge authorization. Merge only the specific PR the owner explicitly orders.
- This governance-only change is isolated on branch `docs/phase-by-phase-pr-policy`; no phase implementation, tests, builds, CI, deployment, production writes, secret changes, or merge were performed.


## 2026-12-23 — Fase 0 PR: terminal reliability and actionable diagnostics

- Isolated only Fase 0 changes from the former integrated implementation branch; no Fase 1–9 implementation is included.
- Local responder checks for an already-persisted reply keyed by the owner message ID before processing a pending message. This recovers the crash window between reply persistence and source-message acknowledgement without generating a duplicate response.
- Local responder and hosted runner now return safe, actionable failure messages containing only the exception type and next step. Exception text, owner message contents, paths, and provider/server response bodies are not exposed.
- Fase 0 remains IN PROGRESS: these changes do not prove the unresolved no-reply root cause or Android end-to-end round-trip.
- Regression tests/build/CI/device acceptance remain NOT RUN per owner validation gate. No production writes, D1/DO changes, deployment, secret mutation, paid service, or ENCEP changes.
- This branch contains only `dw_engine/terminal.py`, `dw_engine/terminal_runner.py`, `ROADMAP.txt`, and `WORK_LOG.md` for Fase 0.


## 2026-12-23 — Fase 1 PR: local inference conversation foundation

- Added a provider-neutral conversation engine with bounded chronological mailbox history, bounded context assembly, bounded output, and explicit unavailable behavior.
- Integrated only the configured loopback local inference backend; no hosted provider, API-key discovery, provider rotation, or paid/external fallback.
- Replaced the canned freeform terminal acknowledgement with a real conversation-engine call. `/status` reports safe local inference configuration metadata without disclosing the endpoint or claiming process health.
- Hosted runner restores a bounded authenticated history window into its ephemeral mailbox so multi-turn context can persist across jobs.
- Fase 1 remains IN PROGRESS: no local model availability, multi-turn acceptance, streaming, or cancellation behavior is proven.
- Tests/build/CI/benchmarks/device acceptance remain NOT RUN under the owner gate. No production writes, D1/DO changes, deployment, secret changes, paid services, or ENCEP changes.
- This PR is limited to Fase 1 files: `dw_engine/conversation.py`, `llm_provider.py`, `dw_engine/terminal.py`, `dw_engine/terminal_runner.py`, `docs/adr-local-conversation-runtime.md`, `ROADMAP.txt`, and `WORK_LOG.md`.


## 2026-12-23 — Fase 2 PR: deterministic goal graph and objective continuity

- Added a bounded deterministic goal dependency graph with duplicate/missing dependency and cycle rejection, stable topological ordering, and ready-task selection.
- Added explicit state transition rules and durable transition journaling. Starting high/critical or owner-approval-required tasks requires an explicit approval flag; the module itself does not execute tasks or grant permissions.
- Unified Brain now checkpoints immediately after objective registration, activation, and acceptance so those lifecycle changes are not silently lost on process restart.
- Fase 2 remains IN PROGRESS: no runtime persistence/recovery validation, scheduler integration, or autonomous execution is claimed.
- Tests/build/CI/benchmarks/device acceptance remain NOT RUN under the owner gate. No production writes, D1/DO changes, deployment, secret changes, paid services, or ENCEP changes.
- This PR is limited to `dw_engine/goals.py`, `dw_engine/brain/controller.py`, `ROADMAP.txt`, and `WORK_LOG.md`.


## 2026-12-23 — Fase 3 PR: bounded repository source search

- Added deterministic UTF-8 source search over explicitly selected repository roots, with path-prefix confinement, symlink avoidance, ignored-directory filtering, bounded file/result/size limits, and sensitive filename exclusions.
- Credential-like matches in source lines are redacted rather than returned verbatim.
- Exposed search as a read-only Runtime method and a fail-closed Unified Brain `repository_intelligence.search_code` capability operation.
- Existing dependency/symbol graph, external disposable-worktree runner, patch preconditions, path/risk gates, and independent-review pipeline remain the prior foundation already on main.
- Fase 3 remains IN PROGRESS: no tests/build/CI, independent acceptance, external target execution, or supply-chain evaluation was run. No DW self-modification by the worker, production writes, deployment, secrets, paid services, or ENCEP changes.
- This PR is limited to `dw_engine/search.py`, `dw_engine/runtime.py`, `dw_engine/brain/controller.py`, `dw_engine/brain/governance.py`, `ROADMAP.txt`, `WORK_LOG.md`, and `tests/test_repository_search.py`.


## 2026-12-23 — Fase 4 PR: durable idempotent task lifecycle ledger

- Added a private SQLite task ledger with unique task IDs/idempotency keys, bounded retry budgets, explicit queued/running/failed/blocked/needs-input/completed states, and evidence-required completion.
- Duplicate registration by the same idempotency key returns the existing record; conflicting reuse of a task ID is rejected.
- High/critical risk tasks fail closed to `needs_input`; approval-required tasks remain `needs_input` unless a trusted injected approval verifier confirms a non-secret owner-approval reference. The ledger records a hash, not the raw reference.
- Added bounded Runtime and Unified Brain lifecycle operations. The ledger records lifecycle only and never executes tasks or bypasses existing worker risk/path gates.
- Fase 4 remains IN PROGRESS: no crash/retry/concurrency/security acceptance was run. Tests/build/CI/benchmarks/device acceptance remain NOT RUN under the owner gate. No production writes, deployment, secrets, paid services, or ENCEP changes.
- This PR is limited to `dw_engine/task_ledger.py`, `dw_engine/runtime.py`, `dw_engine/brain/controller.py`, `dw_engine/brain/governance.py`, `ROADMAP.txt`, `WORK_LOG.md`, and `tests/test_task_ledger.py`.


## 2026-12-23 — Fase 5 PR: owner-consented local knowledge lifecycle

- Added a separate private SQLite knowledge store with explicit owner consent, bounded content/category/provenance/tags, secret-like content rejection, retention expiry, and bounded capacity.
- Knowledge content is not copied into the append-only engineering journal; only IDs, metadata, retention information, and SHA-256 digests are recorded.
- Added exact bounded recall and lexical relevance ranking across content/category/tags/provenance, with expiry and result limits.
- Added deletion journaling, SQLite secure-delete, WAL truncation, and explicit partial-audit-failure reporting. This is not a guarantee of erasure from backups/snapshots or storage remanence; the store is permission-protected, not encrypted at rest.
- Integrated explicit `/remember`, `/recall`, `/forget` commands, conversation retrieval, Runtime methods, and fail-closed Unified Brain knowledge operations. Hosted runners remain ephemeral and do not gain durable knowledge continuity.
- Fase 5 remains IN PROGRESS: no tests, build, CI, deletion/recovery drill, or privacy acceptance was run. No production writes, deployment, D1/DO changes, secret changes, paid services, or ENCEP changes.
- This PR is limited to `dw_engine/knowledge.py`, `dw_engine/runtime.py`, `dw_engine/brain/controller.py`, `dw_engine/brain/governance.py`, `dw_engine/terminal.py`, `docs/adr-owner-consented-knowledge.md`, `tests/test_knowledge.py`, `ROADMAP.txt`, and `WORK_LOG.md`.


## 2026-12-23 — Fase 6 PR: privacy-first local media intake

- Added typed image/document/audio/video media descriptors with MIME allowlists, explicit owner consent, SHA-256 metadata requirements, and per-kind size limits. Video is disabled.
- Added local byte processor that verifies actual byte length and SHA-256 before handling content. Only UTF-8 plain text and Markdown are extracted, with NUL/empty/invalid UTF-8 rejection and a 100,000-character output bound.
- PDF, image, and audio bytes are explicitly reported as processor unavailable; no OCR, speech-to-text, text-to-speech, video, model vision, file-path reads, URL fetches, uploads, or media persistence are claimed.
- Integrated metadata validation and local byte processing into Runtime and a declared read-only Unified Brain media capability.
- Fase 6 remains IN PROGRESS. Tests/build/CI/privacy/security/media acceptance remain NOT RUN under the owner gate. No production writes, deployment, D1/DO changes, secret changes, paid services, or ENCEP changes.
- This PR is limited to `dw_engine/media.py`, `dw_engine/runtime.py`, `dw_engine/brain/controller.py`, `dw_engine/brain/governance.py`, `docs/adr-verified-local-text-document-processing.md`, `tests/test_media.py`, `ROADMAP.txt`, and `WORK_LOG.md`.


## 2026-12-23 — Fase 7 PR: native Android offline delivery foundation

- Added WorkManager dependency and a network-constrained unique outbox flush worker with exponential backoff. Permanent 4xx errors require owner action; rate-limit/transient failures retry.
- Added a bounded (100 messages, 4,000 characters each) AES-GCM encrypted local outbox backed by an Android Keystore key. Stable UUID message IDs are reused across retries for gateway deduplication.
- Integrated enqueue-before-send, foreground flush, periodic retry, and worker scheduling into the native Kotlin Terminal UI. Pending messages remain queued across logout; successful sends are removed only after HTTP success.
- TokenVault and outbox writes/clears use synchronous commit with checked persistence results. Outbox decryption failure preserves data and fails closed rather than overwriting it.
- Added generic notifications for new replies with Android 13+ permission request. Notification body does not reveal message content; message bodies remain in authenticated history.
- Fase 7 remains IN PROGRESS: no Android build, offline/reconnect, WorkManager reboot, duplicate delivery, notification, accessibility, or target-device acceptance was run. No production writes, deployment, secret changes, paid services, or ENCEP changes.
- This PR is limited to Android build/manifest/MainActivity/TerminalApi/TokenVault/TerminalOutbox/OutboxFlushWorker, the Android outbox ADR, ROADMAP, and WORK_LOG.


## 2026-12-23 — Fase 8 PR: local security and readiness diagnostics

- Added local-only health reporting for repository boundary, append-only journal integrity, state directory/file permissions, local inference configuration, endpoint-disclosure and external-fallback posture, and declared media processor limits.
- Added /health Terminal command, Runtime adapter, and fail-closed Unified Brain operations_readiness capability.
- The report never probes remote Worker/D1/DO/hosted runner services, never uses Cloudflare logs/traces, and never claims a configured local model process is healthy. Overall status remains not_ready/not_verified/degraded based on local evidence only.
- Added a security baseline and operations runbook describing trust boundaries, owner approval, recovery limits, cost controls, incident handling, and explicit unknowns.
- Fase 8 remains IN PROGRESS: threat review, restore drills, branch-protection/permissions evidence, incident exercise, and operational acceptance remain NOT RUN. No production writes, deployment, observability calls, secret changes, paid services, or ENCEP changes.
- This PR is limited to health diagnostics, Runtime/Brain/Terminal integration, security/operations docs, tests, ROADMAP, and WORK_LOG.


## 2026-12-23 — Fase 9 PR: append-only release evidence and scorecard gate

- Added an append-only release evidence record for phases 0–9, bound to a full commit SHA and before/after/artifact SHA-256 digests. The raw owner approval reference is hashed; artifact bodies and secrets are never stored.
- Added a bounded-paged evidence completeness evaluator that checks validation run/pass, independent review, risk review, cost review, owner approval, and artifact digests for every phase at the exact target commit.
- The evaluator returns NOT_READY or EVIDENCE_COMPLETE_AWAITING_OWNER_FINAL_VALIDATION. It never runs tests/build/CI/benchmarks/device acceptance and never computes a capability score. The score remains null/NOT_EVALUATED until the owner-authorized final validation campaign.
- Added the fixed 100-point phase weights and hard-gate rule to the roadmap; weights are rubric metadata, not a current score.
- Exposed a read-only Unified Brain release gate and Terminal /evolution status command. Feedback/evidence references do not authorize self-modification, merge, deployment, or paid services.
- Fase 9 remains IN PROGRESS: no regression campaign, independent audit, architecture fitness, dependency freshness check, reproducible comparison, or capability scoring was run. No production writes, deployment, observability calls, secrets, paid services, or ENCEP changes.
- This PR is limited to `dw_engine/evolution.py`, Runtime/Brain/Terminal integration, `tests/test_evolution.py`, ROADMAP, WORK_LOG, and release-evidence/validation documentation.


## Phase 0 continuation — terminal history contract (2026-12-23)

- Audited the Android → Worker → D1 mailbox → GitHub Actions runner → responder → Worker reply → Android history path on main commit `d7e4103b5857a3e4e536e865f2053de55f0497ab`.
- Root cause found in source: `dw_engine/terminal_runner.py` requested terminal history with `limit=100`, while `services/dw-memory-gateway/src/worker.ts` rejects values above 50. The runner performs history rehydration before processing claimed messages, so the HTTP 400 prevents the reply loop from starting.
- Changed the runner request to `limit=50`, matching the Android client and Worker contract.
- Added regression coverage for the runner's request/reply sequence and for the Worker rejecting an unsupported history page size.
- Added a D1-backed Worker integration test covering owner send, runner claim, reply persistence, history retrieval, duplicate send/reply idempotency, and conflicting-content rejection (40 Worker tests passed in run `51246427217`).
- Added `docs/PHASE_0_TERMINAL_ROUNDTRIP_AUDIT.md` with the sequence, API contract, root-cause evidence, and remaining acceptance gates.
- Current branch: `phase-0/terminal-history-pagination-contract`. CI passed for PR head `4de2898f5ed3d11f514af650b873afe2e2618b6b` (standalone suite, Worker typecheck/build/tests, and memory-service tests/container build; latest run IDs are recorded in the PR description). Owner-device round-trip acceptance remains pending; independent review is not a phase gate. No production deployment, configuration, secrets, D1 schema, or auth changes were made.


## Phase 0 continuation — bounded history pagination and current evidence (2026-12-23)

- Extended hosted runner rehydration to cursor-page up to 500 authenticated history rows (50 per page); Android startup/reconnect now fetches up to 500 rows in bounded pages.
- Conversation context now selects the newest configured turns from a bounded 500-row local history window. Added regressions for 50+1 runner history pages and newest-turn selection after 120 messages.
- CI passed on code/test commit `5b41a07705e9b0fda5508f9fc552a00c15432f22`: Android debug build, Memory Worker, Memory Service, and Standalone validation (autonomous job skipped by workflow design).
- Refreshed the Phase 0 audit and roadmap to record the current head/evidence. Documentation-only follow-up commits do not change tested code. Owner-device round-trip and operational reconnect/fallback evidence remain pending; independent review is not a phase gate. Phase 0 remains IN PROGRESS; no merge, deployment, production config, secrets, auth changes, paid services, or ENCEP changes.


## Fase 1 continuation — validated structured output (2026-12-23)

- Added `generate_json()` to the loopback-only provider. It explicitly requests JSON mode, parses the response, and rejects malformed JSON or any top-level value other than an object.
- Added `ConversationEngine.reply_structured()` using the same bounded context assembly as freeform conversation. Provider failures are mapped to a safe unavailable message; no external or paid fallback exists.
- Added regression tests for JSON-mode activation, valid object parsing, malformed/non-object rejection, context assembly, and provider-error redaction.
- PR #51 merged after the complete standard-library test workflow passed: run `51266162829`; repository preflight, standalone validation, and all tests succeeded. Merge commit on main: `90b4dd8b9f409bf9277b9b3e1d64e61a8095989d`.
- This is a code-level capability only. Actual model support for JSON mode and device inference remain unverified until a local runtime/model is selected and exercised on the target device.


## Fase 1 continuation — pinned Android llama.cpp runtime bridge (2026-12-23)

- Added a Kotlin `LocalInferenceEngine` contract and JNI-backed `LlamaCppLocalInferenceEngine` for explicit GGUF model loading, bounded CPU generation, cancellation, and release.
- Android native build fetches llama.cpp from immutable commit `b580dc116e822c85138c7dfcfc396ec60645cb23`; NDK `27.2.12479018`, CMake `3.22.1`, arm64-v8a only, minSdk 26 (Android API 31 remains supported).
- Conservative integration defaults: CPU-only, context 512, two threads, 12,000-byte prompt limit, and maximum 128 generated tokens. Native allocations are outside the Java heap limit; device memory/performance remain unverified.
- No GGUF model was selected, downloaded, bundled, or loaded. The engine accepts only an explicitly provided non-empty GGUF file inside app-private `files/models`; model picker/import UI is not part of this change.
- Added CI toolchain setup so Android tests and debug APK build compile the pinned native library. Actual target-device inference, model fit, offline behavior, and UI streaming remain unverified.


## 2026-12-23 — GitHub-first execution and documentation alignment audit

- Owner direction reaffirmed: audit rules/roadmap first; prove DW runtime and actual task operation in GitHub/Codespaces before Android/device testing. Android/device acceptance is deferred to one consolidated final integration campaign. No interim APK install, GGUF import, or device test is part of this stage.
- Required evidence is separated into CI/build, runtime process/health, real request-response, roadmap/task orchestration, real model inference identity/output quality, memory continuity, and engineering pipeline. A green CI run, enabled workflow, loaded model, mock response, or code presence cannot substitute for these proofs.
- Read-only GitHub workflow metadata on 2026-12-23 reports `.github/workflows/dw-terminal-runner.yml` state `active`; its YAML contains a five-minute schedule and `workflow_dispatch`. This indicates the workflow is enabled/configured, not that a job is currently running. It conflicts with the owner's instruction that the runner was disabled. No workflow was dispatched or enabled during this documentation update. Treat scheduled runner operation as unavailable/unverified until the discrepancy is reconciled.
- Source-of-truth conflict: `ROADMAP.txt` contains an approved Fase 0–9 plan, while `roadmap_execution.json` reports `roadmap_status=reset_empty`, `active_phase=null`, and `accepted_phases=[]`; older WORK_LOG text also says the roadmap is empty. Do not infer or authorize an active phase until this is reconciled. This documentation update does not modify runtime execution/authorization metadata.
- Current repository main SHA at audit start: `3f2903d3d9f0c35e043c745052971087275930dd`. Open PR observed: #56 from `test/android-model-symlink-boundary` to `main`; it is not automatically the active phase or authorization source. No PR was merged, no deployment performed, no paid resource used, and no ENCEP resource touched.
- This entry records a documentation alignment proposal on branch `docs/github-first-operating-order`; it does not claim runtime, model quality, memory continuity, Android acceptance, or operational readiness has passed.


## Phase 1 implementation continuation (2026-12-23; implementation notes before consolidated validation)
- Exposed constrained JSON-object generation as a separate action in the standalone local chat UI; the GBNF grammar is derived from the exact pinned llama.cpp source revision. Caller-provided schemas remain unsupported.
- Added a constrained local structured-output API using the pinned llama.cpp GBNF JSON-object grammar and top-level JSONObject validation; caller-defined JSON schemas are not yet supported.
- Added a 120-second native generation deadline in addition to token/output bounds; model load and prompt prefill remain non-interruptible and are documented as limitations.
- Added deterministic SHA-256 fingerprinting for imported/selected GGUF files and a copyable digest in the Android model panel to support owner-side model provenance checks.
- Native response output is capped at 8,192 UTF-8 bytes in addition to the token ceiling; a user cancellation is surfaced as cancellation rather than a successful partial answer.
- Import and load both validate the GGUF magic signature; cancelled native generations now return an explicit cancellation error instead of presenting partial output as a successful answer. Local prompt budget is 1,400 UTF-8 bytes with a 500-byte current-message limit and up to two prior turns.
- Added an owner-initiated Android GGUF import path using the Storage Access Framework document picker. The app copies into private `files/models`, caps import at 450 MiB, preserves a 64 MiB free-space reserve, writes to a temporary file with fsync before rename, avoids overwriting existing model names, and does not request broad storage permission or use a network source.
- Added a pre-load compatibility guard for Android API 26+, arm64-v8a, Android low-memory state, and a conservative working-set estimate (2.5× model file size + 256 MiB free RAM). This is explicitly a heuristic, not proof of compatibility.
- Added an explicit local model panel and manual load/unload controls. The local panel is available before Gateway login; loading is never automatic.
- Added a separate local multi-turn chat path with a bounded UTF-8 prompt budget, up to two prior turns, a 64-token output request, and cancellation. The model has no tools or network access. Local chat history is currently in-memory and not persisted.
- Added focused JVM regression cases for importer naming/collision/size/storage bounds, load preflight, and multi-turn context. These tests have not yet been run; no APK build or CI was triggered during implementation, in accordance with the phase-first workflow.
- Remaining Phase 1 blockers: select/authorize an actual GGUF model and verify it on the owner device; finish any remaining implementation scope; only then run the consolidated phase validation (Android tests, APK build, and CI). Android/Gateway/runner stream transport remains deferred to final integration as directed by the owner.

- Repository history correction: the new `LocalModelFingerprint.kt` helper and its unit test were accidentally created on `main` because the GitHub Contents calls omitted the explicit PR branch. The two commits are `3b935a053f3b9f154fe1e4ad5c6c71fd18eb032b` and `3f2903d3d9f0c35e043c745052971087275930dd`. They contain only the local SHA-256 helper and its deterministic test; no model data, secrets, deployment, or runtime configuration was changed. Remaining Phase 1 work continues on PR #56. This is recorded as a workflow deviation, not phase completion.
- Follow-up correction: the fingerprint helper and deterministic JVM test were copied onto the active PR #56 branch in commits `d1623a25eecd2ae142f4805916dd0d04ebba5924` and `75db383ee5953a858cf3649b68daf47bb536d3a3`, so the panel dependency and test now travel with the phase PR.
- Additional hardening on PR #56: importer now reserves a fresh destination filename before atomically replacing only its own placeholder with the synced temporary file; existing model files are not eligible for overwrite. The visible local transcript is capped at 16 messages. Native output-limit overflow now fails closed instead of returning truncated text as a successful response.
- The branch still needs final consolidated Android unit tests/native APK build and CI after implementation completion. The selected model binary is not present; actual model loading/inference remains reserved for the owner's explicit `uji` acceptance step.

## Fase 1 — owner-authorized initial model selection (2026-12-23)

- Owner explicitly authorized selecting and downloading an initial GGUF model for device validation.
- Selected a small Qwen2.5-0.5B-Instruct Q3_K_M GGUF from TensorBlock, pinned to repository revision `dea6c577a1aff1bea433f30987cc7926c07b5ede`; expected SHA-256 `b8cd24438ac853e76935965776bd974730cedbee06b2982a0e584c38e9ef7762`. Source metadata lists approximately 355 MB and Apache-2.0. The file is a third-party quantization; llama.cpp compatibility with DW's pinned revision remains to be verified on device.
- The current container has no DNS/network access to Hugging Face, so the binary could not be downloaded into the workspace in this run. No binary was added to Git, APK, or any app storage. The owner must obtain the exact pinned file, verify the stated SHA-256, and import it through the explicit Android document picker.
- Based on the existing preflight heuristic, the estimated free-memory requirement is around 1.1 GiB. The previously reported 1.20 GB available RAM gives little headroom; never bypass preflight if current free memory is insufficient.
- Final Android CI run `51276766980` failed one unit test because the test expected uppercase `.GGUF`, while importer normalizes the extension to lowercase. Corrected the test expectation on this PR branch in commit `7d466f6b48b4ebbfbffa7d4259a92163a06e6f42`; the test and consolidated Android validation must be rerun on the updated head.

 
## Phase 1 — consolidated validation result (2026-12-23)

- Final tested PR head: `dfb1c37c0e8c8d3a3f13e0cc65400e2035b0710f`.
- Android workflow run `51282343664`: all unit tests passed; native llama.cpp Android debug APK build passed; artifact upload passed.
- Standalone Autonomous Engineering run `51282343674`: success.
- Memory Service run `51282343644`: success.
- Final APK artifact: `dw-terminal-debug-apk`, artifact ID `17640572885`, size 15,067,627 bytes, expires 2026-12-30, SHA-256 `39f51253dce8449711fd1137ed87caaf57639d57f86b58a77f2adc12b944e316`. Download from [GitHub Actions run 51282343664](https://github.com/denzumaru9/dw/actions/runs/51282343664).
- No interim APK was installed. The selected model binary is still absent from the app/device; no inference, memory fit, latency, cancellation-on-device, or offline acceptance is claimed.
- Owner acceptance remains gated by the explicit `uji` command. PR #56 remains open and unmerged; no deployment, paid service, production configuration, or security privilege change was performed.

## Roadmap dispatcher compatibility correction (2026-12-24)

- Confirmed that `main` already contains the native ROADMAP.txt parser and schema-2 execution/evidence support; the closed PR #101 was not blindly replayed.
- Corrected the parser's remaining field-label gap: it now recognizes `Validasi implementasi`, `Acceptance implementasi fase`, and `Status saat ini` as field boundaries. Validation and acceptance variants normalize to stable work-item labels, preventing status text from leaking into the previous acceptance item.
- Added regression coverage for native field variants and duplicate summary/canonical phase headings.
- Kept the independent reviewer mandatory in `dw_engine/pipeline.py` and `dw_engine/workflow.py`; no validation/review gate was relaxed.
- No roadmap authorization, active phase, hosting workflow, model reference, secret, or deployment setting was changed.
- Historical roadmap-empty statements above describe the earlier reset baseline; the current initialized roadmap and execution state are authoritative.


## Phase 0 — latest terminal history window (2026-12-24)

- Found a bounded-history correctness defect: the hosted runner started at cursor zero and stopped after 500 rows, so conversations with more than 500 messages rehydrated the oldest rows rather than the newest context.
- Added backward-compatible authenticated `before` cursor pagination to the Memory Gateway. Existing `after` pagination remains unchanged; exactly one cursor mode is accepted, pages remain bounded to 50, and reverse pages are returned in ascending order internally.
- Updated the hosted runner to fetch at most ten reverse pages (500 rows), validate cursor progression and row ordering, then replay the selected rows chronologically into its isolated mailbox.
- Added regression tests for reverse cursor validation and latest-window chronological replay. The hosted runner workflow remains disabled; no dispatch, deployment, production configuration, secrets, or D1 changes were performed.
- Phase 0 remains IN PROGRESS until live non-device runtime/request-response evidence is recorded. CI is not runtime acceptance.


## DW self-implementation gate synchronization (2026-12-24)
- Runtime derives the per-run owner self-edit gate and path scopes from the durable roadmap grant and a matching bounded phase task ID; arbitrary or unscoped runs remain denied.
- Fixed directory-pattern matching in the generator and enabled tracked documentation/configuration formats needed by roadmap implementation, while retaining task-target, tracked-file, symlink, lockfile, environment, secret, credential, and crypto exclusions.
- Unified context discovery and generator path authorization so owner-approved directory scopes are usable for DW's implementation queue.
- High/critical security work remains separately gated by durable security_scope_authorized_phases, verified at the executor against task identity and roadmap state. Secret values, credentials, cryptography, CI privilege expansion, deployment, production, paid resources, and external repositories remain blocked.
- CI and runtime tests must still validate the new head; no phase is accepted by this synchronization.


## 2026-12-24 — Qwen 1.5B hosting and benchmark evidence

- Added `docs/DW_ENGINEERING_STATUS.md` as the current evidence-led engineering snapshot.
- Updated `README.md` to link the status report and distinguish the dedicated hosted Qwen benchmark from normal CI/Codespaces inference.
- Dedicated workflow run #4 (`51627683480`, commit `97bf95fa605e773c38f9ea1b58429bfd1ce8e8d9`) passed the five model-variant/provenance tests, published and verified the private Qwen2.5-Coder 1.5B Q4_K_M GGUF, verified the pinned llama.cpp runtime checksum, and reached a healthy local inference endpoint.
- The high-level min-cost-flow coding test started but was cancelled after the hosted runner received a shutdown signal. Multi-language benchmark and evidence upload did not run. Therefore the 1.5B model coding capability is still **NOT VERIFIED**; do not report run #4 as a coding pass.
- Verified model artifact: `qwen2.5-coder-1.5b-instruct-q4_k_m.gguf`, 1,117,320,768 bytes, SHA-256 `cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046`, hosted privately at `denzumaru9/dw-qwen25-coder-15b-q4km`.
- Next action: improve benchmark runtime/evidence retention and complete the actual algorithm and multi-language generation tests before drawing conclusions about 1.5B quality.


## 2026-12-25 — PostgreSQL and orchestration knowledge domains

- Added built-in PostgreSQL and distributed-workflow reference knowledge in `dw_engine/domain_knowledge.py`.
- Integrated relevance-triggered retrieval into the coding-time knowledge context, including fallback availability when local SQLite knowledge is missing or unavailable.
- Added tests for PostgreSQL retrieval, orchestration retrieval, and exclusion of unrelated tasks; documented safety and runtime-validation boundaries.
- Updated README and technical knowledge architecture documentation.
- Automated test execution remains pending: no GitHub Actions run was returned for the documentation commit. No test pass is claimed.


## 2026-12-26 — Implementation queue phases 1–4

- **Fase 1 implementation:** PR #143 merged local-only inference. Removed the Python Workers AI fallback, hosted gateway inference route/binding, and background AI mailbox processor. Local Qwen2.5-Coder 1.5B Q5 one-turn and two-turn acceptance passed in GitHub Actions run [#51950572122](https://github.com/denzumaru9/dw/actions/runs/51950572122). This is GitHub-hosted runner evidence only; not Codespaces persistence, Android inference, live mailbox, or production acceptance. Capability benchmark remains NOT RUN pending explicit owner `uji`.
- **Fase 2 implementation:** PR #145 merged verified goal-transition journal replay, strict replay validation, and active-objective checkpoint dependency validation. Brain restart test confirms checkpoint restoration does not append duplicate checkpoint events.
- **Fase 3 implementation:** PR #146 merged package submodule and symbol-definition/use graph indexing, including relative package initializer imports.
- **Fase 4 implementation:** PR #147 adds explicit retryable error classification; permanent and unknown failures block immediately, while only bounded transient/repairable failure kinds may retry. Full CI and cross-job snapshot/restore validation passed on the PR head.
- Execution metadata advances to `active_phase=5` and `implementation_completed_phases=[1,2,3,4]`. `accepted_phases` remains empty and all phase acceptance statuses remain separate; Fase 0 remains `IN_PROGRESS`.
- Terminal Runner remains held. No production deployment, Android/device work, paid service, capability benchmark, or live mailbox processing was performed.


## 2026-12-26 — Phase 5 knowledge integrity and lifecycle drills

- PR #148 merged content-digest verification on knowledge search, relevance search, export, and technical retrieval; tampered content is rejected or excluded.
- PR #149 merged synthetic local deletion, retention-prune, and capacity drills. Both DW Engine Validation run #51954953849 and DW Multi-language Coding Acceptance run #51954937915 passed.
- No live/hosted data, production deletion, backup/snapshot removal, or deployment was performed.
- Phase 5 remains `IN_PROGRESS`: encryption at rest is not implemented and requires separate owner approval for cryptographic changes. `accepted_phases` remains unchanged.

## 2026-12-26 — Phase 5 local encryption, retrieval, and owner-scope hardening

- **PR #152** merged AES-256-GCM content-at-rest encryption for the local SQLite knowledge store, authenticated record-ID binding, fail-closed key handling, and digest-verified legacy plaintext migration.
- **PR #153** fixed the multi-language acceptance workflow dependency setup. Post-merge Multi-language Coding Acceptance run #51961189374 passed.
- **PR #154** added adversarial tests for ciphertext tampering, cross-record ciphertext swaps, journal plaintext non-disclosure, and atomic legacy-migration rollback. Engine Validation #51962509032 and Native Engineering Validation #51962509064 passed.
- **PR #155** added transactional local key rotation. Every record is authenticated and digest-checked before any update; all ciphertext replacements commit in one SQLite transaction. Rotation audit events contain counts only. Engine Validation #51962846867, Native Engineering Validation #51962846871, and CI evidence verification passed.
- **PR #156** repaired the technical knowledge retrieval path that had still treated encrypted SQLite content as plaintext. Retrieval now decrypts/authenticates before relevance matching, searches only verified plaintext in memory, and falls back to curated references when the key is missing/invalid. Multi-language Acceptance #51963321091, Engine Validation #51963337809, Native Engineering Validation #51963337800, and evidence verification passed.
- **PR #157** added owner-scope partitioning and persistent consent state. Store search/relevance/export and technical prompt retrieval filter by scope and consent before content access; new direct database rows default to unconsented; deletion and retention remain available for revoked-consent records. Legacy rows are assigned to the configured local scope and retain consent only because the prior write API required explicit consent. Multi-language Acceptance #51964160703, Engine Validation #51964218649, Native Engineering Validation #51964218641, and CI evidence verification passed. Post-merge Multi-language Acceptance #51964387879 also passed.
- The roadmap Phase 5 status description was synchronized without changing active_phase, implementation_completed_phases, accepted_phases, or any authorization.
- Owner instruction: defer Codespaces/runtime secret setup and continue repository/CI work that does not require it. Therefore DW_KNOWLEDGE_ENCRYPTION_KEY has **not** been configured in Codespaces, and no real local database migration or live runtime acceptance is claimed.
- SQLite metadata (IDs, category, tags, provenance, timestamps, source identifiers, and content digests) remains plaintext. Encrypted backups are not implemented. No D1/hosted data, production, backups, deployment, paid infrastructure, or Terminal Runner state was changed.
- Phase 5 remains IN_PROGRESS; accepted_phases remains empty. Terminal Runner remains held.

## 2026-12-26 — Phase 5 descriptive metadata encryption

- **PR #159** extended AES-256-GCM to category, tags, provenance, source ID/version, and confidence. Plaintext descriptive columns are cleared after writes/migration; the append-only journal no longer records descriptive metadata.
- Migration now handles both original plaintext databases and the already-merged content-only encryption format. Content digest and metadata schema are verified before the transaction commits; failure leaves existing content and metadata unchanged.
- Key rotation now re-encrypts both content and descriptive metadata atomically. Technical retrieval decrypts/authenticates metadata before relevance matching.
- Added tests for ciphertext-at-rest, metadata tampering, cross-record metadata swaps, journal non-disclosure, content-only upgrade, atomic migration rollback, and metadata-preserving key rotation.
- Exact-head Engine Validation #51965618581 and Native Engineering Validation #51965618541 passed, including complete repository regression and CI evidence verification. Post-merge Multi-language Coding Acceptance run #51965817902 also passed, including fixture creation, behavior checks, and language validators.
- Remaining plaintext operational fields are item IDs, timestamps/expiry, owner_scope, owner_consented, and content SHA-256 digests. Encrypted backups are not implemented.
- Codespaces key setup remains deferred per owner instruction. No real local database migration/runtime acceptance, hosted D1, production, backup, or deployment was performed. Phase 5 remains IN_PROGRESS; accepted_phases remains empty; Terminal Runner remains held.


## 2026-12-27 — Phase 5 sync conflict and integrity recovery evidence

- **PR #161** preserved verified repair-pattern metadata during memory merge; **PR #162** added deterministic quarantine for conflicting cross-installation events; **PR #163** expanded knowledge lifecycle integrity coverage; **PR #164** added explicit owner-consent revocation.
- **PR #167** added a read-only local knowledge integrity audit. **PR #172** covered retrieval boundaries. **PRs #173–175** added and documented symlink-ancestor validation and per-open path revalidation for the local knowledge database.
- **PR #176** added audit coverage for expired and consent-revoked retained records, metadata authentication failures, and owner isolation. Exact-head Engine Validation run #51991885990, Native Engineering Validation run #51991885732, and Multi-language Coding Acceptance run #51991874926 all passed.
- **PR #177** added persistence/reopen/replay coverage for sync conflict metadata, preserving stable conflict identity and first-seen time while ensuring payload data is not exposed. CI path filters were corrected so the relevant Native Engineering and Multi-language workflows execute for this regression. On exact head `ec06d9655ee4c015d3c3a06238d2139397b184e6`, DW Engine Validation #52034277277, Native Engineering Validation #52034277304 (including uploaded-evidence verification), and Multi-language Coding Acceptance #52034277255 passed. Duplicate Multi-language run #52034274877 also passed.
- PR #177 merged as `eb3a1f0736ff6b07276a85b91c35eef9e3813e41`; `main` was verified at that exact commit. No hosted D1 data, runtime secrets, deployment, paid service, Android/device acceptance, or Terminal Runner execution was involved.
- Phase 5 remains `IN_PROGRESS`; `accepted_phases` remains empty. This records implementation and CI evidence only, not operational/runtime acceptance.

## 2026-12-27 — Phase 5 upload acknowledgement validation
- **PR #179** validates the complete upload acknowledgement at the MemorySync orchestration boundary before any local outbox row is marked uploaded. It rejects malformed shapes, unknown or duplicate event IDs, invalid/duplicate server sequences, malformed rejection entries, and incomplete accepted/rejected coverage.
- Added a regression test proving that an acknowledgement containing one valid accepted event followed by an unknown event ID cannot partially mark the outbox; pending local events remain pending and no download begins.
- Extended the DW Memory Service workflow to run the local outbox, sync-client, sync-orchestration, and merge regression suites on relevant changes. Exact-head `0025ebbe60d861f9c7cfa3553e8b7174737519b9`: DW Memory Service #52034991647, DW Engine Validation #52034991644 (including the complete standard-library regression suite), and DW Memory Worker #52034991640 all passed.
- PR #179 merged as `c97e711f9f9d50bbccecb489c82f8bf32740625f`; `main` was verified at that exact SHA. No hosted memory data, credentials, cryptography, deployment, production, paid service, Android/device acceptance, or Terminal Runner execution was involved.
- Phase 5 remains `IN_PROGRESS`; `accepted_phases` remains empty. Runtime MEK setup, live local-database migration, HKDF/domain separation, and encrypted backups remain unimplemented/deferred.

## 2026-12-27 — Phase 5 atomic upload acknowledgement commit
- **PR #181** closes the remaining partial-commit window after acknowledgement validation: accepted outbox acknowledgements are now preflighted and applied together in one SQLite transaction. The single-event acknowledgement API delegates to the batch method; conflicting server-sequence assignments roll back the complete batch.
- Regression coverage proves that when the second acknowledgement collides with an already assigned server sequence, the first pending event remains pending too. The existing Memory Service workflow executes outbox, sync client, orchestration, and merge suites.
- Exact-head `f2c968b80c267d8fc3066da5bc82ac9df96619fa`: DW Memory Service #52035442684, DW Engine Validation #52035442757 (including the complete standard-library regression suite), and DW Memory Worker #52035442765 all passed.
- PR #181 merged as `dec7e8938f21dca86591846271679ba726ece773`; `main` was verified at that SHA. No hosted data, credentials, cryptography, deployment, production, paid services, Android/device acceptance, or Terminal Runner execution was involved.
- Phase 5 remains `IN_PROGRESS`; `accepted_phases` remains empty. Runtime MEK setup, live local-database migration, HKDF/domain separation, and encrypted backups remain unimplemented/deferred.


## 2026-12-27 — Phase 5 submitted upload batch validation
- **PR #183** hardens the acknowledgement boundary by validating the submitted batch itself before examining gateway results. Empty/non-list batches, non-object records, empty/non-string IDs, and duplicate IDs now fail consistently with `SyncClientError` rather than incidental exceptions.
- Regression tests cover each malformed batch shape. Exact-head `5589168e390196d8b2f875c8b0ae58a08f5a2cef`: DW Engine Validation #52036386961, DW Memory Service #52036386998, and DW Memory Worker #52036386979 all passed.
- PR #183 merged as `f9c5f5b71dc92eee11334e048a9cbb3adc0b20f2`; `main` was verified at that exact SHA. No cryptography, credentials, hosted data, deployment, production, paid services, Android/device acceptance, or Terminal Runner execution was involved.
- Phase 5 remains `IN_PROGRESS`; `accepted_phases` remains empty.


## 2026-12-27 — Phase 5 upload input error contract

- **PR #185** normalizes invalid submitted upload batches to the sync client's public `SyncClientError` contract. Invalid list shape/size and malformed event envelopes no longer leak incidental `ValueError` or `TypeError` exceptions.
- Regression coverage includes non-list, empty, duplicate, malformed-ID, non-object, and oversized batches, and verifies rejection occurs before any network request.
- Exact-head `ba442ecf5ed13ca7115ad0cb779b81834ca1ce91`: DW Engine Validation #52037139056 and DW Memory Worker #52037139128 both passed.
- PR #185 merged as `e9080a01de305074208f010f0c1aa0a791078425`; main was verified at that exact SHA. No hosted data, credentials, cryptography, deployment, production, paid services, Android/device acceptance, or Terminal Runner execution was involved.
- Phase 5 remains `IN_PROGRESS`; `accepted_phases` remains empty.


## 2026-12-27 — Phase 5 HKDF, runtime MEK, and encrypted backup

- **PR #187** implemented HKDF-SHA-256 domain separation for knowledge content and metadata, plus an independent backup key domain; new knowledge ciphertext uses `dwenc:v2:` while authenticated `v1` records migrate transactionally on local store open.
- Added owner-local MEK provisioning/check commands. Runtime reads an existing 32-byte MEK from the owner-only file or the explicit base64 environment configuration; it does not silently generate a replacement. The owner MEK was not provisioned or rotated as part of CI.
- Added encrypted SQLite-consistent backup creation, authenticated restore with SQLite integrity verification, no-overwrite-by-default behavior, and explicit overwrite opt-in. The CLI requires the configured runtime MEK.
- Regression coverage: 57 focused knowledge-encryption tests and the full 825-test native repository regression suite passed on exact PR head `ad5f8eb0f9d0ec32dabd3b1cf9fa221a0f147779`.
- Exact-head workflows passed: DW Engine Validation #52039521058, DW Native Engineering Validation #52039520987 (including uploaded CI evidence verification), DW Memory Service #52039521012, and DW Memory Worker #52039520970.
- PR #187 merged as `b6acac350e8a588344b65e7ee1d76eeca8a5222e`; main was verified at that exact SHA. No D1/hosted data, production data, existing owner knowledge database, production secret, deployment, paid service, or Terminal Runner was accessed or modified.
- Isolated restore acceptance ran successfully in `denzumaru9/tesdw`: workflow #52039731022 checked out DW main at exact SHA `b6acac350e8a588344b65e7ee1d76eeca8a5222e` and passed all 5 restore tests on branch `test/phase5-restore-isolation`. Only disposable synthetic SQLite fixtures were used: new-target restore, default overwrite refusal, explicit overwrite on a dummy target, and preservation of existing dummy targets after wrong-key or tampered-backup failures.
- Phase 5 remains `IN_PROGRESS`; `accepted_phases` remains empty. Actual owner MEK provisioning, real owner-database migration, and any owner-data restore remain unperformed.



## Phase 5 expanded encrypted-backup boundary acceptance (2026-12-27)

- **tesdw PR #6** added synthetic-fixture coverage for malformed/truncated backup envelopes, symlink components on backup/restore source and target paths, malformed MEK and wrong-length backup keys, and non-private backup permissions. The tests also assert that existing dummy restore targets remain unchanged on rejection.
- PR #6 merged to `denzumaru9/tesdw/main` as `2eb7316c363bb57e7ac277200fdf5566c5fa62c0`. Final exact-head workflow runs #52041949712 (pull request) and #52041945940 (push) both passed **12/12 tests**. Both workflows checked out DW `main` at exact source SHA `a2b42bc47f5bffb45a9136a9d588dde02c428490`.
- An initial test attempt exposed an assertion mismatch: the implementation's documented fail-closed permission error is `KnowledgeBackupError`, not `PermissionError`. The test expectation was corrected; both final runs passed. No DW implementation code was changed by this acceptance expansion.
- Only disposable synthetic SQLite fixtures and synthetic MEK bytes were used. No owner data, real MEK, D1/hosted data, production, secrets, deployment, paid infrastructure, or Terminal Runner was accessed or changed.
- Phase 5 remains `IN_PROGRESS`; `accepted_phases` remains empty. This is expanded isolated regression evidence, not owner-data migration or operational acceptance.


## Phase 5 owner-local runtime initialization (2026-12-27)

- The owner-local MEK was provisioned before this verification and was confirmed available by the owner in the Codespace runtime; no key material was printed, copied into the repository, or disclosed.
- The actual local `KnowledgeStore` was initialized through the `Runtime` composition root at its private per-repository database path. Knowledge integrity verification passed; the new database contained zero knowledge records, so no legacy plaintext records were migrated.
- The runtime memory journal integrity check passed (26 journal events verified). An authenticated encrypted SQLite backup snapshot was created successfully and kept in the private owner state directory; its path and contents are intentionally not recorded here.
- No restore or overwrite was performed against the primary DW database. No D1/hosted data, production deployment, or Terminal Runner was touched. Phase 5 remains `IN_PROGRESS`; `accepted_phases` remains empty.


## 2026-12-27 — Documentation and roadmap state reconciliation

- Read-only audit verified main at `29b88dc11e4a2e5b3853f9458321e95f8b9eee1d`, no open PRs, and no schedule or `if: false` guard on `.github/workflows/dw-terminal-runner.yml`.
- Reconciled README, ROADMAP, PROJECT_RULES, and Operations Runbook with the observed Terminal Runner state: manual workflow dispatch plus TerminalHub event-triggered dispatch, 10-second dispatch cooldown, maximum three claimed messages per invocation, and no scheduled recovery path. This is documentation only; no workflow or runner behavior changed.
- Recorded Phase 5 and Phase 6 as implementation-completed in `roadmap_execution.json` and advanced `active_phase` to 7. All phase statuses remain `IN_PROGRESS`; `accepted_phases` remains empty. Phase 6 notes now include the prior local Codespaces STT/VLM acceptance evidence and its limitations.
- `roadmap_evidence.json` remains unchanged and empty; this documentation PR does not create phase acceptance evidence, accept a phase, or declare Operationally Ready.
- No branch protection/rulesets, secrets, authentication/authorization, CI privileges, workflow triggers, Terminal Runner execution, hosted data, deployment, production configuration, or paid infrastructure were changed.


## 2026-12-27 — Phase 7 Android implementation

- Implemented bounded reverse-cursor history loading so the Android terminal starts with the newest 500 mailbox messages while preserving chronological order.
- Added network-constrained periodic inbox synchronization while the Activity is stopped. Foreground entry cancels background inbox work; logout cancels inbox and outbox work while retaining encrypted queued messages. An already in-flight request cannot be revoked by WorkManager cancellation.
- Persisted a monotonic inbox cursor and first-login notification baseline. Gateway `created_at` is Unix epoch seconds; background sync normalizes this format before deciding whether a generic reply notification is new. Notification bodies never include message content.
- Improved Android UI with a descriptive login label, latest-message scrolling, and a visible offline queue count. Device capability reporting remains read-only and non-identifying.
- Added Android instrumentation tests for encrypted outbox persistence/no-plaintext storage, preservation of unreadable ciphertext, token vault encrypt/load/clear, cursor monotonicity, and notification baseline behavior.
- Added `docs/ANDROID_RELEASE.md`. Signed release remains BLOCKED pending owner approval for signing integration and owner-controlled keystore material; no signing secret or keystore was added.
- Exact-head validation at `99d0a2a2f2db8822c26c74c54a3d3fbd5bb6af2d`: Engine Validation run `52119216917` PASS; Full Phase and Capability Diagnostics run `52119216961` PASS (14/14 jobs). Android unit tests, debug APK build, and instrumentation APK compilation passed. Instrumentation tests were compiled but not executed; emulator and physical-device acceptance remain deferred to the consolidated final campaign and explicit `uji`.
- No production deployment, Worker/D1/DO write, Terminal Runner dispatch/change, secret/credential change, branch protection, CI privilege expansion, paid infrastructure, or destructive operation occurred.
- Recorded Phase 7 implementation completion and advanced the implementation queue to Phase 8. All phase statuses remain `IN_PROGRESS`; `accepted_phases` remains empty; `roadmap_evidence.json` remains unchanged. This is not Phase 7 acceptance or Operational Readiness.


## 2026-12-27 — Phase 8 security baseline and threat-model audit

- Added `docs/THREAT_MODEL.md` with assets, trust boundaries, verified source controls, residual risks, and owner-gated changes. Reconciled `docs/SECURITY_BASELINE.md` with the current Terminal Runner and Android implementation state.
- Read-only source audit verified installation-token hash checking, HMAC-SHA-256 request binding, five-minute timestamp window, D1 nonce replay protection, fail-closed rate limiting, bounded request/history limits, owner/install scoping, encrypted terminal message fields, and append-only D1 event/snapshot/tombstone/checkpoint/security-audit triggers.
- The D1 security-audit schema stores bounded metadata (installation ID, action, outcome, HTTP status, request ID, key ID) and no token/message-body columns. Audit coverage is partial; no claim of complete action coverage or repository-wide log-redaction verification is made.
- Read-only GitHub metadata at main `1021a1f55ff0ba29b2e58d64c23ac13f9b3831b4` reports `main` unprotected with no rulesets or required status checks. PR #217 pins all 65 workflow action references across 18 workflow files to verified commit SHAs; Python/npm dependency locking remains incomplete.
- Terminal Runner state was reconciled: `workflow_dispatch`, no schedule, no `if:false`, TerminalHub event-triggered dispatch, 10-second cooldown, max three claimed messages per invocation, and no scheduled recovery. Temporary 2026-12-27 unlock was previously owner-authorized; no dispatch or behavior change was made.
- No authentication/authorization/cryptography code, secrets/credentials, CI privileges, branch protection, hosted data, production/deployment, paid infrastructure, or destructive operations were changed. PR #217 changed only workflow action references to verified commit SHAs; triggers, permissions, job steps, environment, concurrency, and runner dispatch behavior were unchanged.
- Phase 8 remains `IN_PROGRESS`. Branch protection, post-campaign runner decision, complete audit/redaction coverage, independent Rp0 backup, live hosted recovery, quota/capacity evidence, and incident/rollback drill remain unresolved or owner-gated. `accepted_phases` and `roadmap_evidence.json` remain unchanged.


## 2026-12-27 — Phase 8 gateway security regression coverage

- Added tests for fail-closed behavior when the gateway rate-limiter binding is missing or throws, signed nonce replay rejection on terminal history, and append-only D1 security-audit rows with no credential/message-body columns.
- Tests use the isolated Cloudflare test D1 binding and synthetic installation/token values; no hosted D1 data or production credentials are used.
- These are regression tests only; no gateway authentication, authorization, cryptography, rate-limit, audit, schema, or production behavior was changed.
- Validation and merge are pending exact-head CI. Phase 8 remains `IN_PROGRESS`; `accepted_phases` and `roadmap_evidence.json` remain unchanged.


## 2026-12-27 — Phase 8 gateway security regression validation

- PR #218 added isolated Cloudflare Worker tests for missing/throwing rate-limiter bindings (fail closed), HMAC nonce replay rejection, and D1 security-audit append-only/update-delete protection with no credential/message-body columns.
- Exact-head validation at `b6da34f2746e5858312817f3fc125b660752961d`: DW Memory Worker run `52122323792` PASS (typecheck, build, Workers runtime tests, read-only readiness); DW Engine Validation `52122323798` PASS; DW Memory Service `52122323809` PASS; Full Phase and Capability Diagnostics `52122323830` PASS. PR #218 merged as `87c8a88c96741cfef95509c99d1f92ceeaff4649`.
- Added further isolated capacity tests on the next Phase 8 branch for the 1 MiB request cap, 2 KiB query cap, 50-row terminal history page, and 100-event batch cap. These tests use synthetic data and test D1 only; exact-head validation is pending.
- No production auth/crypto/rate-limit/audit behavior or schema changed. `accepted_phases` and `roadmap_evidence.json` remain unchanged; Phase 8 remains `IN_PROGRESS`.


## 2026-12-27 — Phase 8 incident response and rollback procedure

- Added `docs/INCIDENT_RESPONSE.md` with severity classification, safe containment/evidence preservation, component-specific playbooks for Gateway/rate limits, Terminal Runner backlog, local inference, D1/memory recovery, Android outbox, and CI supply-chain incidents.
- The runbook separates read-only diagnosis from owner-gated actions and explicitly prohibits destructive primary-DW/D1 restore, secret disclosure, security-control bypass, unauthorized dispatch, and paid fallback.
- It defines safe rollback boundaries and a minimal non-secret incident evidence record. This is a procedure draft; no incident drill, production rollback, restore, deployment, or secret rotation was performed.
- Phase 8 remains `IN_PROGRESS`; no phase acceptance metadata or `roadmap_evidence.json` was changed.


## 2026-12-27 — Phase 8 zero-cost backup and restore design

- Added `docs/BACKUP_AND_RESTORE_STRATEGY.md` to distinguish encrypted local backups, D1 seven-day provider retention, same-provider R2, and a genuinely independent owner-controlled backup medium.
- The document defines a zero-incremental-cost candidate using already-owned offline storage, separate key custody, non-secret manifests, read-back verification, isolated restore acceptance, and owner-gated live recovery.
- No backup payload was copied or uploaded, no external provider was connected, no schedule was enabled, no key/secret was accessed, and no primary DW or hosted D1 restore/write was performed.
- Independent destination, RPO/RTO, scheduled backup, and restore drill remain `BLOCKED` pending owner decisions. Phase 8 remains `IN_PROGRESS`; `accepted_phases` and `roadmap_evidence.json` remain unchanged.

## 2026-12-27 — Phase 10 direct ChatGPT ↔ DW bridge accepted

- PR #226 merged as 35ed8fedb96853f9098a037bb6f9b682762caca9: fixed owner-only
  issue #227 ingress, signed TerminalHub relay, deterministic comment/conversation
  idempotency key, exact persisted reply correlation, bounded GitHub reply
  publishing, output escaping/credential-pattern guard, and regression tests.
- The first real probe reached Terminal Runner but exposed a missing
  cryptography Python dependency before Brain startup. PR #228 merged as
  da02682bc2d54d814199d0d6480fd8595b690b9d and updated only the shared local
  inference bootstrap to install/verify the existing declared dependency.
  No Runner workflow file, trigger, dispatch policy, cooldown, claim limit,
  permissions, secrets, Worker, or Cloudflare configuration changed.
- The next real probe exposed cross-session history contamination. PR #229
  merged as 9eff098a946596a520b5b9030b92b867c4500cda: Runner now scopes bridge
  history by conversation UUID, includes only that session's owner messages
  and exact replies, and keeps legacy local terminal history separate.
- Exact-head PR #229 checks passed: Engine Validation #52139916447; Full Phase
  Diagnostics #52139916426; Terminal Safe Acceptance #52139916400; Direct
  Message Roundtrip #52139916505; Native Engineering Validation #52139916454;
  Multi-language Coding Acceptance #52139911706.
- Live single-turn acceptance: owner comment #8125424408 → mailbox owner row 54
  → local Qwen Runner #52140225866 → persisted reply row 56 → correlated GitHub
  reply via ingress workflow #52140204128.
- Live multi-turn acceptance: follow-up comment #8125476588 reused the same
  conversation UUID → owner row 57 → delivered reply row 58. Runner #52140549464
  and ingress #52140525273 passed. DW correctly recalled the unique token from
  the preceding turn in the same conversation.
- Duplicate ingress was tested by rerunning the workflow for comment
  #8125476588. It reused row 57/reply 58, left exactly one reply comment, and
  did not dispatch another Runner.
- Actual inference logs identify local qwen2.5-coder:1.5b-instruct-q5_0 on
  CPU-only GitHub Runner; no external AI API, paid model, paid relay, new
  secret, Cloudflare deployment, Worker configuration change, or Runner
  workflow/dispatch policy change was used. The public issue #227 contains
  synthetic acceptance text only; never send secrets/private/confidential data.
- No billing dashboard was queried. This records that no paid service path was
  invoked during acceptance, not an account invoice. Phase 10 functional
  acceptance is complete; Phases 0–9 remain IN_PROGRESS and
  roadmap_execution.json, accepted_phases, and roadmap_evidence.json were
  not changed.


## Phone-First architecture, source audit, and Android updater — 2026-12-28

- Audited public `main` at `f71368c9bc1a4763d350a4e2f9c9110703b82119`; recursive tree contained 442 entries. No open PRs and no published Android releases existed at audit time. No PR was available to merge.
- Confirmed the Android source on main is a native Kotlin/Compose gateway client with TerminalApi, Keystore token vault, encrypted offline network outbox, WorkManager inbox/outbox workers, and device capability reporting. The current source tree does not contain Kotlin DW Core/Unified Brain, Room Core ledger, JNI/C++ llama.cpp, CMake/NDK, GGUF loading, or local inference UI.
- Found and corrected historical documentation that claimed Android JNI/GGUF/local chat was currently implemented. Source on main is authoritative; historical PR/artifact references are not current source evidence.
- Added `docs/PHONE_FIRST_ARCHITECTURE.md`, `docs/PYTHON_ANDROID_MODULE_MAP.md`, and `docs/PHONE_FIRST_AUDIT_2026-12-28.md`. The Phone-First target makes the Vivo Y16 the initial host, keeps GitHub as source/CI/release, Cloudflare and Phase 10 optional, and a computer a future capacity upgrade.
- Updated `ROADMAP.txt` and `README.md` to supersede the old GitHub/Codespaces-first strategy. Preserved `roadmap_execution.json`, `roadmap_evidence.json`, all Phase 0–9 statuses, `active_phase=8`, implementation queue 1–9, and `accepted_phases=[]`. Phase 10 remains separately COMPLETE.
- Corrected stale documentation about scheduled Runner recovery and local knowledge encryption. Updated project rules to keep targeted validation, regression/security tests, evidence, and owner approval as gates without making independent/second-specialist review a mandatory merge condition.
- Added Android in-app update controls and `UpdateManager`: check latest official GitHub Release; read `dw-update.json`; bounded HTTPS allowlisted download; verify byte count and SHA-256; stage in app-private cache; hand off to Android's package installer. The control is available before and after login. It does not use Actions artifacts or silently install.
- Updater acceptance is necessarily incomplete while the repository has no published release and no owner-controlled production signing key. Debug package IDs cannot update the production package; Android's installer confirmation remains mandatory. No signing secret, keystore, branch protection, deployment, production, Runner behavior, Cloudflare configuration, or paid service was changed.
- New branch: `feature/phone-first-updater-roadmap`. Android unit/build/CI acceptance is pending the exact-head PR validation. No phase acceptance or operational readiness claim is made.


## Phone-First roadmap cursor reactivation — 2026-12-28

- Reopened Phase 7 implementation in `roadmap_execution.json` because the source audit proved the existing Android gateway-client work does not satisfy the new Phone-First Core-host target.
- Set `active_phase=7`, retained the authorized implementation queue `[1..9]`, and recorded implementation-completed phases `[1..6]`.
- Preserved all Phase 0–9 `phase_status=IN_PROGRESS` entries, `accepted_phases=[]`, and empty `roadmap_evidence.json` phase acceptance. Phase 10 remains separately COMPLETE.
- Updated roadmap/README and dispatcher state assertions. This is an implementation-cursor change only; it does not accept Phase 7 or claim device readiness.


## 2026-12-28 — Phase 7 structured audit and source fixes

- Audited the Phone-First Android Core lifecycle, Kotlin planner/policy/executor/evidence/recovery contracts, SQLite migrations and encrypted persistence, GGUF import/preflight, JNI llama.cpp adapter against the pinned upstream header, Android share/device-access surfaces, Owner token lease, and release updater.
- Fixed submission admission so overlapping Core requests fail fast instead of queueing behind a shared cancellation flag. Added cancellation checkpoints before goal steps, after handlers, and before final evidence/completion.
- Fixed cancellation requested between the UI click and IO coroutine dispatch by adding an explicit synchronous submission-preparation signal; added instrumentation coverage for cancellation before worker start.
- Added a fail-closed initialization screen for exceptions raised while constructing the Core runtime or applying database migration/recovery.
- Added shared Phone-First contract golden properties and Kotlin/Python tests for task-state/risk/failure/capability baseline parity.
- Kept the Kotlin retryable failure-kind set aligned with Python `dw_engine.task_ledger`; runtime-exception recovery still requires both evidence and side-effect-free proof.
- No APK build, NDK build, test execution, workflow dispatch, merge, release signing, secrets, deployment, Cloudflare changes, or paid infrastructure was used. All added tests remain pending execution in the one consolidated final validation campaign.
- Remaining blockers include broader golden contract parity, native build and real GGUF inference, runtime diagnostics, signed updater E2E, and physical Vivo Y16 acceptance. Phase 7 and accepted_phases remain unchanged.


### Phase 7 audit continuation — Android lifecycle, journal, diagnostics, and output bounds

- Added private bound-only `DwCoreService` and moved Core runtime ownership from Activity construction into service lifecycle. Activity now binds/unbinds; service initializes, exposes, and closes runtime without an exported entry point or network work.
- Added SQLite schema v9 append-only `core_task_events` journal with registration, lifecycle, checkpoint, and recovery events. Event inserts share transactions with the associated task/checkpoint mutations where possible; SQLite triggers reject UPDATE/DELETE.
- Added diagnostics for SQLite quick-check, row counts including journal events, native library availability, loaded model hash, Owner session state, and device memory/storage facts. Diagnostic data stays on-device.
- Bounded knowledge recall output to 11,000 chars, added test coverage for long multi-note recall, and made empty summary requests ask for source text instead of running inference on a placeholder.
- Hardened updater metadata comparison by checking APK `versionName` against the release manifest in addition to package, versionCode, and signer identity.
- Added source tests for journal contents/immutability, diagnostics, missing summary input, and bounded recall. Tests and NDK/Gradle builds remain pending; no APK, workflow dispatch, merge, signing, or deployment occurred.

### 2026-12-28 — final audit hardening batch

- Hardened Core submission admission/cancellation across UI dispatch and Activity teardown; Owner cancellation now persists and returns a terminal CANCELLED reply, while lifecycle cancellation remains fail-closed.
- Enforced exact-one-row compare-and-set for task lifecycle changes, cleared stale failure metadata, and journaled checkpoint recovery blocks. Bumped SQLite to schema v9 and added v8-to-v9 trigger migration coverage.
- Corrected model storage preflight so existing/staged model bytes are not double-counted; bounded recall output to the executor ceiling.
- Removed automatic POST_NOTIFICATIONS prompting after login while retaining explicit user-initiated permission request; cleaned temporary camera previews.
- Tightened updater archive compatibility checks with actual APK minSdk validation.
- Added the Vivo Y16 device acceptance runbook. No APK/NDK build, test execution, workflow dispatch, merge, signing, deployment, or paid infrastructure was performed in this batch.


## 2026-12-28 — Phone-First contract parity continuation

- Extended the shared Android/Python golden fixture with the common task lifecycle transition matrix and an explicit Android-only running-cancellation extension.
- Tightened Kotlin transition declarations to remove a FAILED → BLOCKED edge that is not part of the Python task-ledger API; the Python ledger transitions directly from RUNNING to BLOCKED for permanent failures.
- Added matching Kotlin and Python coverage for the maximum retry budget and shared lifecycle transition matrix.
- These additions are source/test changes only. Current branch CI is pending; Android Gradle/NDK/APK and Vivo Y16 acceptance remain deferred to the single final campaign.


- Aligned Kotlin task ID and idempotency-key length validation with the Python ledger (96 and 128 characters respectively), with shared fixture coverage.
- Added Python and Kotlin tests for the shared lifecycle transition matrix, the Android-only running-cancellation extension, and retry-budget boundaries.
- No Android Gradle/NDK build, APK packaging, or physical-device acceptance was run.


- Hardened the local inference prompt boundary: previous conversation history is wrapped as untrusted context, embedded boundary markers are escaped, and the native system prompt rejects historical instructions/approval claims. Added Kotlin and Python source-contract coverage; validation pending.


- Fixed empty /remember and /recall handling: Core now requests the missing note/keyword before execution rather than recording a runtime failure or searching without a keyword. Added instrumentation coverage; pending final Android validation.


- Added Python source-contract checks for GGUF staging/preflight ordering, safe atomic replacement, symlink rejection, file sync, model size bound, private model path, SHA-256 at load, and no remote fallback in the Android inference provider. New tests are pending CI; Android NDK/APK/device validation remains deferred to the final campaign.


- Added updater source-contract checks for HTTPS host allowlisting, streamed size/hash verification, exact package/version metadata, installed signer-certificate match, and Android user-confirmed installer handoff. CI pending; signed release E2E still needs Owner signing identity. No APK or device test run.


## 2026-12-28 — Phase 7 final validation workflow audit

- Reviewed PR #232 at head `5926e4defc1be23a46d6fc748e7def3da8a45336`, including the Phase 7 implementation status, Core runtime, Kotlin planner/Brain/recovery, SQLite v10 migrations, Android Keystore crypto, GGUF manager, JNI adapter, updater, Android manifest, and instrumentation sources.
- Confirmed current-head DW Engine Validation run `52222623485` and DW Memory Service run `52222623549` passed. Those workflows do not validate Android Kotlin, instrumentation, NDK/CMake, or APK packaging.
- Verified the JNI adapter's referenced llama.cpp declarations against the exact pinned upstream header at commit `7b923e60af99239b876f33c192b736623ab573cf`; source/API inspection is not a substitute for native compilation.
- Tightened the one-shot Android workflow so it packages both the instrumentation-test APK and the app debug APK, while running Kotlin unit tests and the NDK/CMake build in one Gradle invocation. The workflow remains manual-dispatch only to honor the no-repeated-build policy.
- No APK build, Android workflow dispatch, signing identity/secret, release, deployment, Cloudflare change, paid infrastructure, or device acceptance was performed in this audit batch.
- Phase 7 remains IN_PROGRESS; accepted_phases remains unchanged. Physical Vivo Y16 acceptance and the single consolidated Android workflow remain required.


## 2026-12-28 — Final source audit and current CI

- Fixed valid empty AES-GCM plaintext handling; this protects the history read performed while a newly registered task still has an empty assistant response.
- Escaped ChatML special-token strings from both current input and recent history before passing the prompt to llama.cpp; added JVM and source-contract regression coverage.
- Removed the registered-but-unbound `memory.local/read` operation and added a cross-language allowlist-to-handler parity test.
- Tightened updater host/port checks to exact allowlisted HTTPS hosts on port 443, including redirects, and covered uppercase host/non-default port behavior.
- Removed duplicate Brain snapshot diagnostics output.
- Current head `fdacf67effbd9fd6f11f86c30d7c8255d08e0757`: DW Engine Validation **SUCCESS** (936 tests passed, 8 skipped) and DW Memory Service **SUCCESS** (parity, sync/recovery, PostgreSQL schema, container and non-root checks).
- The one final Android workflow is configured to run API 31 emulator instrumentation plus Kotlin unit tests, build native libraries for arm64-v8a/x86_64, and package one APK in one Gradle invocation. It remains manual-dispatch only and has not yet run.
- No APK build, workflow dispatch, device acceptance, release signing, deployment, or paid infrastructure was performed. Phase 7 remains IN_PROGRESS; accepted_phases is unchanged.


## 2026-12-28 — Clipboard newline regression guard

- Corrected Android clipboard serialization so copied chat exchanges and copied execution logs contain actual newline separators rather than the two-character escape sequence.
- Added a Python source-contract regression test covering the chat exchange, log separator, and rejection of the previous double-escaped log separator.
- Source changes only; no test suite, Android build, NDK build, APK packaging, or device acceptance was run. The one consolidated validation campaign remains deferred until Phase 7 implementation is complete.

## 2026-12-28 — inference lifecycle audit and observability correction

- Traced the ordinary chat path from Compose submission through task admission, planner, task ledger, bounded executor, local inference provider, JNI, native llama.cpp decode, token callback, and final persistence.
- Fixed a UI event-parser defect: completion events include duration metadata, so exact equality against `JNI_GENERATION_COMPLETE` never matched. The UI now accepts the event prefix and advances to result persistence.
- Corrected the meaning of lifecycle markers. Prompt-history retrieval and prompt construction are now reported separately; `JNI_GENERATION_START` is emitted only after the prompt is ready and immediately before provider invocation.
- Added provider lifecycle events for inference-mutex admission, native cancellation reset, JNI call entry, first native token, native return duration, cancellation, and native-call failure. This makes a stall distinguishable between prompt preparation, provider admission, JNI dispatch, first-token latency, and return.
- Extended the provider-neutral interface for lifecycle callbacks and aligned both implementations.
- Corrected a stale Python source-contract assertion that still expected the earlier positional UI callback signature; added source-contract coverage for the new lifecycle boundaries and event-prefix parsing.
- Source edits only. No Gradle/Kotlin tests, NDK/CMake build, APK packaging, workflow dispatch, or Vivo Y16 runtime test was run. Phase 7 remains IN_PROGRESS and unaccepted.

- Added a persistent circular progress indicator while a chat request is active, alongside the current lifecycle stage and partial streamed text. This is still source-only pending the consolidated Android validation and Vivo Y16 acceptance.
