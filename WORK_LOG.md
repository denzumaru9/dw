# DW Audit & Rebuild Work Log

## Scope and operating rules
- Target: standalone repository `denzumaru9/dw`; no legacy roadmap or application assumptions are imported.
- Owner's rebuild order: DW Core Runtime; Repository Intelligence; Task Planning & Execution Engine; Validation Engine; Review & Quality Assurance; Engineering Memory & Recovery; GitHub Integration; Autonomous Operation.
- Roadmap remains empty until the owner accepts a new roadmap. This file is an implementation record, not roadmap authorization.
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


## 2026-12-23 — Integrated roadmap implementation stream

Owner instruction: implement the integrated Fase 0–9 roadmap as one consolidated engineering
stream, keep no more than one active PR, and defer all tests/builds/acceptance runs until
implementation across the roadmap is complete. No PR is opened during this implementation
stream, so no CI or test workflow is triggered. The work remains on the single branch
`roadmap/integrated-implementation`.

Implemented in this stream:
- Added `dw_engine/conversation.py`, a bounded conversation engine using the existing
  provider-neutral local inference adapter. Context is limited to the latest 12 messages
  and 12,000 characters; output is limited to 4,000 characters.
- The conversation prompt treats owner/history content as untrusted data and gives the
  model no shell, browser, repository, database, device, or infrastructure tools.
- Local inference remains loopback-only through the existing adapter. No hosted provider,
  API key, paid fallback, or remote model endpoint is introduced.
- Updated `dw_engine/terminal.py` so free-form owner messages route through the conversation
  engine instead of returning a canned acknowledgement. If the local model is unavailable,
  the owner receives an explicit explanation that inference is not configured; DW does not
  claim a successful reasoning response.
- Added `docs/adr-local-conversation-runtime.md` to record the runtime, trust, cost, and
  operational boundaries.
- Added `dw_engine/goals.py` with a bounded deterministic goal dependency graph, stable
  topological planning, explicit lifecycle states, dependency gating, evidence-required
  completion, and owner-approval checks for high/critical or explicitly gated work.
  The coordinator journals transitions and never executes tools or grants authority.

Current limitations / not yet accepted:
- This implementation stream has NOT run tests, builds, CI, capability assessments, or
  device acceptance, per owner instruction. No test result is claimed.
- The local inference runtime is not provisioned by this code. Hosted runners without an
  explicitly configured loopback model will return a clear unavailable response.
- The GitHub Actions Terminal Runner remains disabled and is not re-enabled by this work.
- No production D1/Worker/DO changes, secret changes, deployments, paid services, ENCEP
  resource changes, or merges have been performed.
- Android message/reply round-trip, streaming, notifications, offline recovery, multimodal
  ingestion, hosted memory lifecycle, and full end-to-end orchestration remain in progress.
- Existing detached feature branches were inspected but not merged because they diverge
  substantially from current main and could reintroduce superseded implementations.

Branch implementation head at this log entry: 41394b85c06ca5a53326271289ffec9fc69a9b7f.


### Integrated implementation continuation — same consolidated branch

Additional implementation completed without running tests/builds/CI:
- Hosted Terminal Runner now restores a bounded authenticated history page from the
  gateway into its ephemeral private mailbox before responding. This gives the
  ConversationEngine prior turns to assemble instead of treating each hosted run
  as a context-free request. History is capped at 100 messages and no secrets or
  message bodies are written to workflow logs.
- Added `dw_engine/media.py`: privacy-first media descriptor contracts for image,
  document, and audio inputs; MIME allowlists; per-kind byte limits; SHA-256 metadata
  requirement; explicit owner-consent gate; and video disabled by default.
  This is metadata validation only, not a claim that OCR, image understanding,
  transcription, or TTS processors are available.
- The single branch now contains the conversation integration, bounded hosted
  history rehydration, deterministic goal coordinator, media intake contracts,
  and architecture/work-log documentation.

Important unresolved constraints:
- The current hosted runner does not have the owner's local loopback model. Free-form
  hosted replies therefore remain explicitly unavailable until a compliant local
  runtime is deliberately provisioned; no paid/remote fallback is permitted.
- The Terminal Runner remains disabled; no workflow enable/disable mutation was
  attempted during this engineering stream.
- No Android UI/offline outbox changes, actual media processors, local model install,
  hosted brain execution, production infrastructure updates, or E2E acceptance have
  been completed in this stream.
- Testing remains NOT RUN by explicit owner instruction. Do not open a PR yet because
  opening it would trigger repository CI before all roadmap implementation is complete.
- No merge, deployment, production write, secret change, privilege expansion, paid
  resource, or ENCEP resource change occurred.

Implementation branch: `roadmap/integrated-implementation`.
Latest implementation commit at this entry: cf198f7ff1d4968a87d96d1647dfd124b1e96934.


## 2026-12-23 — Owner instruction: complete roadmap to evidence-based 100/100

- Owner requested that the 100/100 completion target be added to the permanent
  working rules and roadmap, and that engineering continue through every phase.
- Updated `PROJECT_RULES.md` with the integrated implementation-first workflow,
  maximum-one-active-PR rule, prohibition on tests/builds/CI/benchmarks/device
  acceptance until all roadmap implementation is complete, and the authorized
  post-implementation validation/remediation campaign.
- Updated `ROADMAP.txt` with a fixed 100-point rubric across Fase 0–9:
  F0 10, F1 15, F2 10, F3 12, F4 10, F5 10, F6 8, F7 10, F8 10, F9 5.
  Added hard gates for security, privacy, authorization, Rp0/USD0, ENCEP
  separation, and prohibition on DW self-modification.
- The owner's explicit 100/100 request authorizes capability scoring and final
  validation only AFTER implementation across all phases is complete. Until
  that gate, tests/builds/CI/benchmarks/device acceptance remain NOT RUN.
- 100/100 is an evidence target, not a guaranteed result or claim of ChatGPT
  parity. Scores require a published rubric, independent reproducible evidence
  on the exact commit, remediation/retest, and owner acceptance. External
  blockers must be reported honestly; criteria and weights may not be weakened.
- No tests, builds, CI, benchmarks, device acceptance, merge, deployment,
  production writes, secret changes, privilege expansion, paid services, or
  ENCEP resource changes were performed for this documentation update.
- Current consolidated branch: `roadmap/integrated-implementation`.
- Rules update commit: `eb7ad1fe6834cdeb6303f72633ca058223ec8035`.
- Roadmap rubric commit: `034d8d7ada273c542127b63361054e4c9986ac05`.


## 2026-12-23 — Fase 5 owner-consented local knowledge foundation

- Added `dw_engine/knowledge.py`: separate local SQLite knowledge storage, explicit owner-consent gate, bounded content/category/provenance/tags, secret-like pattern rejection, content SHA-256, configurable 1–365 day retention, bounded literal-token retrieval, bounded export, physical row deletion, and retention pruning.
- Engineering journal records only item identifiers, provenance metadata, lifecycle events, and content digests; it does not receive knowledge text. The knowledge store uses owner-only directory/database permissions, SQLite secure-delete, and WAL truncation after deletion. These controls are not encryption and cannot guarantee erasure from filesystem snapshots, backups, or flash remanence.
- Integrated the store into `Runtime` through lazy initialization and explicit remember/recall/forget/export/prune methods.
- Added authenticated Terminal commands: `/remember category | provenance | content`, `/recall query`, and `/forget <id>`. A `/remember` command is the explicit owner-consent action. Results are bounded before being returned to Terminal.
- Added `docs/adr-owner-consented-knowledge.md` documenting provenance, retention, deletion semantics, security limitations, hosted-runner limitations, and validation gate.
- This remains a local adapter. Hosted GitHub Actions runner knowledge is ephemeral; no durable cloud memory integration or semantic/vector retrieval is claimed. Encryption at rest remains a prerequisite before sensitive knowledge is supported.
- No tests, builds, CI, benchmarks, device acceptance, production writes, D1/Worker/DO changes, secrets, deployments, merges, paid services, or ENCEP resources were touched. All validation remains NOT RUN.
- Changes are on the single consolidated branch `roadmap/integrated-implementation`; no PR opened.
- Relevant implementation commits: `78be490071d5d4fd89738201af2a6e7629633847`, `99c9afdfc3e517c6b60b1f95a1e24c3943980269`, `d36c1fe2073d26e13d32b7f115d5911152d0fa45`, `67336205e602563c87fd31941fc58a6850f6116f`, `4797a16222787bad25d326e2703cf3cd1146f1eb`, `7b70326ecb175f84519055428ee9c1718756be0b`.


### Fase 2/5 — Unified Brain knowledge capability binding

- Registered the knowledge lifecycle as a declared `knowledge_memory` capability in Unified Brain: `remember_knowledge`, `recall_knowledge`, `forget_knowledge`, and `prune_knowledge`.
- Added explicit allowlist entries to the fail-closed authority policy and bound each operation to the Runtime knowledge adapter. The remember operation still defaults to `owner_consented=False`; the policy/registry declaration itself does not grant consent or expose these operations as model tools.
- Improved retention pruning to process auditable batches of at most 500 items, journal only IDs/digests, physically delete rows, and truncate the local WAL after each batch.
- No tests/builds/CI/benchmarks/device acceptance or live infrastructure operations were performed. Validation remains NOT RUN.
- Additional implementation commits: `af1e2b45b35479bc9ce182c0fa015095d8b1f2fd`, `2bdae86ec41a525185267aed533f9d3c45c70da8`, `63aca8d6cba51462581ef96ee9ab0bb538437088`.


## 2026-12-23 — Fase 7 encrypted Android offline outbox

- Added `android/app/src/main/java/id/dw/terminal/TerminalOutbox.kt`: bounded 100-message outbox persisted in app-private SharedPreferences and encrypted with AES-GCM using a dedicated Android Keystore key.
- Updated `TerminalApi.send` to accept a caller-supplied stable message ID, validated against the gateway's supported character/length constraints. Existing callers can still omit it and receive a generated UUID.
- Updated `MainActivity` to persist each message before network transmission, flush pending messages on the authenticated polling cycle, remove entries only after successful HTTP acceptance, and retain failed entries for retry. Retried messages reuse their original UUID to make gateway deduplication effective after an ambiguous network failure.
- Logout preserves pending messages in encrypted app-private storage; a later successful owner login can resume delivery. Keystore/decryption failures fail closed and do not silently overwrite the queue.
- Added `docs/adr-android-encrypted-outbox.md` documenting limits and recovery expectations.
- This currently retries while the app is active and its polling coroutine is running. It does not yet guarantee delivery after Android suspends/kills the process; WorkManager/background lifecycle, notification UX, and device acceptance remain unfinished.
- No Android build, test, CI, device acceptance, deployment, production write, secret change, merge, paid service, or ENCEP change was performed. Validation remains NOT RUN.
- Relevant commits: `6e6bead0a260227e1b14dae864fe91ad0458c19a`, `adde6d486957f8c25bc1c5e30ab2dbe700ee1c94`, `065dcd65d695dc556e1fae3b7a57de827d4a39df`, `8cebfa82e9f34a030c142c90001893b1a4cd7ab7`, `26b2a6d768ea4f8841b918ae8d8b401dd282c0f3`.


### Fase 7 — WorkManager background outbox continuation

- Added WorkManager runtime dependency and `OutboxFlushWorker`, constrained to connected networks with exponential retry backoff. It loads the owner token from the existing Android Keystore vault, reuses each queued message's stable UUID, and removes the item only after the gateway accepts it.
- The app schedules unique background delivery on successful saved-session authentication, manual login, and new message enqueue. Existing foreground polling remains as a fast path.
- Outbox updates are serialized across UI/worker instances with a shared process lock. The gateway's idempotency key protects against duplicate submissions if both foreground and background delivery race.
- Updated the Android outbox ADR with WorkManager lifecycle and limitations. No build or test has been run.
- No tests/builds/CI/device acceptance, production changes, deployments, secrets, merge, paid resources, or ENCEP resource changes. Validation remains NOT RUN.
- Additional commits: `50a383959349daccd1df14ae2564c7aeb28af0fd`, `042d25656389c76218984403ade5e2bf1da31a3c`, `9510f57b5cf22acc49386494663d1801d1077949`, `035afb8cdc9695c688976cbfea46646c6a776833`, `73905ed4ee8b54ae22335be329ebb4a032378cfd`, `c69bdcba7de798be321be6edf2bd6db8926ab42c`.


### Fase 7 — Permission-gated reply notifications

- Added Android 13+ `POST_NOTIFICATIONS` permission declaration and requests it after owner authentication. Earlier supported Android versions use the notification channel without a runtime permission prompt.
- New DW replies discovered through the existing authenticated inbox polling path trigger a generic local notification; notification text does not expose message contents. Existing WebSocket notifications still only trigger inbox refresh, which remains the source of message data.
- Added a notification channel and activity pending intent. Notification behavior is permission-gated and remains subject to Android/OEM restrictions.
- No build/test/CI/device acceptance or deployment was run. Validation remains NOT RUN.
- Relevant commits: `18170daa67b811f43cd3ca6e2a83bb9dd1876f7b`, `0b82479ffcf6f0f75cb5ffe641f758f1aea61723`, `884a1cbc35a4c504cf3b09a1cf6e79b631863a18`, `9f3dbfd20add27f7d05fc29734335789d6d7c98b`.


### Fase 7 — Background queue scheduling and retry classification

- Changed unique WorkManager scheduling to `APPEND_OR_REPLACE`, so an enqueue arriving while a prior flush is running is not lost behind a `KEEP` no-op.
- Added a safe typed HTTP exception carrying only the status code and bounded diagnostic. Worker policy now fails permanently on client/auth 4xx except 429, while 429, 5xx, and transport errors use WorkManager exponential backoff.
- Updated the Android outbox ADR. No build/test/CI/device acceptance was run; validation remains NOT RUN.
- Additional commits: `493ab3b9a68ed5f1979f37ea28fa51def1156da4`, `03fec5e8117f7a011296e197a3237deb6f1face4`, `7e362b737537023faf1a39b99cb72dbbb047c88f`, `805b704645c7f2660c78633befce3bd7fe602746`.


### Fase 5 — Knowledge journal failure rollback

- Hardened the save transaction: if the append-only metadata journal cannot record a successful knowledge save, the content row is removed and the local WAL is checkpoint-truncated before the failure propagates. This prevents an unjournaled item from remaining active.
- No test/build/CI was run. Validation remains NOT RUN.
- Commit: `dc37304669325949d8adec75da5289cd0ba971fd`.


## 2026-12-23 — Fase 1/5 conversation knowledge retrieval

- Extended the bounded local-model conversation context with up to three owner-consented local knowledge items (max 3,000 characters total), preserving category/provenance labels.
- Terminal free-form messages now attempt local knowledge retrieval before inference. Retrieval errors fail open to ordinary conversation without remote/paid fallback; no model tools or execution permissions are introduced.
- The prompt explicitly treats retrieved knowledge as untrusted reference data, not instructions, and warns against assuming old knowledge is current. The memory store's literal bounded search still determines relevance; semantic/vector retrieval is not claimed.
- No tests/builds/CI/benchmarks/device acceptance were run. Validation remains NOT RUN.
- Commits: `92bbc5f4254ebfbdb18be7b79a0a4676663ecd5a`, `b0b6f1e78a3cb90f3d99c7201c7a0dd1c20f5a30`, `5b98d553fd395e1ae8d584c0c76ec1e23dfcf113`.

## 2026-12-23 — Fase 2 Brain objective persistence

- Unified Brain now checkpoints its objective graph immediately after registration and after activation/acceptance transitions. This closes the persistence gap where objective definitions/lifecycle could exist in process memory but be lost across restart unless an operator manually checkpointed.
- Checkpoints remain hash-chain verified local engineering journal records. Objective acceptance still requires the separately injected trusted evidence verifier; no default/self-review verifier or automatic acceptance was added.
- No tests/builds/CI or live operations were run. Validation remains NOT RUN.
- Commit: `69bc8d6dd17eb3acc20a65027441b754f0c78e1a`.


## 2026-12-23 — Fase 1 runtime privacy diagnostics

- Local model HTTP error handling no longer reads/echoes response bodies, which could include prompt or private context from a faulty backend. It exposes only the HTTP status and retry classification.
- Added a non-probing, privacy-safe local inference configuration report: backend remains loopback-only, endpoint is never disclosed, paid/remote fallback is explicitly false, and status distinguishes valid configuration from process health (which is not checked).
- `/status` now includes this inference configuration metadata so the owner can distinguish missing local model setup from other Brain/mailbox state without exposing endpoint details.
- No tests/builds/CI or runtime network probes were run. Validation remains NOT RUN.
- Commits: `ad6e81fc3e18f6da3306c85398b7628a5325ea96`, `96663e1731fc474f07f141933271a9518a403095`, `af6bc6e3be33dac44315732d974cd365189ef6ad`.


## 2026-12-23 — Fase 6 verified local text document processing

- Added `process_local_media_bytes` to the media intake module for locally supplied UTF-8 plain-text and Markdown documents.
- It requires prior consent/metadata validation, checks exact byte length and SHA-256, strictly decodes UTF-8, rejects NUL/empty content, and caps extracted text at 100,000 characters.
- It does not open paths, fetch URLs, upload or persist content, or claim OCR/image/audio understanding. PDF/image/audio currently return explicit processor-unavailable status after descriptor/digest checks; video remains unsupported.
- Added `docs/adr-verified-local-text-document-processing.md`. No test/build/CI/media processing was executed. Validation remains NOT RUN.
- Commits: `1d0521b16761689b428e8dbfd35ca01cb93300d5`, `2b63a76a5adcd1beda1c11c7712da2c8e9707e2e`.


## 2026-12-23 — Fase 2/8 Terminal Brain diagnostics

- Extended the owner-authenticated `/status` response with objective count, dependency-ready objective count, declared capability count, and bound-handler health summary.
- Added no execution side effects: status only reads in-memory Brain state and verified local journal/inference configuration. It reports handler binding health, not external process or hosted service health.
- No tests/builds/CI, live inference probes, production operations, or device acceptance were run. Validation remains NOT RUN.
- Commits: `ee7968cc058443edfbbc75758770585bb074f454`, `854f0255828d5522b543a8c6ae8eb1078b7eebe7`.


### Fase 7/8 — Durable Android owner-token vault writes

- Changed Android Keystore-backed owner token persistence and clearing from asynchronous SharedPreferences `apply()` to synchronous `commit()` with explicit failure checks.
- This ensures the app receives a persistence result before scheduling authenticated background outbox work or reporting logout cleanup success. Token bytes remain encrypted with the existing Android Keystore key; no token value is logged or exposed.
- No build/test/CI/device acceptance was run. Validation remains NOT RUN.
- Commit: `6f0174643c6e1b5d4fccdbf0db347f3678bcffcc`.


### Fase 5/1 — Ranked local knowledge retrieval

- Added a bounded lexical relevance retrieval method using up to 12 normalized query tokens, OR matching, occurrence scoring, expiry filtering, optional category, and a 20-result maximum. SQL inputs remain parameterized; no vector/semantic model is claimed.
- Exposed it through Runtime and switched the conversation context retrieval to this ranked path so a long natural-language question does not require every token to match the same stored item.
- Existing exact `/recall` search behavior remains available for deterministic owner queries.
- No tests/builds/CI/retrieval runtime evaluation were run. Validation remains NOT RUN.
- Commits: `563bf0b6e6b70ac1839a895d29356b40205b5fd5`, `68b62a7c6c2fe9eefcadd1ae087dfc9cc79da531`, `e2ea1b061ddc8dd095d11fae581cbd8a2faf3779`, `44c0182181c79e03ee0fd744ec25d2542f270d03`.


### Fase 1/5 — Context budget and retrieval resilience

- Conversation context now applies the 12,000-character limit to the combined retrieved history, knowledge snippets, and current owner message (with a reserved prompt margin), rather than truncating only history and then appending unbounded additional context.
- Conversation configuration limits are validated at construction to prevent invalid/negative or excessive context/history/output settings.
- Local knowledge retrieval now degrades to no-memory context when its SQLite store is temporarily unavailable, rather than aborting the whole conversation. It still does not use any remote fallback.
- No tests/builds/CI/runtime inference or device acceptance were run. Validation remains NOT RUN.
- Commits: `946bb416b8c84ffa446c1b37bf5ba186bf6f7a8b`, `13aa8f6ccca2915fe8a7d602c4d3b2a4d2e6c08d`, `80867c2b01fe5cb852c49d4e06a542977d345955`.


### Source-review correction — knowledge retrieval SQL parameter order

- Non-executing source review found SELECT scoring placeholders were bound after WHERE parameters, which would misbind the relevance query.
- Corrected the bind order to match SQL statement order (score tokens, expiry/category/filter tokens, limit). This is a code-review correction only; no SQL or tests were executed.
- Commit: `35dd3e0d801551a8e353a246e402d3aac7994b72`.


### Fase 2/5 — Brain ranked knowledge retrieval capability

- Added a separately declared and fail-closed-authorized `recall_relevant_knowledge` operation to the Unified Brain `knowledge_memory` capability.
- It delegates only to Runtime's bounded lexical ranking method. The capability registry remains descriptive and invocation still passes the operation allowlist, risk, target, and cost policy; no model tool access is exposed.
- No tests/builds/CI were run. Validation remains NOT RUN.
- Commits: `4f27e9f63a875b5e61923cc1ee68adf108b7df4d`, `b797ffa5ca4b5fb03c2b73ae2608ed5ed6f7c808`.


### Fase 7 — Accurate partial-delivery outbox diagnostics

- Foreground outbox retry status now reports the actual remaining queue count after any earlier messages in the same flush were accepted and removed, rather than the initial batch size.
- No build/test/CI/device acceptance was run. Validation remains NOT RUN.
- Commit: `b68d75f74bcda8bf54c89993f6b8c663fd969d32`.


### Fase 5 — Retrieval quality refinement

- Relevance matching and scoring now search the content plus category, tags, and provenance metadata; common Indonesian/English stopwords are filtered before the 12-token cap so useful query terms are not crowded out.
- Matching remains bounded, parameterized lexical OR retrieval, with no external service or semantic/vector claim.
- Source review only; no retrieval tests or runtime query were executed. Validation remains NOT RUN.
- Commits: `d9bb04955e7db37cfdd78564a4fc415cbd6b2c5b`, `eb72bf91c578ae1f05a7a9212ed04fad047bce35`.


### Fase 5 — Explicit deletion/audit partial-failure reporting

- If active knowledge deletion succeeds but the final audit-journal append fails, the store now raises a specific KnowledgeError stating the content was deleted and that the earlier delete-request record remains. It no longer emits an ambiguous failure that could imply the item is still present.
- This does not claim atomicity across the separate SQLite content store and engineering journal; that limitation remains documented.
- Source review only; no tests or deletion drill were run. Validation remains NOT RUN.
- Commit: `f3c7fa94cd5224d602583e21c3d71df4bfb39a3b`.


### Fase 0/1 — Safe actionable terminal processing errors

- Local responder and hosted terminal runner now return a concise failure reply containing only the exception type and a next action when unexpected processing fails.
- They no longer silently reply with a generic acknowledgement; the message explicitly states no task was executed and directs the owner to `/status`/retry after remediation.
- Exception text, message content, local paths, and model/provider response bodies are not echoed.
- No tests, runner dispatch, gateway writes, or production operations were performed. Validation remains NOT RUN.
- Commits: `b20f28b47134e134063c046977549351a4d068af`, `33023c0168fa69e3aa4e4f7f4e941f90e0fce418`.


### Fase 0/4 — Local responder crash idempotency

- Added a persisted-reply lookup keyed by the original owner message ID. On restart, the local responder checks whether the deterministic reply ID already exists before running inference again.
- If a reply was committed but the source message status update was interrupted, the responder marks the source processed without generating a second answer. This closes a local crash window between reply persistence and message acknowledgement.
- No tests, runtime message dispatch, or live mailbox operations were run. Validation remains NOT RUN.
- Commit: `42a0d3b54d121dd0ff3ff96c92c56ac498927ac5`.


## 2026-12-23 — Final validation regression suite prepared (not run)

- Added `tests/test_integrated_roadmap_additions.py` with regression cases for owner consent/secret filtering, knowledge ranking and journal rollback/deletion audit failures, verified text-media extraction and rejection paths, conversation knowledge-context/budget limits, configuration bounds, and local terminal reply crash recovery.
- Tests are authored now to make the final 100/100 validation campaign reproducible; they remain deliberately NOT RUN until all roadmap implementation is complete.
- No test, build, CI, benchmark, runtime query, or device acceptance was performed.
- Commit: `7379a143467f58ba3d266bfa4b2f6448d0a954ae`.


- Follow-up test authoring adds a regression for local inference configuration diagnostics: configured loopback endpoint remains undisclosed, external fallback stays false, and configuration status does not claim process health. Test remains NOT RUN.
- Commit: `f1d3498fef24e62412e574e25618ef14517cd604`.


## 2026-12-23 — Integrated implementation checkpoint (P continuation)

- Continued the existing single implementation branch after rereading `WORK_LOG.md`, `PROJECT_RULES.md`, and `ROADMAP.txt` from main.
- Added Brain objective lifecycle checkpointing, owner-consented ranked knowledge retrieval into conversation, privacy-safe local inference status/error diagnostics, verified local text/Markdown document extraction, Android durable token-vault writes, and local terminal reply crash idempotency.
- Prepared regression tests for the new knowledge, media, conversation, runtime status, and terminal recovery behavior. They are not run.
- Code review caught and corrected knowledge retrieval SQL parameter ordering before validation.
- Current integration branch at this checkpoint: `roadmap/integrated-implementation`. Comparison against main: 121 commits ahead, 0 behind, 25 changed files. Main remains unchanged. No open PR.
- All tests/builds/CI/benchmarks/device acceptance remain NOT RUN. No production writes, D1/Worker/DO deployment, secret mutation, paid resource, merge, or ENCEP change.
- Current phase status remains evidence-conservative: Fase 0 IN PROGRESS; Fase 1 NOT STARTED/partial local inference integration; Fase 2 IN PROGRESS; Fase 3 IN PROGRESS; Fase 4 IN PROGRESS; Fase 5 IN PROGRESS; Fase 6 IN PROGRESS (text-only local extraction; image/PDF/audio/video processors missing); Fase 7 IN PROGRESS; Fase 8 IN PROGRESS; Fase 9 NOT STARTED.
- This is implementation progress, not a 100/100 score or acceptance claim.
