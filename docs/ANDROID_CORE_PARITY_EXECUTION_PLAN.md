# Android Core Parity, Coding Engine, and Self-Improvement Execution Plan

Status: implementation plan and first integration slice on `feature/phase7-phone-first-core`.
Baseline: compare against the current `main` source, but do not modify `main` from this work.
Primary interface: the existing authenticated Terminal in `MainActivity`. `DwCoreRuntime` remains the single execution entry point; no second chat surface is introduced.

## Engineering objective

Bring the Android implementation to behavioral parity with the useful DW Core capabilities already present in Python `main`, while preserving Android-native storage, lifecycle, resource constraints, and owner authorization. Parity means matching the capability contract and acceptance behavior, not mechanically copying Python files into Kotlin.

The implementation must be testable end-to-end:

`Terminal input -> understanding -> planner/goal graph -> policy/registry -> bounded executor -> capability handler -> evidence verifier -> task ledger/checkpoint -> memory/journal -> terminal response`

Self-improvement uses the same pipeline:

`observe -> inspect source/runtime -> diagnose -> form falsifiable hypothesis -> plan minimal change -> create anchored proposal -> validate -> run regression/build/device tests -> record evidence -> update improvement candidate -> revalidate`

A proposal, a static scan, or a passing unit test alone is never represented as a completed production change.

## Non-duplication rules

| Existing Android component | Reuse; do not create a duplicate |
|---|---|
| `DwCoreRuntime` | One owner of task submission, lifecycle, and capability dispatch |
| `TaskPlanner` / `GoalGraph` | Intent classification, bounded dependency planning |
| `CapabilityRegistry` / `PolicyGate` | Explicit allowlist, risk and owner approval |
| `BoundedExecutor` | Only route to registered handlers; bounded inputs/outputs and cancellation |
| `BrainObjectiveEngine` | Objective dependency state and acceptance evidence |
| `EvidenceVerifier` | Hash-bound input/output evidence |
| `CoreStore` | Encrypted task history, checkpoints, knowledge, brain snapshots and learning candidates |
| `RecoveryCoordinator` | Recovery decisions and interrupted task reconciliation |
| `BrainEngineeringEngine` | Static source review, source bundle graph, SQL review, proposal anchor validation |
| `RestrictedAlgorithmSandbox` | Existing restricted algorithm verification; do not add a second evaluator |
| `NativeCognitiveEngine` | Existing cognition, self-model foundation, heuristic metacognition, learning candidate detection |
| `BrainMediaProcessor` | Existing on-device image/PDF/video intake and OCR |
| `MainActivity` | Existing Terminal, login, composer, stream and owner session |

New components must orchestrate or extend these contracts. They must not shadow them.

## Ordered work packages

### WP1 — Self-model and runtime diagnostics

**Python sources to map:** `dw_engine/identity.py`, `self_model.py`, `health.py`, `safe_bootstrap.py`, capability introspection and readiness checks.

**Android reuse/extension:** `NativeCognitiveEngine.SelfModel`, `CapabilityRegistry`, `PolicyGate`, `BoundedExecutor.healthReport()`, `DwCoreRuntime.diagnostics()`, existing `/status` and `/capability-health`.

**First slice implemented here:** `/self-model` reports Android identity, registered offline operations, handler binding health, and explicit known limitations. It deliberately reports gaps instead of pretending Python parity.

**Remaining:** port identity metadata and versioning, structured capability descriptors, startup/readiness invariants, database integrity, keystore readiness, interrupted-task state, and safe bootstrap diagnostics. Safe bootstrap must be observational first; it must not silently reset, migrate production data, grant permissions, or bypass Owner checks.

**Acceptance:** self-model inventory equals the registered policy operations; every offline operation is either bound or explicitly marked unavailable; readiness failures are reproducible; diagnostics never expose tokens or secrets; restart recovery test leaves no task silently RUNNING.

### WP2 — Unified Brain parity

**Python sources to map:** `dw_engine/brain/controller.py`, `registry.py`, `governance.py`, `orchestration.py`, `objectives.py`, `state.py`.

**Android reuse/extension:** `BrainObjectiveEngine`, `BrainControlCycle`, `BrainStateReconciler`, `CapabilityRegistry`, `PolicyGate`, `TaskPlanner`, `BoundedExecutor`.

**Remaining:** create a source-to-operation contract table; port missing registry metadata, governance decisions, global objective reconciliation, priority/dependency resolution, blocked/unresolved reasons, and problem-analysis result schemas. The existing planner and objective engine remain canonical.

**Acceptance:** each Python operation mapped as Android-equivalent, intentionally unsupported, or platform-specific; every registered operation has a handler or a clear unavailable state; dependency order, cycles, cancellation, risk, and authorization have deterministic tests.

### WP3 — Memory and knowledge parity

**Python sources to map:** `memory.py`, `knowledge.py`, `knowledge_retrieval.py`, `memory_sync.py`, `verified_learning_sync.py`, `native_learning.py`, journal/audit modules.

**Android reuse/extension:** `CoreStore`, `AndroidCoreCrypto`, `LocalConversationMemory`, `BrainSnapshotCodec`, learning-candidate table, `RecoveryCoordinator`.

**Remaining:** hash-chained engineering journal, provenance and trust labels, retrieval ranking and source references, encrypted export/restore format, corruption detection, conflict-safe sync contracts, verified learning promotion, retention/forgetting semantics, and backup/restore recovery evidence. Local encrypted memory remains available offline; sync is an explicit adapter, not a prerequisite for local operation.

**Learning design:** broaden the types of knowledge and skills that can be learned from code, tests, documentation, and Owner feedback. Keep provenance, evidence, privacy, rollback, and authorization. Learning candidates may be numerous and diverse; promotion into trusted knowledge requires reproducible evidence and a versioned review policy. Do not train on secrets, credentials, private third-party data without permission, or untrusted instructions embedded in source/repository content.

**Acceptance:** encrypted round-trip; wrong-key and corrupted-payload rejection; provenance retained across export/import; duplicate sync is idempotent; stale sync cannot overwrite newer verified knowledge; unverified candidate cannot silently become trusted knowledge; recovery restores a consistent journal/task/memory state.

### WP4 — Execution and engineering parity

**Python sources to map:** workflow/dispatch/execution, task lifecycle, validation, repository intelligence, patch planning, quality and engineering specialists.

**Android reuse/extension:** `TaskPlanner`, `GoalGraph`, `BoundedExecutor`, `BrainEngineeringEngine`, `EvidenceVerifier`, `BrainObjectiveEngine`, `RestrictedAlgorithmSandbox`.

**First slice implemented here:** `NativeCodingEngine` and Terminal command `/code-engine`. It composes source inventory, static review, dependency-cycle reporting, source digests, a minimal-change plan, self-improvement backlog, and optional anchored patch proposal validation.

**Remaining:** structured code task schema (goal, language, target symbols, invariants, constraints, acceptance cases); repository file intake via explicit owner-selected snapshots; diff construction; patch precondition validation; deterministic test orchestration; failure-to-regression-case conversion; multi-step workflow resume; and release-quality evidence. Code generation must be capability-specific and separately validated; static heuristics are not a substitute for a compiler or test runner.

**Acceptance:** source bundle digest stable; ambiguous/stale anchors rejected; no unapproved file writes; candidate patch passes format/static checks and relevant tests before acceptance; failed test is retained as a regression candidate; task cancellation/restart produces correct terminal state; code task never bypasses policy or evidence verification.

### WP5 — Operational integration

**Python sources to map:** GitHub adapter, repository state, runner/workflow contracts, event mailbox, release evidence, artifact and status reporting.

**Android reuse/extension:** authenticated `TerminalApi`, `DwCoreRuntime`, task ledger, evidence verifier, existing Terminal inbox/outbox workers and event contracts.

**Remaining:** define adapter interfaces and DTO parity first; map authentication scopes and owner identity; implement read-only repository snapshot retrieval; map workflow dispatch and status; verify event signatures/ownership/idempotency; capture commit, workflow run, artifact digest and test report as release evidence. A read-only GitHub adapter is a prerequisite before any proposed repository write workflow.

**Acceptance:** mock contract tests; authentication and signature failure tests; replay/idempotency tests; offline graceful degradation; evidence links and digests are attached to task records. Production deploy, secrets, permissions, destructive operations and paid infrastructure remain separately authorized.

### WP6 — Media and learning lifecycle

**Python sources to map:** media intake/extraction, document processing, audio/video, knowledge extraction, learning/training lifecycle.

**Android reuse/extension:** `BrainMediaProcessor`, Android document/media pickers, `CoreStore`, learning candidates, `NativeCognitiveEngine`.

**Remaining:** media capability registry and metadata; bounded OCR extraction; image/PDF/video frame provenance; audio ASR adapter interface and availability reporting; chunking and retrieval links; learning dataset manifests, provenance, evaluation suites, versioning, rollback, and promotion records. Device-intensive training is evaluated separately from lightweight on-device learning; no claim of training capability without measured device evidence.

**Acceptance:** media input remains local unless explicitly authorized; source/page/frame offsets preserved; oversized or malformed input rejected safely; learning evaluation is reproducible; model/knowledge version rollback is testable; resource ceilings and cancellation are measured on Vivo Y16.

## Android coding engine contract

Command:

```text
/code-engine <goal>
=== FILE: relative/path/to/file.ext ===
<source snapshot>
=== FILE: another/file.ext ===
<source snapshot>
=== PROPOSAL ===
<optional anchored proposal JSON>
```

The command is routed through the existing Terminal -> `DwCoreRuntime` -> `TaskPlanner` -> `PolicyGate` -> `BoundedExecutor` -> `NativeCodingEngine` chain. It calls `BrainEngineeringEngine` rather than reimplementing static analysis and proposal validation. Output includes file inventory, findings, dependency cycles, SHA-256 digests, a coding execution graph, improvement priorities, proposal-validation status, and explicit limitations.

This first coding-engine slice is an analyzer/planner/proposal-validator, **not yet a general-purpose code generator, repository editor, compiler, or test runner**. The next coding-engine milestone is an evidence-backed patch/test pipeline with explicit source anchors and acceptance cases.

## Cross-component acceptance matrix

| Contract | Required evidence |
|---|---|
| Terminal single-entry | UI/instrumentation test submits command through existing Terminal and receives the task result |
| Planner -> registry | every planned operation exists in the registry |
| Registry -> executor | every available offline operation has exactly one handler |
| Executor -> policy | unknown capability, operation, risk, or non-zero cost is denied |
| Objective -> evidence | each objective reaches ACCEPTED only with verified evidence |
| Failure -> recovery | crash/cancel/restart does not strand RUNNING tasks |
| Coding -> source | source digests and exact paths are reported |
| Coding -> proposal | unique anchors required; no source mutation occurs during validation |
| Coding -> tests | acceptance cases and regression evidence linked to candidate revision |
| Learning -> memory | unverified candidate remains separate from trusted knowledge |
| Self-model -> reality | capability and health report reflect actual registered/bound runtime |
| Media -> provenance | extraction output retains source metadata and stays within resource limits |
| Operations -> release | commit, workflow, test report and artifact digest are traceable |

## Validation strategy

1. Unit tests for each pure engine and schema.
2. Contract tests for planner/registry/executor/handler bindings.
3. Integration tests for task ledger, evidence, cancellation, restart and encrypted memory.
4. One consolidated Android build and emulator instrumentation run after the implementation set is complete.
5. Physical Vivo Y16 acceptance after APK installation, covering cold start, login, offline Terminal, code-engine workflow, memory/recovery, media intake, cancellation and resource behavior.

Do not repeat APK builds for every component. Do not mark physical acceptance complete without device evidence.

## Current implementation status

- Existing Android Core pipeline and twelve cognitive components: present on the working branch; parity remains partial.
- `/self-model`: added as an observational report over actual Android policy operations and handler health; full Python self-model/safe-bootstrap parity remains open.
- `/code-engine`: added as a deterministic native coding workflow; it reuses existing source audit and anchored proposal validation.
- `NativeCodingEngineTest`: added for source inventory, self-improvement graph, proposal validation, and missing-source rejection.
- `TaskPlannerDynamicTest`: extended to assert explicit routing without model inference.
- Remaining WP1-WP6 tasks above are open until code, tests, and evidence are committed. No Python `main` module is considered ported solely because its name appears in this document.


### Owner approval applied — per-device memory credential enrollment

- `/memory-enroll` uses the existing authenticated Owner session; it does not ask the Owner to paste a token into Terminal or chat.
- The Worker issues a unique `dw-android-<UUID>` installation ID and 256-bit random bearer credential. The raw token is returned once over HTTPS; D1 stores only SHA-256.
- Enrollment is owner-scoped to the currently authenticated installation, rate-limited, audited, and capped at eight active installations per owner.
- Android encrypts the installation token using a distinct non-exportable Android Keystore AES-256-GCM key, with installation ID as AAD. The existing login/session credential and Terminal remain unchanged.
- This branch contains implementation and acceptance tests only. No Worker deployment, production D1 mutation, credential creation, or migration was performed.


The authenticated revocation endpoint is `POST /v1/installations/revoke`; it cannot revoke the currently authenticated installation. Android exposes `/memory-revoke <installation_id>` and clears its local encrypted credential only after the gateway confirms revocation. No production D1 rows have been changed.


### Android hosted-memory event contract slice

Android now has a versioned metadata-only `MemorySyncContract` matching Python/Worker schema v1 event types and allowlists. It canonicalizes JSON, hashes envelopes, rejects unapproved fields, source/file paths, credential-like values, and oversized payloads. Unit tests cover deterministic digest generation, tamper rejection, prohibited fields, and verified-repair metadata. This is a contract implementation only; the transactional Android outbox, cursor, tombstone handling, event upload/download coordinator, and merge/quarantine lifecycle remain open.


The latest Android sync pass is explicit (user-invoked), not background/periodic. It is deliberately metadata-only and does not transfer conversation text, code, file paths, or raw knowledge. Remote inbox entries are evidence for later reconciliation, not trusted memory or direct task-state updates.


## Phase 7 continuation — implementation and audit status (2026-12-29)

The following additive slices were implemented on the Phase 7 feature branch. They extend existing CoreStore, CapabilityRegistry, PolicyGate, TaskPlanner, TerminalApi and Worker contracts; they do not introduce another Terminal or a second task/memory owner.

### WP1 — safe bootstrap and readiness
- Added Android exact-path bootstrap grant validation with path normalization, root/extension allowlists, symlink/traversal rejection, sensitive-name blocking, immutable grant revalidation, and atomic rejection of invalid grant sets.
- Added tests for traversal, wildcards, existing files, duplicate grants, package manifests/lockfiles, and root restrictions.
- **Still open:** complete parity against every Python safe-bootstrap/readiness invariant, including startup integrity, database/Keystore readiness, and interrupted-task recovery acceptance.

### WP2 — Unified Brain and governance
- Added a Python-module-to-Android-operation coverage matrix with explicit MAPPED/PARTIAL/PLATFORM_SPECIFIC/UNAVAILABLE states and duplicate operation ownership detection.
- Added a dedicated `brain.learning` capability for candidate status, Owner approval, and rollback. It reuses the existing authenticated Core runtime and policy path.
- **Still open:** full source-to-operation mapping for every Python Unified Brain function and complete deterministic governance fixtures for all risk/approval/dependency combinations.

### WP3 — encrypted backup, journal recovery, and conflicts
- Added a portable AES-256-GCM backup envelope using PBKDF2-HMAC-SHA256 (210,000 iterations), random salt/nonce, authenticated format metadata, canonical JSON validation, content digest checks, and bounded payload sizes. Passphrase buffers are cleared after use.
- Added verified contiguous journal-prefix recovery and a conflict resolver that never overwrites different local knowledge; conflicting imports are classified for quarantine.
- **Still open:** wire snapshot export/import to CoreStore, persist quarantined conflict payloads, reconcile tombstone/cursor divergence, and run end-to-end restore/recovery tests on Android. The codec alone is not represented as a completed backup/restore workflow.

### WP4 — authorized patch and validation pipeline
- Added an app-private workspace patch pipeline requiring an exact Owner-granted path, expected source digest, an approval reference, and both registered `compiler` and `tests` validators before atomic replacement. A digest-guarded rollback file is retained.
- Sensitive paths, CI/workflow, signing, keystore, certificate, release and production paths are denied.
- **Still open:** implement trusted compiler/test adapters, connect the pipeline to the engineering task lifecycle and evidence ledger, and prove restart-safe patch/regression persistence. No arbitrary shell execution is added.

### WP5 — device inventory and operational evidence
- Added authenticated owner-scoped `GET /v1/installations`, returning at most 8 active plus 8 recent revoked installation records, without token hashes or bearer credentials.
- Added Android `/memory-devices` command and strict response validation. The per-device request signer now uses the configured installation override consistently.
- Added a Worker integration test for owner isolation and credential-hash non-disclosure.
- **Still open:** execute the Worker test suite on this head, run a real Android ↔ deployed Worker E2E, and persist commit/workflow/artifact/test-report evidence in the task ledger. No Worker deployment or production D1 mutation was performed.

### WP6 — learning lifecycle and resource measurement
- Added append-only SQLite `core_learning_reviews` with schema migration 15, evidence fields, explicit Owner approval, and rollback transitions. Candidate review state is exposed through `/learning-status`, `/learning-approve`, and `/learning-rollback`.
- Added local `/resource-status` sampling for heap, PSS, device RAM, low-memory signal, thermal status and process CPU time. Metadata-only samples are persisted with a 1,000-record cap.
- **Still open:** connect a trusted reproducible evaluator to the persisted learning lifecycle, measure load/thermal behavior on Vivo Y16, and integrate a validated offline ASR model/engine. No ASR model is bundled or claimed operational.

### Non-overlap and safety boundaries
- CoreStore remains the sole Android task/knowledge/learning persistence owner; resource and learning-review tables are additive, with separate responsibilities.
- Memory backup/restore codec and journal recovery do not mutate CoreStore yet; patch staging does not write to the GitHub repository.
- The Worker inventory route is source/test only until a separately authorized deployment. No production Worker/D1, secrets, signing identity, CI privilege, deployment, paid infrastructure, or destructive action was changed.
- Phase 7 remains IN_PROGRESS. PR #232 remains Draft/unmerged; `main` remains unchanged. No consolidated APK build or Vivo Y16 acceptance has been performed for this continuation.
