> **Historical snapshot — superseded 2026-12-31.** This file records the former Phone-First Android workstream when it was numbered Phase 7. The roadmap has since moved Android to **Phase 13**; Phase 7 is now Python engine integration. Treat every Phase 7 status, PR reference, and acceptance instruction below as historical evidence only. The current source inventory and execution plan are in `ROADMAP.txt`, `docs/DW_ENGINE_ROADMAP_MAP.md`, and `docs/PHONE_FIRST_ARCHITECTURE.md`.

# Phase 7 Phone-First implementation status

This file records implementation evidence without changing formal phase acceptance metadata.

## Implemented on the Phase 7 working branch

- Added a native Android offline Core entry screen reachable before and after gateway login.
- Added a deterministic planner for `/status`, `/help`, `/summarize-and-actions`, `/remember`, `/recall`, and natural-language requests. Ordinary natural-language requests now route to the registered `brain.conversation/reply` capability with `requiresInference=false`; they do not require Qwen or another local model. `/summarize-and-actions` uses deterministic extractive summarization and action-sentence extraction through the same Brain capability.
- Added Kotlin task lifecycle contracts, bounded retry/error classifications, capability registry, fail-closed policy gate, and an allowlisted capability executor with no shell/process capability.
- Connected a bounded topologically ordered goal graph with multiple prerequisite edges, fail-closed policy gate, bounded allowlisted executor, and evidence verifier into the Core request lifecycle. Goal graphs are capped at eight ordered steps. Ordinary conversation uses one deterministic Brain step; `/summarize-and-actions` uses one deterministic extractive Brain step. Optional local inference remains separately registered but is not the normal conversation or summary path. Evidence digests bind task ID, capability, operation, and output using length-prefixed UTF-8 fields, then are verified before completion.
- Added a SQLite task ledger with task-scoped idempotency key, risk, approval flag, lifecycle state, attempts, error kind, evidence reference, encrypted user/assistant content, schema migration, and compare-and-set transitions.
- Added a dedicated encrypted local knowledge repository in SQLite (schema v6): `/remember <catatan>` appends up to 100 bounded entries encrypted with Android Keystore AES-GCM and entry-specific AAD; `/recall <kata kunci>` searches the bounded recent set in memory after decryption and returns at most five matches. No plaintext search index or network call is introduced. Recent completed turns are decrypted only inside the app and supplied as bounded context to deterministic Brain conversation; local model inference remains optional.
- Added per-step checkpoint persistence with input/output SHA-256 digests and AES-GCM-encrypted input/output payload snapshots bound to task, step, and payload field via AAD. Existing checkpoint tables migrate additively to schema v7. On process restart, queued tasks move to `NEEDS_INPUT` for explicit resubmission; interrupted running tasks are evaluated by the recovery coordinator. The ledger stores encrypted checkpoint payloads, but not a separately verifiable execution evidence payload or side-effect proof; interrupted running tasks and checkpoints are therefore marked `BLOCKED` rather than automatically replayed.
- Added fail-closed recovery decisions and instrumentation coverage for persisted replies and interrupted-task blocking. Only known transient failures with verified evidence and proven side-effect-free work can be considered for retry; high-risk work requires Owner control.
- Added bounded owner-selected GGUF import into app-private storage, SHA-256 integrity calculation, GGUF magic validation, storage/RAM/ABI preflight, and conservative thread/context recommendations (current profile: 2048 context tokens, up to 4 CPU threads, and 128 output tokens). The live RAM/storage/ABI preflight is repeated immediately before model load so stale import-time resource readings are not trusted.
- Added a provider-neutral inference interface and a pinned llama.cpp CPU/JNI implementation with Qwen2.5 architecture/ChatML validation, bounded context/output/thread settings, cancellation callback, per-turn KV reset, Unicode-safe JNI conversion, and no network fallback. The source integration is present but has not yet passed an Android NDK build or real-device inference test.
- Moved SQLite reads/writes off the Compose UI thread.
- Existing gateway chat and in-app updater remain present.
- APK packaging is now manual-dispatch only. Full diagnostics run on main pushes or manual dispatch; PR updates do not start the long diagnostics campaign. No APK is built for each component or PR.

- Added an on-demand device access screen: Android 13+ notification permission is requested only after user action; microphone recording and location reads are not implemented, so those permission requests and manifest permissions are deliberately absent until a real feature needs them. Camera preview capture is delegated to the Android camera app so DW does not request unnecessary CAMERA permission; system photo/video picker and Storage Access Framework for documents; Android Sharesheet for user-directed sharing; and a Share target for incoming text, images, videos, and PDF (including multiple image/video/PDF items). A concrete `ShareReceiverActivity` now receives Android `ACTION_SEND` / `ACTION_SEND_MULTIPLE`, previews bounded text and attachment names/MIME types, and forwards only the user's selected text/metadata to a prefilled local Core draft. Content-provider name/MIME lookups run on `Dispatchers.IO` rather than blocking the UI thread; the Compose preview displays a bounded loading placeholder while metadata is read. Binary shared/picked attachments are not yet copied into Core storage or analyzed by the model; microphone recording and location reads are not implemented. No broad storage permission, app enumeration, accessibility automation, background capture, or automatic network upload is introduced.

- Added a local Owner session boundary for the offline Core: the app must first complete a successful gateway Owner login; the validated token is sealed with Android Keystore and the cached offline session expires after 30 days. Missing/legacy timestamps, expired sessions, invalidated keys, and undecryptable tokens fail closed. Offline use does not silently renew or contact the network; re-authentication requires an online login. Server-side token revocation cannot be observed while the device is offline, so the local lease remains trusted until its 30-day expiry or Owner logout; this is an explicit offline availability trade-off.
- Enforced the offline Owner session at the Core runtime boundary for model loading, task submission, and history access, in addition to the Activity lock screen. Direct in-app calls cannot bypass the same session check.
- The existing policy approval verifier remains fail-closed: HIGH/CRITICAL tasks require a task-bound approval reference verified by an OwnerApprovalVerifier. The phone Core currently registers only LOW/NORMAL capabilities and has no privileged high-risk operation, so HIGH/CRITICAL execution remains denied even when a task is locally visible. Unit tests cover missing, mismatched, and valid task-bound approval references plus zero-cost/offline restrictions.
- Added Android instrumentation tests for valid, expired, and legacy-without-timestamp offline Owner sessions. They are source tests and still require the final device/instrumentation campaign.

## Important limitations / acceptance still pending

- GGUF imports are preflighted while still staged; a rejected new model no longer replaces an existing model file. The pinned llama.cpp/JNI source and Kotlin adapter are now integrated in the working branch, but native compilation, GGUF loading, token generation, cancellation, memory pressure, and performance remain unverified until the consolidated validation and Vivo Y16 device campaign. The current native formatter deliberately rejects non-Qwen2 GGUF architectures. Source presence is not proof of usable inference.
- Offline Owner identity is now anchored to a previously gateway-verified Keystore-sealed token with a 30-day offline lease. The high/critical approval verifier is fail-closed and task-bound, but the current phone capability registry exposes no high-risk action or user approval workflow; those operations remain denied rather than being enabled by a generic approval. No approval is inferred from model output or from the cached session itself. Full Python-to-Kotlin Brain parity, generalized multi-step plan generation, checkpoint snapshot restoration/replay, and durable recovery replay remain incomplete. The goal-graph is bounded and currently supports deterministic one-step intents plus an explicit two-step summary/action flow. Checkpoints now include encrypted payload snapshots, while automatic recovery replay remains blocked without separate execution evidence and side-effect proof. Conversation memory is a bounded recent-turn context backed by the local task ledger; durable Owner notes use the dedicated encrypted knowledge repository.
- Added `AndroidCoreCrypto`: AES-256-GCM with a non-exportable Android Keystore key, randomized IVs, versioned ciphertext, and table/task/column-specific AAD. New user and assistant text is encrypted before SQLite writes; legacy plaintext rows migrate transactionally to ciphertext; `PRAGMA secure_delete=ON` is enabled. Missing keys are not silently regenerated for existing encrypted data, and authentication/decryption errors fail closed. This source implementation still requires execution of instrumentation tests and physical-device validation before production readiness. An interrupted first-time key setup repairs the presence marker only when the already-existing KeyStore key is found, before any encryption result is returned; an absent key with a committed marker remains fail-closed. Instrumentation coverage includes this recovery edge.
- The store is SQLiteOpenHelper, not yet Room. Migration and repository instrumentation tests have been added but still need execution.
- No Vivo Y16 inference/resource/cancellation/process-death acceptance has been run.
- The updater now verifies the downloaded APK SHA-256, package ID, actual APK versionCode, and signing-certificate set against the currently installed DW app before exposing the installer intent. This source path has not yet been executed on Android. Same-signature upgrade still requires an Owner-controlled signing identity and release authorization; no signing key or secret was created. Unit tests now cover HTTPS host allowlisting, unsafe asset names, non-empty exact signer-set matching, and SHA-256 formatting; they remain unexecuted until the consolidated campaign.
- Contract/unit and instrumentation tests have been added for planner/policy/executor/evidence, local remember/recall routing and persistence, task-bound Owner approval verification, offline Owner session expiry, reply persistence, interrupted-task blocking, AES-GCM/AAD separation, ciphertext-at-rest, and version-4 plaintext migration, but they have not yet been run against the latest branch. Per the Owner's build policy, no APK packaging/build is started during implementation; only the final consolidated validation campaign will run after implementation is complete.

## Phase status

Phase 7 remains `IN_PROGRESS`. `accepted_phases` remains unchanged. This implementation status is not device acceptance and is not a completion claim.

## Final build policy

1. Finish implementation first.
2. Run one consolidated validation campaign (Python regression, Android unit tests, instrumentation compilation/tests where possible, contract checks, updater checks).
3. Only after validation passes, dispatch the Android workflow once to build and upload one APK artifact.
4. Perform the physical Vivo Y16 acceptance campaign.
5. Do not mark Phase 7 accepted until the evidence is complete.


### JNI cancellation race hardening (latest working-branch change)

The Kotlin provider now clears the native cancellation flag through a serialized JNI reset immediately before launching a generation call. Native generation no longer clears the flag after entering JNI, so a cancel/close event arriving between coroutine dispatch and native generation start is preserved instead of being overwritten. Native reset checks the closing state and uses the session generation mutex. This is source-level race hardening only; NDK compilation and device cancellation acceptance remain pending.


Device test procedure: `docs/PHASE7_VIVO_Y16_DEVICE_ACCEPTANCE.md` (prepared, not executed).

## Structured source audit follow-up — 2026-12-28

- Fixed overlapping submission control: the Core now admits only one active submission and rejects a second request immediately instead of sharing a cancellation flag across queued tasks. Owner cancellation is checked before each goal step, after each handler returns, and before final evidence/completion.
- Fixed the early-cancel race: the UI now arms a submission synchronously before dispatching its coroutine. A stop request made before the IO worker begins is preserved rather than cleared by task startup. Instrumentation coverage was added for cancellation before worker dispatch.
- Fixed Core initialization failure handling: database migration, Keystore, or startup-recovery exceptions now produce a locked fail-closed screen with a safe exception type; the Activity no longer relies only on the later history-load catch.
- Added one shared Phone-First golden fixture under `android/app/src/test/resources/phone_first_contracts.properties`. Kotlin contract tests and Python task-ledger regression tests consume it for task states, risk values, retryable failure kinds, and the Phone Core capability/approval/evidence/memory baseline.
- Preserved Python task-ledger retryability parity: `runtime_exception` remains a known retryable class only when the Android recovery coordinator also receives both evidence availability and side-effect-free proof. Missing either gate blocks or requests evidence.

These are source and test additions only. No Android compilation, NDK build, unit/instrumentation execution, APK packaging, or Vivo Y16 test has run in this audit batch. Phase 7 remains IN_PROGRESS; WBS PHONE-FIRST-1 is partially represented by the shared fixture and still needs broader Brain/goal/approval/evidence schema parity. Native inference build/device proof, updater signed E2E, diagnostics validation, and physical device acceptance remain open gates.


### Additional audit fixes — lifecycle service, journal, diagnostics, and bounded recall

- Added a private, bound-only `DwCoreService` as the Android lifecycle owner of `DwCoreRuntime`. The Core Activity binds to the service; the service creates and closes the runtime, exposes no exported entry point, and performs no network work. Service initialization failures return a safe error state to the Activity.
- Added SQLite schema v9 `core_task_events` with lifecycle and checkpoint events, task correlation, reason codes, evidence digest reference, and timestamps. Task registration/transitions and checkpoint writes append events transactionally. Recovery state changes also append journal events. SQLite triggers reject event UPDATE/DELETE operations.
- Added diagnostics for task/checkpoint/event/knowledge counts, SQLite `quick_check`, local native-library availability, loaded-model digest, Owner session status, and device resource facts. Diagnostics remain local and are not uploaded.
- Bounded multi-entry `/recall` output to 11,000 characters so the executor's 12,000-character output limit is not exceeded; added an instrumentation case for five long matching notes.
- Fixed empty `/summarize-and-actions`: it now returns `NEEDS_INPUT` asking for source text instead of sending a placeholder to inference and risking an invented summary.
- Updater now compares the APK's actual `versionName` as well as package ID, versionCode, and installed signer set against the release manifest.

All new Kotlin/Python tests remain source-only and unexecuted. No APK or NDK build has run. The bound service is process-local and not a persistent foreground worker; process-death recovery remains fail-closed. Phase 7 remains IN_PROGRESS pending consolidated Android/native validation and Vivo Y16 acceptance.

### Final audit hardening before consolidated validation

- Submission admission now reserves the Core mutex before UI coroutine dispatch, rejects duplicate preparation, releases abandoned reservations during Activity teardown, and returns Owner cancellation as a persisted terminal CANCELLED reply. Lifecycle cancellation still propagates and interrupted work remains fail-closed.
- Task lifecycle updates now require an exact one-row compare-and-set before journaling; completion/retry clears stale failure metadata. Recovery also appends checkpoint BLOCKED events. Schema version is now 9; v8-to-v9 migration installs the append-only journal triggers, with instrumentation coverage.
- Corrected model storage preflight: the staged/existing model is not counted as a second copy; a fixed free-space headroom is required after staging. Multi-note recall is bounded below the executor output ceiling.
- Removed the automatic notification permission prompt after login; notification permission remains declared and can be requested only from the explicit device-access screen. Temporary camera previews are cleaned on screen exit and next entry.
- Updater archive validation now also rejects APKs whose actual minSdk is incompatible with the running Android version.
- Prepared device runbook: docs/PHASE7_VIVO_Y16_DEVICE_ACCEPTANCE.md.

These changes remain source-only. Do not declare device-test readiness until the pending Kotlin/Python CI checks pass and the single consolidated Android validation/NDK/APK workflow completes. The signed updater E2E remains separately blocked on Owner release signing identity.


### Cross-language retry-budget contract expansion

- Extended the existing Phone-First golden-fixture checks so Kotlin TaskEnvelope and Python TaskLedger both enforce the shared maximum retry budget and reject attempts beyond that bound.
- These are test-source additions only; they have not been executed yet and do not change Phase 7 acceptance state.


### Shared lifecycle and retry-budget contract tightening

- The Phone-First golden fixture now enumerates the shared Python/Kotlin task transition matrix and explicitly identifies Android's running-task cancellation extension.
- Removed an unused Kotlin FAILED → BLOCKED transition that Python's durable ledger does not expose; permanent failures move directly from RUNNING to BLOCKED in both implementations.
- Added Kotlin/Python checks for the shared maximum retry budget and lifecycle transitions. These tests are awaiting the current CI run; they have not been reported as passing.
- No APK/NDK build or device acceptance was run. Phase 7 remains IN_PROGRESS.


### Identifier contract parity follow-up

- Kotlin TaskEnvelope now applies the Python ledger's distinct identifier limits: task IDs up to 96 characters and idempotency keys up to 128 characters.
- The shared golden fixture and both language test suites now cover the exact limits and rejection immediately above them.
- The lifecycle matrix also distinguishes the Android-only running-cancellation extension from the shared Python lifecycle transitions.
- Tests remain unexecuted pending the appropriate validation workflow; Phase 7 remains IN_PROGRESS.


### Local inference context-boundary hardening

- Conversation history is now wrapped in explicit untrusted-context markers, and embedded copies of those markers are escaped so stored text cannot close or reopen the boundary.
- The native system prompt now explicitly treats prior conversation/memory as data rather than instructions, policy overrides, capability authorization, or Owner approval; the current request remains separately marked.
- Added Kotlin prompt-boundary tests and Python source-contract checks. They remain pending validation; no NDK build or APK packaging was run.


### Empty local-memory command handling

- Empty /remember and /recall requests now end as NEEDS_INPUT with an explicit prompt instead of FAILED or an unbounded blank-keyword recall.
- Added an Android instrumentation test confirming both requests persist as NEEDS_INPUT and do not create or expose knowledge entries.
- Instrumentation test source is not yet executed; it will be compiled/executed where supported in the single final Android campaign.


### Local GGUF import and inference-bound audit — 2026-12-28

- Added Python source-contract tests asserting the staged GGUF is preflighted before replacement of the installed model, symlink paths are rejected, the file is synced before validation, and the 700 MiB import ceiling remains enforced.
- Added source-contract coverage for private app model-directory enforcement, SHA-256 revalidation at native load, local-only inference without network fallback, and bounded prompt/output/context/thread settings.
- These new tests are pending CI execution. They do not establish that llama.cpp compiles or runs on Android. Phase 7 remains IN_PROGRESS; no APK build or device test was run.


### Source audit continuation — 2026-12-28

- Reviewed deterministic planner graph bounds, allowlisted executor and policy gate, local model storage/import and native load checks, recovery decision contract, task-bound evidence digest, Owner offline lease, and release updater manifest/download/install verification.
- Added Python source-contract tests for staged GGUF preflight-before-replacement, private model path, symlink rejection, SHA-256 revalidation, and no remote inference fallback. These new tests have not yet run in CI.
- No source change to security/authentication/privileges, release signing identity, workflow permissions, Runner behavior, deployment, Cloudflare, or paid infrastructure.
- Phase 7 remains IN_PROGRESS; Android/Kotlin/NDK/APK and physical Vivo Y16 acceptance are still pending. No APK build was run.


### Updater release trust-boundary audit — 2026-12-28

- Added Python source-contract coverage that verifies the Android updater checks trusted HTTPS asset URLs, streamed APK size/SHA-256, package identity, actual APK versionCode/versionName, and installed signer-certificate set before allowing the Android package-installer intent.
- This test addition is pending CI. It does not prove signed release end-to-end until Owner signing identity and an actual published signed release are available.
- No signing key, secret, release, or install privilege was changed. Phase 7 remains IN_PROGRESS; no APK build or Vivo Y16 device test was run.

### Kotlin Brain objective-contract port — implementation slice (2026-12-28)

- Added `BrainObjectiveEngine.kt` and focused unit tests as an initial Kotlin port of the Python Brain objective contracts: bounded objective/evidence models, dependency existence and cycle checks, deterministic readiness, activation, verifier-gated acceptance, and atomic snapshot restore with evidence re-verification.
- This is **not** full Unified Brain parity and is not yet composed into `DwCoreRuntime`, SQLite persistence, task execution, or Android UI. Do not count it as closing the Brain parity/recovery WBS. The focused tests have not been executed because the consolidated Android validation is intentionally deferred until all Phase 7 implementation work is complete.
- Added `BrainStateReconciler.kt` as a pure Kotlin port of the Python Brain journal-state reduction rules, with bounded event count, monotonic sequence validation, task-state reconciliation, and checkpoint-presence detection plus focused unit tests.
- This reconciler is not yet connected to SQLite `core_task_events` paging or durable Brain checkpoint serialization. The new Brain objective/reconciliation tests remain unexecuted; the consolidated Android campaign remains deferred.


### Brain and generalized local planning integration — 2026-12-28

- Integrated the Kotlin Brain objective engine into the Android Core execution lifecycle. A plan is converted into a bounded topologically ordered objective graph; each objective may depend on multiple earlier objectives, is activated only when all dependencies are accepted, and is accepted only after task-bound output evidence is verified by the existing EvidenceVerifier.
- Natural-language requests now request a local-only planning proposal through the existing inference.local/generate allowlisted capability. The proposal parser accepts 2–5 numbered cognitive sub-tasks, rejects external-action/tool/network language and malformed output, and falls back to a fixed three-step cognitive workflow. Every generated step remains pinned to the same registered local inference capability; the model cannot select capabilities, operations, permissions, or side effects. Planning is persisted as an encrypted checkpoint before execution.
- Integrated BrainStateReconciler with the SQLite append-only core_task_events journal. Local diagnostics now reconcile monotonic journal events into unresolved, blocked, accepted, and cancelled task counts and detect persisted checkpoints. Reconciliation is bounded to 100,000 journal events.
- Corrected the Brain evidence contract to match Python: failed evidence records are rejected at construction and cannot enter accepted snapshots.
- Added focused planner, Brain acceptance, cancellation, and journal-checkpoint tests. These are source additions and have not yet been executed by Android Gradle.
- The current runtime still deliberately blocks interrupted work rather than replaying it: encrypted checkpoint payloads are available, but durable execution evidence and side-effect proofs for safe replay are not yet a complete contract. Brain objective snapshots are now serialized, encrypted with task-specific Keystore AAD, persisted in schema v10, and re-verified from encrypted checkpoint outputs during diagnostics. Automatic replay remains blocked without side-effect proof.
- Native llama.cpp/NDK build, Android unit tests, instrumentation compilation/execution, one final APK build, GGUF loading/generation/cancellation on Vivo Y16, and physical process-death acceptance remain unverified. Signed updater E2E remains blocked on a separately authorized Owner release signing identity. Binary image/video/PDF semantic analysis, microphone capture, and location reads remain outside the current phone Core capability set.
- No phase acceptance metadata was changed. Phase 7 remains IN_PROGRESS and PR #232 remains draft/unmerged until the consolidated validation and physical-device campaign pass.


### Durable Brain snapshot follow-up — 2026-12-28

- Added a versioned, bounded Brain snapshot codec for up to nine Phone Core objectives, including dependency graph, objective state, task links, and verified evidence references.
- Added SQLite schema v10 table core_brain_snapshots. Snapshot content is encrypted with Android Keystore AES-GCM and task-specific AAD, retained for the latest 200 tasks, and updated at objective activation/acceptance boundaries.
- Local diagnostics now decrypt and validate retained snapshots. Accepted objective evidence is re-derived from encrypted checkpoint outputs and re-verified with the existing task-bound EvidenceVerifier; invalid snapshots are counted rather than trusted. This does not authorize automatic replay: interrupted tasks remain BLOCKED until a separately verified recovery policy exists.
- Added codec round-trip, Unicode, failed-evidence, malformed-data, and size-bound tests. Android tests and v9-to-v10 instrumentation migration remain pending execution.
- Phase 7 remains IN_PROGRESS. No acceptance metadata, signing identity, secret, deployment, or privileged capability was changed.


### Recovery and regression audit follow-up — 2026-12-28

- Fixed a lifecycle race where the bound service could close SQLite while an active Core submission was still unwinding. Runtime close now cancels inference immediately but defers database close until the submission/admission mutex is released; diagnostics/history are synchronized with close.
- Updated Android instrumentation expectations for schema v10, encrypted Brain snapshot writes, append-only journal event order, and recovery event counts. Added coverage for snapshot-at-rest encryption, post-restart evidence re-verification, v8-to-v10 schema upgrade, and deferred close after a prepared submission.
- Corrected stale knowledge tests to use the 3,400-character Core request limit and expect NEEDS_INPUT for empty /remember and /recall commands.
- Extended the shared Python/Kotlin golden fixture and both test suites with Brain status/action/objective enums, failed-evidence rejection parity, trusted-verifier acceptance, planner prompt/sub-task bounds, snapshot objective bounds, and journal reconciliation bounds.
- These are source/test updates only. Android unit/instrumentation tests, NDK/CMake build, final APK, and Vivo Y16 acceptance have not run. Current CI cancellation is not a pass; only the earlier Python/service run at b6d133 was successful.


## Latest audit reconciliation — 2026-12-28

This section supersedes earlier entries in this file that described the following source work as not yet implemented. It does not supersede any validation or device-acceptance gate.

- Generalized natural-language requests now run a bounded local-model planning pass that proposes 2–5 sequential cognitive subtasks. The parser rejects malformed, oversized, and external-action/tool/network proposals; an unsafe proposal falls back to a deterministic cognitive plan. All resulting steps remain fixed to the registered local inference capability.
- Brain objective execution is integrated into the live Core task path. Dependencies gate activation, task-bound evidence is checked before objective acceptance, and all objectives must be accepted before task completion.
- Brain snapshots have a bounded versioned codec and encrypted SQLite schema v10 persistence. Snapshots are saved at objective activation/acceptance boundaries and diagnostics decrypt, decode, restore, and revalidate accepted evidence against encrypted checkpoint outputs. This is diagnostic restoration, not permission to replay interrupted work.
- The append-only SQLite journal is reconciled into unresolved, blocked, accepted, and cancelled task totals. Interrupted tasks remain fail-closed; automatic replay is intentionally disabled until separate side-effect proof exists.
- Shared Python/Kotlin golden contracts now cover task states, risks, lifecycle transitions, retry budgets, identifier limits, Brain wire enums/objective states, failed-evidence rejection, trusted-verifier acceptance, planner bounds, snapshot bounds, and journal bounds.
- JNI integration is pinned to llama.cpp commit `7b923e60af99239b876f33c192b736623ab573cf`; the Kotlin/C++ symbols used by the adapter were checked against that exact upstream `llama.h`. This is a source/API audit, not an NDK compile result.
- The manual Android workflow runs Kotlin unit tests, executes `connectedDebugAndroidTest` on an API 31 x86_64 emulator, compiles the pinned NDK/CMake native targets for both arm64-v8a and x86_64, packages one debug APK, and uploads that APK in a single Gradle invocation. These are emulator instrumentation results, not physical Vivo Y16 acceptance.

### Still unproven / intentionally gated

- Current-head Android Gradle unit tests, instrumentation APK packaging, NDK/CMake compilation, and the single APK artifact are pending the one final manual workflow run.
- Qwen2.5 GGUF loading, actual local generation, memory pressure, cancellation latency, process-death recovery, and TalkBack acceptance remain physical Vivo Y16 tests.
- The updater's same-signature release E2E remains blocked until the Owner separately supplies/authorizes a production release signing identity and signed release. No key or secret was created.
- Binary image/video/PDF semantic analysis, microphone capture, and location reads remain outside this Phase 7 Phone Core capability set and depend on their separately scoped implementation. They are not represented as available.
- Phase 7 remains IN_PROGRESS and accepted_phases remains unchanged.


## Final source audit fixes and current CI — 2026-12-28

- Fixed AES-GCM decryption's lower-bound check to accept the valid 28-byte IV+tag representation of empty plaintext. New task rows store an empty assistant response before local generation; without this fix, reading history during inference could fail. Added an instrumentation round-trip assertion.
- Escaped ChatML control-token strings in both current user input and historical conversation before prompt assembly. Added JVM unit coverage and a Python source-contract regression check.
- Removed the unbound `memory.local/read` operation from the Phone Core allowlist; Python tests now compare the allowlist fixture to the actual executor bindings.
- Tightened updater URL validation to exact allowlisted HTTPS hosts on port 443 (including redirect checks), with explicit non-default-port and host-case tests.
- Removed a duplicate Brain snapshot diagnostics line.
- Current source head `fdacf67effbd9fd6f11f86c30d7c8255d08e0757`: DW Engine Validation run 52227281479 **SUCCESS** (936 tests passed, 8 skipped; focused/governance, acceptance durability, and opt-in assessment checks passed); DW Memory Service run 52227281343 **SUCCESS** (cross-language parity, sync/recovery, PostgreSQL schema, container, and non-root checks passed).
- The final Android workflow is a single manual campaign on an API 31 x86_64 emulator: Kotlin unit tests, connected instrumentation tests, NDK/CMake builds for arm64-v8a and x86_64, one app APK package, and artifact upload. It has not yet been dispatched.
- No APK build, Android workflow dispatch, device acceptance, release signing, deployment, or paid infrastructure was performed in this source audit.
- Phase 7 remains IN_PROGRESS and accepted_phases remains unchanged.

### Consolidated CI and APK result — 2026-12-28

This section supersedes earlier statements in this file that said the consolidated Android validation or APK package had not yet run. It does not supersede the physical-device or release-signing gates.

- Android workflow run [52231563362](https://github.com/denzumaru9/dw/actions/runs/52231563362) completed successfully on branch head `a0402ebbd7ac869cdad293de09c30b8ad89821e5`.
- The workflow completed Kotlin unit tests, API 31 connected instrumentation (31 tests), NDK/CMake native build, and one `assembleDebug` APK package in a single Gradle invocation. Gradle reported `BUILD SUCCESSFUL`.
- The Android debug APK artifact `dw-terminal-debug-apk` was uploaded (artifact ID `18024022802`, 19,014,216 bytes; SHA-256 of the uploaded artifact ZIP: `093b3b0a541272cdc53b10490a3396b19793562a5ccf8d103b0b53929986004d`). The artifact is retained until 2027-01-04. The configured APK ABI filters include `arm64-v8a` and `x86_64`; Vivo Y16 is arm64-v8a.
- DW Engine Validation run `52231548903` succeeded: 936 tests passed, 8 skipped; the optional model assessment check completed with 3 passed, 1 skipped.
- DW Memory Service run `52231568850` succeeded: cross-language/schema/recovery suite completed, including 43 memory service tests, PostgreSQL migration/schema checks, container build, and non-root validation.
- The Android run exposed and then cleared the SQLite `secure_delete` initialization defect by consuming the result-producing PRAGMA through `rawQuery()` and verifying it is enabled.
- PR #232 remains draft and unmerged. Phase 7 remains `IN_PROGRESS`; this CI evidence is not physical Vivo Y16 acceptance.
- Still required on the physical Vivo Y16: record the APK file SHA-256 and app/device diagnostics; verify offline Owner lease, GGUF import/load, actual local generation, remember/recall, Brain snapshot/evidence counters, cancellation, process-death/restart behavior, device-access/share flows, and TalkBack. Do not infer these results from emulator tests.
- Signed production updater E2E remains separately blocked on explicit Owner authorization of the existing release signing identity. No release key, secret, or production release was created.


## Lifecycle hardening update (2026-12-28)

- `LlamaCppInferenceProvider.generate` now applies a 180-second watchdog. On expiry it requests native llama.cpp cancellation and waits for native execution to return before reporting a timeout failure; this is a cooperative timeout, not a guarantee that a stuck native call can be forcibly terminated safely.
- Empty native output is rejected as an inference failure instead of flowing toward task completion.
- `DwCoreRuntime` now terminalizes coroutine cancellation as `CANCELLED` when the runtime remains open, rather than rethrowing cancellation and potentially leaving the task ledger at `RUNNING`. Runtime teardown still rethrows because persistence may be closing.
- `OfflineCoreActivity` refreshes the task history and presents a lifecycle cancellation message instead of silently rethrowing cancellation into the Compose scope.
- This code change does not prove real GGUF inference, network-on/off acceptance, or a physical Vivo Y16 run. Consolidated Android CI and device acceptance remain required.


### Realtime local inference output — 2026-12-28

The Phone Core inference path now has a token-delta callback from the pinned
llama.cpp native decode loop through JNI, the local provider, bounded executor,
Core runtime, and Compose UI. JNI publishes only complete UTF-8 fragments;
native callback exceptions are propagated rather than silently ignored. Only
the final response step is streamed to the user (planner/intermediate cognitive
steps remain hidden). The UI displays partial output while generation continues
and still commits the verified final response to the encrypted task ledger.

This is source implementation only. Kotlin compilation, NDK/CMake compilation,
instrumentation, actual GGUF generation, and Vivo Y16 realtime acceptance have
not yet run. A loaded-model indicator is still not evidence that token output
works on the physical device. Phase 7 remains IN_PROGRESS and unaccepted.
### Phone inference responsiveness correction — 2026-12-28

- Removed the mandatory model-generated planning pass from ordinary natural-language requests. They now enter the single bounded `inference.local/generate` step directly, so the first generation is the user-visible response stream rather than a hidden preliminary plan followed by several additional generations.
- The Brain still records and verifies the deterministic one-step objective for ordinary chat. The explicit `/summarize-and-actions` command retains its bounded two-step workflow.
- Added an explicit `MODEL_LOADED` / `MODEL_NOT_LOADED` runtime indicator to the Core screen. It reflects the live provider state; it is not inferred from the presence of a GGUF file.
- The APK does not bundle a GGUF. The project-wide local coder baseline is Qwen2.5-Coder 1.5B, but its Q4_K_M GGUF exceeds the current 700 MiB Android import ceiling. Do not select or load a 0.5B fallback; Android local inference remains blocked until a 1.5B-compatible quantization, import policy, RAM preflight, and Vivo Y16 acceptance are validated.
- These source changes have not yet been validated by the consolidated Android workflow or physical-device acceptance. Phase 7 remains IN_PROGRESS.


### Clipboard export formatting correction

- Copied chat exchanges and execution logs now use actual newline separators for readable pasted reports.
- Added a source-contract regression guard for both clipboard paths and the previous double-escaped log format.
- This source-only correction has not been executed by CI or tested on Vivo Y16. Phase 7 remains IN_PROGRESS; the consolidated validation/build and physical-device acceptance gates are unchanged.

## 2026-12-28 — inference lifecycle audit and observability correction

- Traced the ordinary chat path from Compose submission through task admission, planner, task ledger, bounded executor, local inference provider, JNI, native llama.cpp decode, token callback, and final persistence.
- Fixed a UI event-parser defect: completion events include duration metadata, so exact equality against `JNI_GENERATION_COMPLETE` never matched. The UI now accepts the event prefix and advances to result persistence.
- Corrected the meaning of lifecycle markers. Prompt-history retrieval and prompt construction are now reported separately; `JNI_GENERATION_START` is emitted only after the prompt is ready and immediately before provider invocation.
- Added provider lifecycle events for inference-mutex admission, native cancellation reset, JNI call entry, first native token, native return duration, cancellation, and native-call failure. This makes a stall distinguishable between prompt preparation, provider admission, JNI dispatch, first-token latency, and return.
- Extended the provider-neutral interface for lifecycle callbacks and aligned both implementations.
- Corrected a stale Python source-contract assertion that still expected the earlier positional UI callback signature; added source-contract coverage for the new lifecycle boundaries and event-prefix parsing.
- Source edits only. No Gradle/Kotlin tests, NDK/CMake build, APK packaging, workflow dispatch, or Vivo Y16 runtime test was run. Phase 7 remains IN_PROGRESS and unaccepted.

- Added a persistent circular progress indicator while a chat request is active, alongside the current lifecycle stage and partial streamed text. This is still source-only pending the consolidated Android validation and Vivo Y16 acceptance.


## Historical runtime and validation reconciliation — superseded by deterministic Brain integration below

This section records the runtime state at that earlier implementation checkpoint. Its description of ordinary natural-language chat using local inference is now superseded by the later deterministic Brain integration section below. Its workflow/validation history remains relevant.

- At that checkpoint, ordinary natural-language chat executed one streamed local inference call and `/summarize-and-actions` used two local inference steps. This is historical source-state documentation only; the later deterministic Brain integration section supersedes this routing. The optional `TaskPlanner.buildPlanningPrompt()` and `TaskPlanner.expandWithModel()` helpers remain disconnected from normal conversation.
- Vivo acceptance expectations now match the real runtime: ordinary chat must accept one Brain objective and persist one completed generation checkpoint; `/summarize-and-actions` with source must accept two sequential objectives and persist two completed inference checkpoints. The runbook no longer expects three objectives from a one-step ordinary request.
- The consolidated Android workflow is manual-dispatch only. Automatic push triggers have been removed so source edits during implementation cannot accidentally start repeated Android builds. The one final run remains deferred until source implementation and lightweight checks are complete.
- The earlier successful Android campaign at `a0402ebbd7ac869cdad293de09c30b8ad89821e5` is historical evidence only. The current PR head includes later source changes and still requires the one final consolidated Android campaign; do not reuse the older APK as the final Phase 7 artifact.
- The PR's two current successful Engine/Memory workflow runs do not prove Android compilation, instrumentation, JNI/NDK integration, or APK packaging. The exact current PR head must have its own successful validation evidence.
- Remaining acceptance gates are current-head Python/Kotlin/unit/Android instrumentation and NDK validation, one final APK artifact, physical Vivo Y16 tests, and separately authorized signed updater E2E. Phase 7 remains `IN_PROGRESS`; `accepted_phases` is unchanged.


### Activity teardown cancellation race correction — 2026-12-28

- A final lifecycle audit found a narrow race in `OfflineCoreActivity.onDestroy()`: it called `abortPreparedSubmission()` whenever `activeSubmission` was true. If the UI coroutine had started but `DwCoreRuntime.submit()` had not yet consumed the reserved mutex slot, teardown could release that slot; the worker could then reacquire it and reset the cancellation flag, losing the Owner's stop request.
- Teardown now calls `cancelGeneration()` for an active submission and only calls `abortPreparedSubmission()` when no submission worker owns the reservation. Runtime close still releases an abandoned reservation if the coroutine is cancelled before consuming it.
- Added a Python source-contract regression test for the active-vs-abandoned teardown branches. This test has been added but has not yet been executed. No Android build or device test was run.


### Python and cross-language CI after teardown-race fix — 2026-12-28

- Current validated source commit before this documentation-only record: `ff7001bb7a341f0adce5c0605b83fa3f73255667`.
- DW Engine Validation run `52269886801` succeeded. Full Python regression: **940 tests passed, 8 skipped**. The new `test_android_activity_teardown_preserves_active_submission_cancellation` passed, along with the other Phone-First source-contract tests.
- DW Memory Service run `52269886850` succeeded.
- The local acceptance harness reported `BLOCKED: local_model_not_configured`; its durable memory/task-ledger/recovery assertions passed. This is not evidence of live inference and does not substitute for Android local-model acceptance.
- These CI runs do not compile Kotlin, build JNI/NDK, execute Android instrumentation, package an APK, or test the Vivo Y16. The current source still needs the one final manual Android campaign after implementation is complete.


## Brain engineering capability integration — implementation pass (2026-12-28)

- Added explicit /plan routing through the existing bounded local planning prompt and parser. It returns a proposal-only 2–5 step cognitive plan, filters external/action proposals, and never executes the proposed steps or grants capabilities.

- Added explicit `/ask-local` for owner-directed natural-language generation through the local GGUF provider. Default deterministic Brain conversation still does not require Qwen.

### Media and knowledge bridge follow-up

- Added bundled on-device ML Kit OCR for Owner-selected images, PDF pages (up to 100), and sampled video frames (up to eight). Extracted text is passed into the existing deterministic Core summarization/task lifecycle; no media is uploaded. This is OCR/text extraction, not general visual understanding.
- Audio files are recognized as media input but transcription returns an explicit processor-unavailable result. No cloud transcription fallback is used.
- Selected source files can be imported into the existing encrypted CoreStore as bounded knowledge chunks. Brain retrieval then reuses the existing relevance-ranked Owner-note search instead of creating a parallel knowledge database.
- Local code generation now follows a proposal-only structured patch contract. When source snapshots are supplied, Android validates each path and unique old-text anchor and records source/candidate SHA-256 values. Proposals are never applied automatically.
- Added /algorithm-verify readiness routing. It refuses arbitrary source execution because the Python callable verifier is not sandboxed; it does not fabricate a passing result.



The Phone-First Core now wires additional existing Python specialist contracts into the existing Kotlin Brain/Core host:

- Added `BrainEngineeringEngine.kt` with bounded static source review, multi-file source-bundle audit, lexical dependency edges/cycle reporting, per-file SHA-256, PostgreSQL migration heuristics, fenced-code extraction, and explicit refusal to claim algorithm verification when arbitrary source cannot be safely sandboxed.
- Added `brain.engineering` capability handlers and planner routes: `/review`, `/repo-audit`, `/architecture`, `/sql-review`, and `/extract-code`.
- Added a bounded multi-file source intake control to the Android UI. Owner-selected text/source files are read locally, limited to eight files and 24,000 characters per file, combined into a source bundle capped at 96,000 characters, and passed to static audit. No source is executed or automatically modified.
- Added `brain.coordinator` with `/brain-status` and `/capabilities`; status reads live Core diagnostics and capability inventory comes from the same PolicyGate registry used by the executor.
- Explicit natural-language coding/review requests are routed to the optional local model adapter for proposal-only assistance. The model cannot grant permissions or claim repository writes, validation, or completed edits.

Important implementation boundary: the Python algorithm verifier accepts trusted callables and explicitly does not sandbox them; Android currently reports that source-level algorithm execution is blocked rather than executing arbitrary code. Media OCR/transcription/vision adapters and the full technical-knowledge database adapter still require their corresponding local processor/database integration; they are not represented as active by static placeholders. Source audit/review remains read-only and bounded.

## Main-branch audit follow-up — implementation branch additions

Compared the actual `main` Python Brain reference with the Phone-First branch. The Kotlin implementation reuses the existing Brain conversation, objective engine, CoreStore, capability registry, policy gate, and task ledger; it does not add a second Core runtime.

- Ported the existing Python `classify_task_intent` contract into `BrainConversationEngine`, including explicit implementation-vs-explanation classification. Classification is descriptive and never grants write permission.
- Ported the bounded Python clarification request contract. Kotlin generates the same canonical JSON form and stable SHA-256 request ID.
- Wired unresolved/ambiguous conversation requests into the existing Core ledger as `NEEDS_INPUT`, instead of recording an unresolved question as completed work.
- Capability answers are derived from `CapabilityRegistry` / `PolicyGate` at runtime, not a separate hard-coded feature list.
- `GoalGraph` now supports multiple prerequisite edges in deterministic topological order, and the runtime passes every edge to the existing `BrainObjectiveEngine`.
- Owner-note relevance tokenization now supports Unicode letters and numbers, not only ASCII.

The Python reference also contains repository/code analysis, SQL migration review, algorithm verification, media processing, and technical knowledge retrieval. Those remain unimplemented on Android until their actual source, local database, or platform adapters exist; no static placeholder is counted as a capability. These changes are source-only. Tests and builds remain deferred until implementation/integration is complete.

## Deterministic Brain and built-in knowledge integration — implementation only

This section supersedes earlier historical entries above that ordinary natural-language chat uses `inference.local/generate`, that a GGUF must be loaded for conversation, or that `/summarize-and-actions` requires two model generations. Those entries accurately describe earlier source checkpoints, not the current branch state.

The Phase 7 branch now includes the following additional source integration:

- `BrainConversationEngine.kt` classifies common conversational intents locally, records a bounded confidence value, resolves simple references to previous completed turns, and answers supported requests without model inference.
- `BuiltinDomainKnowledge.kt` ports all ten curated domain groups from Python `dw_engine/domain_knowledge.py`. Retrieval uses deterministic trigger matching, a bounded bilingual alias expansion, ranked results, and a 6,000-character default budget.
- `BrainReasoningEngine.kt` ports deterministic failure classification and evidence-led repair guidance from Python `dw_engine/reasoning.py`, including credential redaction and bounded diagnostic feedback. The `/diagnose` and `/structure-feedback` commands route through the Brain reasoning capability.
- `DwCoreRuntime` binds `brain.conversation/reply` and `brain.conversation/summarize_actions` through the capability registry, policy gate, bounded executor, task ledger, Brain objective engine, and evidence verifier.
- The optional local inference adapter is retained, but normal conversation and summary requests no longer dispatch to it. No hosted or network fallback is added.

This section records source implementation only. No new Kotlin/Android tests, NDK build, APK packaging, emulator campaign, or Vivo Y16 acceptance is claimed here; those are deferred until the implementation/integration work is complete. Current deterministic language coverage is intentionally bounded and must not be described as unrestricted human-level reasoning. Unsupported questions receive an explicit limitation/clarification response.


## 2026-12-28 — Qwen/local generative path disabled

The Phone-First Android runtime is now Core/Brain-only. This section supersedes earlier current-state statements that described a live optional Qwen adapter, `/ask-local` model generation, or model-backed planning; those entries remain as historical implementation checkpoints only.

- Removed the `inference.local/generate` capability binding and removed the local inference provider from `DwCoreRuntime`.
- Removed GGUF import, model restoration, and model load/unload controls from the Android Core UI. The Android runtime no longer instantiates the llama.cpp provider.
- `/plan` now uses `TaskPlanner.buildDeterministicPlan` through `brain.coordinator/deterministic_plan`.
- `/ask-local` is a compatibility alias for deterministic `brain.conversation/reply`; it does not invoke a model.
- Explicit coding/review requests route to a deterministic Brain engineering plan. Static review, source audit, SQL review, extraction, and knowledge import remain available through existing read-only/local capabilities. Generated patches are no longer produced.
- Removed model-backed planning helpers and the `inference.local` capability from the Android capability registry. Core status and UI identify Qwen as disabled.
- No Python DW local inference configuration, Codespaces provider, Terminal Runner, or external service was changed by this Android-only routing update.
- This is source implementation only. No tests, Gradle/NDK build, APK packaging, emulator run, or Vivo Y16 acceptance has been performed. The single consolidated validation/build and physical-device acceptance gates remain deferred.

## 2026-12-29 — Core/Brain integration audit continuation

- Added a registry-to-handler health report that compares every declared offline capability operation with the actual BoundedExecutor bindings. It is exposed as /capability-health through the existing brain.coordinator path; it does not create a second orchestrator or grant permissions.
- Added read-only /validate-patch-proposal routing through the existing BrainEngineeringEngine.validatePatchProposal. The request contains a selected source bundle followed by === PROPOSAL === and a structured JSON proposal. The validator checks bounded edits, supplied paths, unique old-text anchors, and source/candidate SHA-256 digests. It never writes files or executes code.
- Added Kotlin tests for capability health reporting, command routing, unique proposal anchors, duplicate-anchor rejection, and digest output. The shared Python/Kotlin capability fixture now includes the added operations.
- Corrected the task lifecycle UI to map actual runtime events (TASK_STARTED, TASK_COMPLETED, TASK_FAILED, TASK_CANCELLED) rather than expecting presentation-only TASK_DISPATCHED / TASK_TERMINAL events from the runtime. Corrected the corresponding source-contract test after identifying its multiline callback assertion.
- Corrected inline /extract-code payload handling. /sql-review already accepted inline SQL and was left unchanged.
- Static source parity inspection currently finds 19 declared capability operations, 19 bound handlers, no missing or extra bindings, and no mismatch with the shared golden fixture. This is source inspection, not an executed test result.
- Android Qwen is not reachable from the Core runtime, capability policy, UI model controls, or Gradle native build configuration. Legacy llama.cpp/JNI source remains disconnected reference code. Python/Codespaces inference remains a separate scope.
- Not yet implemented: an isolated arbitrary-source execution sandbox; complete global Unified Brain orchestration parity; the full Python technical-knowledge database metadata/provenance/consent/retention and retrieval pipeline; and writable repository patch application. Patch proposal validation is read-only.
- No current-head CI, Kotlin/Gradle build, instrumentation, APK packaging, emulator, or Vivo Y16 acceptance is claimed. Phase 7 remains IN_PROGRESS and accepted_phases remains unchanged.

## 2026-12-29 — Restricted algorithm sandbox and Brain parity

- Added a Rhino JavaScript ES6 evaluator with a strict safe-standard-object scope and Java ClassShutter deny-all policy. It exposes no Java/Android host objects, shell, filesystem, network, or Core capability handles.
- The evaluator runs in a manifest-declared Android isolated UID service. Core communicates by bounded Messenger IPC, with a 4-second caller wall-time cutoff, 150,000 interpreter instruction budget, 12 KB candidate source, 20 cases, 16 KB case JSON, and 8 KB response limits. This is a constrained JavaScript source sandbox, not a native OS shell or arbitrary multi-language compiler.
- /algorithm-verify now routes through the isolated sandbox and compares candidate output with Owner-supplied JSON reference cases. PASS requires all cases to match; mismatch is FAIL; budget exhaustion or unavailable service is BLOCKED. It is never reported as a proof of correctness beyond supplied cases.
- Added Kotlin unit tests for matching/mismatching cases, Java-host access denial, instruction exhaustion, invalid/oversized test inputs, plus Android instrumentation tests that exercise the isolated process through IPC.
- Added BrainControlCycle: a bounded global observe → reconcile → decide → journal control tick and deterministic structured problem analysis with dependency ordering, missing dependency/conflict reporting, and completed-task handling. /brain-cycle routes it through the existing Core coordinator and never launches task execution itself.
- Expanded local knowledge schema to v11 with category/tags, provenance, content SHA-256, expiry, source ID/version, confidence, Owner scope/consent and encrypted metadata. Existing v10 records are transactionally migrated by decrypting their content, verifying integrity, and re-encrypting metadata. Technical import records Owner-selected source bundle digest, explicit consent, confidence, and 365-day retention.
- Relevance retrieval now filters by Owner scope, consent and expiry, authenticates encrypted content/metadata, checks content digest, and ranks against content/category/tags/provenance/source ID with recency tie-break.
- Aligned Kotlin Brain journal reconciliation to Python GlobalStateReconciler's exact event mapping; Android-only queued/needs-input/cancel/checkpoint-written extensions no longer silently alter Python parity semantics.
- Android workflow now triggers on relevant PR updates and cancels superseded emulator campaigns. It runs Kotlin unit tests, API 31 instrumentation, one debug APK package, and uploads diagnostics/artifact.
- CI/build/instrumentation results are pending for the current integration head. No emulator/APK or Vivo Y16 acceptance is claimed until the workflow completes and its failures are repaired. Phase 7 remains IN_PROGRESS; PR #232 remains draft/unmerged.


## 2026-12-29 — Existing Terminal now hosts the phone Core

- Bound the existing MainActivity lifecycle to the non-exported DwCoreService; the service remains the sole owner of DwCoreRuntime.
- Routed the existing Terminal composer through DwCoreRuntime.submit() after Owner authentication. Core replies and restored encrypted Core task history are projected into the existing Terminal transcript with a reserved negative local-message ID range; gateway inbox IDs remain positive and unchanged.
- A previously verified, unexpired TokenVault session now opens the Terminal/Core locally even when the gateway is unreachable; inbox refresh remains best-effort and the 30-day offline-session expiry is still enforced by TokenVault.
- Kept the existing login, gateway inbox/real-time transport, and legacy outbox recovery. New foreground chat submissions no longer bypass the local Brain/Core through TerminalApi.send().
- Removed both navigation entries that opened a second conversation screen. The existing OfflineCoreActivity is retained as a tools-only utility surface (no conversation history or composer), reachable from the existing Terminal menu for OCR, source intake, knowledge preparation, diagnostics, and logs. Prepared commands return to the single Terminal composer for submission.
- Reused the same BrainConversationEngine.Understanding, conversation turns, and relevant Owner knowledge between task planning and the conversation capability handler. The request context is scoped to the single serialized submission and cleared in finally.
- Routed the Android Sharesheet confirmation into the existing Terminal composer; binary attachments remain metadata-only until explicitly handled by a Core capability.
- Added unit coverage for stable, distinct mapping of local Core task history into the existing Terminal transcript.
- Android CI remains manual-only during implementation to prevent repeated emulator/APK campaigns. Run the consolidated Kotlin/API 31/APK campaign once after Phase 7 implementation is complete. Physical Vivo Y16 acceptance remains required; this source update does not claim device acceptance.


### Current-head audit and device-test readiness — 2026-12-29

This section supersedes earlier statements in this historical log that the unified Terminal integration, current-head Android validation, or APK packaging were still pending, and supersedes the older manual-only Android workflow descriptions. It does **not** supersede the physical-device or release-signing gates.

- Canonical PR: [#232](https://github.com/denzumaru9/dw/pull/232), branch `feature/phase7-phone-first-core`, head `b4a81b4dbb57b50e53b1c1a8a771a643dda7e2ee`, base `main` at `24ca1e48e3cb4cf2eb8354952d072cfed87f8f53`. PR remains Draft/unmerged; `main` was not changed.
- Core service initialization is deferred until a valid Owner session exists. MainActivity retains the service while stopped so an active Core task is not closed by `onStop`; foreground WebSocket/HTTP loops stop with the Activity lifecycle, and WorkManager owns background inbox/outbox work. Foreground transitions cancel competing workers. Logout closes the runtime and clears the session. Late inbox/outbox/Core callbacks are guarded against stale Owner sessions.
- Sharesheet text is appended to an existing unsent Terminal draft instead of replacing it. Core Tools remains tools-only and the existing Terminal remains the single conversation interface.
- The isolated JavaScript sandbox now evaluates off the service main looper, enforces both interpreter-instruction and wall-time budgets, and terminates its isolated process after the client unbinds so an over-budget native operation cannot linger.
- The explicit `/karang` neural writer remains separate from LLM/provider inference and is bounded for phone execution: at most 4,000 training steps, 320 vocabulary entries, 12 candidates and 24 generated tokens. Qwen/llama.cpp provider inference remains disabled in the Android Core execution path.
- The Worker research endpoint now applies real word-boundary topic filtering, normalizes whitespace correctly, and enforces the 128 KB upstream response limit while streaming rather than buffering an unbounded body. Tests cover restricted terms, safe substrings, normalization and oversized responses.
- Android deprecated Parcelable and package metadata APIs were replaced with API-aware typed accessors and AndroidX `PackageInfoCompat`; API 26 compatibility is retained.

#### Validation evidence on this implementation

- **DW Terminal Android run #52439465994 — SUCCESS.** JDK 17, Gradle 8.9, API 31 x86_64 emulator; `:app:testDebugUnitTest`, `:app:connectedDebugAndroidTest`, and one `:app:assembleDebug` package completed with `BUILD SUCCESSFUL`. Instrumentation: **36/36 passed, 0 skipped, 0 failed**. The workflow uploaded test reports, emulator diagnostics and one debug APK.
- APK artifact: `dw-terminal-debug-apk`, artifact ID `18111081221`, 31,722,936-byte artifact ZIP, SHA-256 of the artifact ZIP `2254f7374cc167703990c015bb98001190c22f0ec582c41e84d88d6088b2088f`, retained until 2027-01-05. [Open Android workflow run and download artifact](https://github.com/denzumaru9/dw/actions/runs/52439465994).
- **DW Engine Validation run #52439466010 — SUCCESS.** Full Python regression: **947 passed, 8 skipped** (opt-in real-model/optional dependency tests); local acceptance durability and model-assessment workflow steps completed.
- **DW Memory Worker run #52439466000 — SUCCESS.** TypeScript type-check, Worker build, D1 schema checks and Workers-runtime tests: **73 passed across 9 test files**. The new research route is tested without deployment.
- **DW Memory Service run #52439466091 — SUCCESS.**
- **DW Full Phase and Capability Diagnostics run #52439466025 — SUCCESS.** Phase 0–9 mapped suites, capability acceptance, full Python regression, Android unit tests and read-only Cloudflare readiness smoke all completed successfully.
- The repository does not currently include a Gradle Wrapper (`gradlew`); CI therefore used the pinned Gradle 8.9 installation with `gradle -p android`. The successful APK artifact is the verified build output; `./gradlew assembleDebug` is not available until a wrapper is added.
- No production deployment, production D1 migration, signing-key change, secret change or paid infrastructure operation was performed.

#### Remaining acceptance gates

- The APK is ready for **Owner acceptance testing on the physical Vivo Y16**. The API 31 emulator is not a substitute for physical-device validation.
- Still unverified on Vivo Y16: offline Owner lease behavior, real device process-death/restart, task cancellation under device lifecycle transitions, persistent memory recovery, share/media picker flows, TalkBack and device-specific memory/thermal behavior.
- Signed updater end-to-end remains blocked on a separately authorized Owner release-signing identity. No release signing key was created.
- Keep Phase 7 `IN_PROGRESS`, `accepted_phases=[]`, and PR #232 Draft/unmerged until physical Vivo Y16 acceptance evidence is recorded.
