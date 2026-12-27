# Phase 7 Phone-First implementation status

This file records implementation evidence without changing formal phase acceptance metadata.

## Implemented on the Phase 7 working branch

- Added a native Android offline Core entry screen reachable before and after gateway login.
- Added a deterministic planner for `/status`, `/help`, `/summarize-and-actions`, and natural-language requests. Natural-language requests route only to the registered `inference.local/generate` capability; without a loaded local model they remain `NEEDS_INPUT`.
- Added Kotlin task lifecycle contracts, bounded retry/error classifications, capability registry, fail-closed policy gate, and an allowlisted capability executor with no shell/process capability.
- Connected a bounded sequential goal graph, fail-closed policy gate, bounded allowlisted executor, and evidence verifier into the Core request lifecycle. Goal graphs are capped at eight ordered steps. The deterministic planner supports normal one-step local generation plus an explicit two-step `/summarize-and-actions` workflow; both steps use only the registered local inference capability and fixed instruction prefixes. The model cannot add capabilities or steps dynamically. Evidence is task-bound and verified before completion.
- Added a SQLite task ledger with task-scoped idempotency key, risk, approval flag, lifecycle state, attempts, error kind, evidence reference, encrypted user/assistant content, schema migration, and compare-and-set transitions. Recent completed turns are decrypted only inside the app and included as bounded local conversation context for subsequent inference.
- Added a checkpoint metadata table for each goal step (step state plus input/output SHA-256 digests). On process restart, queued tasks move to `NEEDS_INPUT` for explicit resubmission; interrupted running tasks are evaluated by the recovery coordinator. Because the current store has only evidence digests (not verifiable evidence payloads) and no persisted side-effect proof, running tasks and checkpoints are marked `BLOCKED` rather than automatically replayed.
- Added fail-closed recovery decisions and instrumentation coverage for persisted replies and interrupted-task blocking. Only known transient failures with verified evidence and proven side-effect-free work can be considered for retry; high-risk work requires Owner control.
- Added bounded owner-selected GGUF import into app-private storage, SHA-256 integrity calculation, GGUF magic validation, storage/RAM/ABI preflight, and conservative thread/context recommendations (current profile: 2048 context tokens, up to 4 CPU threads, and 128 output tokens).
- Added a provider-neutral inference interface and a pinned llama.cpp CPU/JNI implementation with Qwen2.5 architecture/ChatML validation, bounded context/output/thread settings, cancellation callback, per-turn KV reset, Unicode-safe JNI conversion, and no network fallback. The source integration is present but has not yet passed an Android NDK build or real-device inference test.
- Moved SQLite reads/writes off the Compose UI thread.
- Existing gateway chat and in-app updater remain present.
- APK packaging is now manual-dispatch only. Full diagnostics run on main pushes or manual dispatch; PR updates do not start the long diagnostics campaign. No APK is built for each component or PR.

- Added an on-demand device access screen: runtime prompts for microphone, coarse/fine location, and Android 13+ notifications; camera preview capture is delegated to the Android camera app so DW does not request unnecessary CAMERA permission saved only to app-private cache; system photo/video picker and Storage Access Framework for documents; Android Sharesheet for user-directed sharing; and a Share target for incoming text, images, videos, and PDF (including multiple image/video/PDF items). A concrete `ShareReceiverActivity` now receives Android `ACTION_SEND` / `ACTION_SEND_MULTIPLE`, previews bounded text and attachment names/MIME types, and forwards only the user's selected text/metadata to a prefilled local Core draft. Binary shared/picked attachments are not yet copied into Core storage or analyzed by the model; microphone recording and location reads are not implemented. No broad storage permission, app enumeration, accessibility automation, background capture, or automatic network upload is introduced.\n\n## Important limitations / acceptance still pending

- GGUF imports are preflighted while still staged; a rejected new model no longer replaces an existing model file. The pinned llama.cpp/JNI source and Kotlin adapter are now integrated in the working branch, but native compilation, GGUF loading, token generation, cancellation, memory pressure, and performance remain unverified until the consolidated validation and Vivo Y16 device campaign. The current native formatter deliberately rejects non-Qwen2 GGUF architectures. Source presence is not proof of usable inference.
- Offline Owner identity/approval is not yet integrated into the Core screen; only the current low/normal allowlisted capabilities are available and high/critical work remains fail-closed. Full Python-to-Kotlin Brain parity, meaningful multi-step plan generation, checkpoint payload snapshots/restore, durable recovery replay, and a dedicated knowledge repository remain incomplete. The current goal-graph/checkpoint foundation is bounded and metadata-only; conversation memory is a bounded recent-turn context backed by the local task ledger.
- Added `AndroidCoreCrypto`: AES-256-GCM with a non-exportable Android Keystore key, randomized IVs, versioned ciphertext, and table/task/column-specific AAD. New user and assistant text is encrypted before SQLite writes; legacy plaintext rows migrate transactionally to ciphertext; `PRAGMA secure_delete=ON` is enabled. Missing keys are not silently regenerated for existing encrypted data, and authentication/decryption errors fail closed. This source implementation still requires execution of instrumentation tests and physical-device validation before production readiness.
- The store is SQLiteOpenHelper, not yet Room. Migration and repository instrumentation tests have been added but still need execution.
- No Vivo Y16 inference/resource/cancellation/process-death acceptance has been run.
- The updater's release-manifest path has not been proven against a signed release. Same-signature upgrade requires an Owner-controlled signing identity and release authorization; no signing key or secret was created.
- Contract/unit and instrumentation tests have been added for planner/policy/executor/evidence, reply persistence, interrupted-task blocking, AES-GCM/AAD separation, ciphertext-at-rest, and version-4 plaintext migration, but they have not yet been run against the latest branch. Per the Owner's build policy, no APK packaging/build is started during implementation; only the final consolidated validation campaign will run after implementation is complete.

## Phase status

Phase 7 remains `IN_PROGRESS`. `accepted_phases` remains unchanged. This implementation status is not device acceptance and is not a completion claim.

## Final build policy

1. Finish implementation first.
2. Run one consolidated validation campaign (Python regression, Android unit tests, instrumentation compilation/tests where possible, contract checks, updater checks).
3. Only after validation passes, dispatch the Android workflow once to build and upload one APK artifact.
4. Perform the physical Vivo Y16 acceptance campaign.
5. Do not mark Phase 7 accepted until the evidence is complete.
