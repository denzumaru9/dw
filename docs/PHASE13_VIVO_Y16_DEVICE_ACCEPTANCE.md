> **Phase 13 planning document.** This is a prepared device acceptance runbook, not executed evidence. Phase 13 implementation and physical Vivo Y16 acceptance have not started under the current implementation queue. Android source files already exist, but runtime integration and local inference must be verified at the exact Phase 13 candidate.

# Phase 13 — Vivo Y16 device acceptance runbook

Status: prepared; do not treat as executed evidence.

## Device profile and build boundary

Target device is Vivo Y16, Android 12 / API 31, arm64-v8a, 8 CPU cores, Java heap class 256 MB, approximately 3.72 GB physical RAM. Historical available storage/RAM readings vary; rerun in-app diagnostics immediately before testing. Use the final consolidated debug APK artifact from the Phase 13 workflow. The debug package is not a production updater target.

The Android workflow must be dispatched only once after Phase 13 source implementation is complete. It runs Kotlin unit tests and connected instrumentation tests on an API 31 x86_64 emulator, then packages one debug APK. Do not run component-level APK builds. Run deterministic offline Core acceptance first with local inference unloaded. Then, only if the existing LocalInferenceProvider is actually composed into DwCoreRuntime and the device preflight passes, run an explicit local llama.cpp/GGUF round-trip, cancellation, and resource-pressure test. Record model digest and runtime configuration. No network/hosted-model fallback is permitted. If the provider is not wired or the device preflight fails, record local inference as BLOCKED; do not simulate a pass.

## Preconditions

- Install the exact final APK artifact and record its SHA-256.
- Complete one successful Owner gateway login while online. This establishes the Keystore-sealed offline lease; the lease is limited to 30 days.
- Record app version, free storage, available RAM, and ABI through local diagnostics.
- Enable airplane mode before offline acceptance; do not configure or expect a model/network fallback.

## Offline Core/Brain acceptance

1. Open DW Core while online and verify the Owner session is active.
2. Enable airplane mode. Reopen the Core screen and verify it remains available without gateway access while the 30-day offline lease is valid.
3. Open Diagnostik lokal. Require SQLite quick-check to report ok, Owner session active, expected arm64 ABI, and Brain snapshot invalid count equal to zero. Local inference must report its actual state: unloaded before explicit selection, loaded only after successful preflight and user action, or BLOCKED with a reason. No silent model load is allowed.
4. Submit /status and /help. Require a completed task, persisted history, and matching journal/checkpoint counts.
5. Submit an ordinary natural-language request. Require it to route to deterministic Brain conversation with no model initialization or JNI/native inference event for the deterministic route, and no network request. Record task ID, terminal state, objective/evidence counts, and persisted history.
6. Submit /plan with a bounded synthetic objective. Require a deterministic plan from brain.coordinator/deterministic_plan; verify that it does not create permissions, invoke Qwen, or execute the proposed steps.
7. Submit /ask-local with a simple question. Require the deterministic route to remain available without model loading. If an explicit local-inference route is exposed, test it separately under the provider preflight and cancellation gates.
8. Submit an explicit coding request. Require a deterministic engineering plan and clear disclosure that generated patches are unavailable. Then submit /review with a short synthetic source and require static findings or a bounded “no pattern found” result, never a claim of compiler/test execution.
9. Submit /summarize-and-actions with synthetic source text. Require deterministic extractive summary/action output and a single bounded Brain/Core lifecycle, with evidence accepted before task completion. Submit it without source and require NEEDS_INPUT.
10. Submit /remember with a unique synthetic test note, then /recall its keyword. Require the note to be found while offline and no plaintext in SQLite content columns.
11. Exercise /diagnose and /structure-feedback with synthetic logs. Require deterministic structured output and redaction of sensitive-looking values.
12. Run /repo-audit and /architecture using an Owner-selected bounded source bundle. Require file-count/size limits, hashes, dependency/cycle reporting, and read-only behavior. No repository write or automatic patch application is allowed.
13. Run /sql-review using synthetic SQL. Require heuristic findings to be clearly labeled as advisory, not a database execution result.
14. Run /knowledge-import using owner-selected text files. Require bounded chunks to be stored through existing encrypted CoreStore and retrievable through Brain relevance search.
15. Use local OCR on a synthetic image/PDF/video selection. Require extracted text to be handed into the existing Core summarization flow. Audio ASR and general visual-semantic understanding must report unavailable; no cloud fallback.
16. Start a task and press Hentikan. Verify cancellation reaches a terminal state and is not overwritten by a later completion. Also exercise cancellation immediately after tapping Kirim, then immediately leave the Core screen during dispatch; verify Activity teardown does not clear the Owner cancellation request or leave a RUNNING task.
17. While a task is running, force-stop the app from Android system settings, then reopen it. Require interrupted work to become BLOCKED (or queued work to become NEEDS_INPUT) with a journal event. No interrupted operation may replay automatically.
18. Repeat the recovery test after restarting the phone. Verify the offline Owner lease and encrypted data behavior; if Keystore data is invalidated, Core must remain locked rather than replacing the content key or showing plaintext.
19. Use device-access and Android share screens. Confirm user-initiated camera preview and metadata-only attachment preview work. Binary media semantic analysis, microphone recording, and location reads are not implemented.
20. Enable Android TalkBack and navigate the Core screen, diagnostics, device-access screen, and share preview. Confirm buttons and input fields announce meaningful labels, focus order is usable, and no action is available only through color or visual position.
21. During a multi-step local task, leave the Core screen while work is active, then reopen it. Require no SQLite-close crash; interrupted work must remain BLOCKED/NEEDS_INPUT for explicit resubmission, with no automatic replay and valid diagnostics.

## Updater boundary

- The debug APK is not eligible for production-package update checks.
- No same-signature production update acceptance is possible until the Owner separately supplies/authorizes a release signing identity and a signed GitHub Release containing dw-update.json plus the APK. Do not create, retrieve, or configure signing secrets as part of this runbook.
- Once that prerequisite exists, separately test versionCode/versionName match, SHA-256 mismatch rejection, signer mismatch rejection, rollback rejection, and Android installer confirmation. No silent install is expected or allowed.

## Evidence to capture

- Device model/API/ABI and current free storage/RAM.
- Exact APK artifact SHA-256 and app version.
- Diagnostics before and after ordinary chat, planning, memory, cancellation, and recovery.
- Synthetic task IDs/states, journal event counts, objective/evidence counts; do not capture private Owner notes.
- Confirmation that airplane mode remained enabled for all Core/Brain, memory, OCR, and recovery tests.
- Any crash/ANR/OOM, cancellation latency, or unexpected task state. Stop the campaign if the device becomes unstable; do not repeatedly retry a failing operation.

## Pass criteria and current blockers

The deterministic Core path passes only if offline conversation, planning, static engineering, knowledge retrieval, supported media handoff, encrypted persistence, cancellation, and process-death/recovery checks pass on Vivo Y16 without requiring a generative model or network fallback. If the local inference provider is wired and selected, its separate inference acceptance must also pass model integrity, memory preflight, generation, cancellation, and no-fallback checks. A source-only build or GitHub Runner test is not device acceptance.

The updater signed E2E is a separate blocked gate pending the Owner's release signing identity. Audio ASR, general visual-semantic understanding, microphone capture, and location reads remain outside the current Android implementation and must not be represented as available.


## Unified Terminal → Core acceptance (added 2026-12-29)

Run these checks on the final consolidated APK after the Android campaign is green:

1. Install the recorded final APK on the Vivo Y16 and sign in using the existing Owner login.
2. Confirm the existing Terminal screen remains the only conversation interface and reports DW Core: aktif.
3. Send a simple supported local request (for example, /status) from the existing Terminal composer. Confirm the response is produced by the phone Core and appears in the same transcript.
4. Send a second request that uses recent conversation context. Confirm the local task and reply remain visible after closing and reopening the app.
5. Confirm gateway inbox messages still arrive in the same transcript while new foreground messages are processed by Core.
6. Disable connectivity temporarily and send a supported offline request. Confirm local Brain/Core still responds without a hosted-model fallback. Restore connectivity afterwards.
7. Use Android Sharesheet to share plain text to DW. Confirm the preview requires an explicit tap and then places the text into the existing Terminal composer; it must not send automatically.
8. Confirm logout returns to the existing login screen and disables Core submission until Owner login succeeds again.
9. Open Core Tools from the existing Terminal menu. Confirm it exposes OCR/source/knowledge/diagnostic utilities only, has no second conversation history or composer, and returns prepared commands to the existing Terminal composer.
10. Record APK SHA-256, Android version, device model, test date, and pass/fail evidence. Do not mark Phase 13 accepted until all required device checks and remaining acceptance items pass.
