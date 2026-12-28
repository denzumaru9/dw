# Phase 7 — Vivo Y16 device acceptance runbook

Status: prepared; do not treat as executed evidence.

## Device profile and build boundary

Target device is Vivo Y16, Android 12 / API 31, arm64-v8a, 8 CPU cores, Java heap class 256 MB, approximately 3.72 GB physical RAM. Historical available storage/RAM readings vary; rerun the in-app diagnostics immediately before testing. Use the final consolidated debug APK artifact from the Phase 7 workflow. The debug package has a debug application ID and is not a production updater target.

The Android workflow must be dispatched only once after Phase 7 source implementation is complete. It runs Kotlin unit tests and connected instrumentation tests on an API 31 x86_64 emulator, compiles llama.cpp/NDK for arm64-v8a and x86_64, and packages one debug APK in the same Gradle invocation. The APK includes arm64-v8a for Vivo Y16. Do not run component-level APK builds.

## Preconditions

- Install the exact final APK artifact and record its SHA-256.
- Complete one successful Owner gateway login while online. This establishes the Keystore-sealed offline lease; the lease is limited to 30 days.
- Import only an owner-selected Qwen2.5 Instruct/Coder GGUF that passes the on-device size, digest, ABI, RAM, storage, architecture, and chat-template checks. The first target candidate is the user's Qwen2.5 0.5B Q4 model; its presence and acceptance must be verified on the device, not assumed.
- Record the current app version, free storage, available RAM, and ABI through the local diagnostics screen.

## Offline Core acceptance

1. Open DW Core while online and verify the Owner session is active.
2. Enable airplane mode. Reopen the Core screen and verify it remains available without gateway access while the 30-day offline lease is valid.
3. Open Diagnostik lokal. Require SQLite quick-check to report ok, Owner session active, expected arm64 ABI, native llama.cpp library available after the final APK build, and Brain snapshot invalid count equal to zero.
4. Import the GGUF. Require SHA-256 to remain stable and preflight to accept the model. Load it and verify the model digest appears in diagnostics.
5. Submit /status and /help. Require a completed task, persisted history, and matching journal/checkpoint counts.
6. Submit /remember with a unique synthetic test note, then /recall its keyword. Require the note to be found while offline and no plaintext in the SQLite content columns.
7. Submit a short natural-language request. Require a local response from the loaded model; record diagnostics before and after the request; verify the encrypted Brain snapshot count increases for the task, exactly one objective is accepted for ordinary chat, and the accepted-objective delta matches the completed task's objective delta. Require invalid snapshot count to remain zero and one completed generation checkpoint for that task. Then submit `/summarize-and-actions` with a short synthetic source; require two sequential objectives and two completed inference checkpoints, both accepted before task completion. If the model is absent or unsupported, require NEEDS_INPUT and no network fallback.
8. Submit /summarize-and-actions without source text. Require NEEDS_INPUT; the model must not receive a placeholder request.
9. Start a local generation and press Hentikan. Verify cancellation reaches a terminal CANCELLED state and is not overwritten by a later completion. Also exercise cancellation immediately after tapping Kirim, then immediately leave the Core screen during dispatch; verify Activity teardown does not clear the Owner cancellation request or leave a RUNNING task.
10. While a task is running, force-stop the app from Android system settings, then reopen it. Require interrupted work to become BLOCKED (or queued work to become NEEDS_INPUT) with a journal event. No interrupted operation may replay automatically.
11. Repeat the test after restarting the phone. Verify the offline Owner lease and encrypted data behavior; if Keystore data is invalidated, the Core must remain locked rather than replacing the content key or showing plaintext.
12. Use the device-access and Android share screens. Confirm user-initiated camera preview and metadata-only attachment preview work. The current build does not import/analyze binary image, video, or PDF content; microphone recording and location reads are not implemented.
13. Enable Android TalkBack and navigate the Core screen, model import controls, diagnostics, device-access screen, and share preview. Confirm buttons and input fields announce meaningful labels, focus order is usable, and no action is available only through color or visual position.
14. During a multi-step local request, leave the Core screen while generation is active, then reopen it. Require no SQLite-close crash; the interrupted task must remain BLOCKED/NEEDS_INPUT for explicit resubmission, with no automatic replay and valid diagnostics.

## Updater boundary

- The debug APK is not eligible for production-package update checks.
- No same-signature production update acceptance is possible until the Owner separately supplies/authorizes a release signing identity and a signed GitHub Release containing dw-update.json plus the APK. Do not create, retrieve, or configure signing secrets as part of this runbook.
- Once that prerequisite exists, separately test versionCode/versionName match, SHA-256 mismatch rejection, signer mismatch rejection, rollback rejection, and Android installer confirmation. No silent install is expected or allowed.

## Evidence to capture

- Device model/API/ABI and current free storage/RAM.
- Exact APK artifact SHA-256 and app version.
- Diagnostics before model import, after model load, and after recovery.
- Synthetic task IDs/states and journal event counts; do not capture real private Owner notes.
- Confirmation that airplane mode remained enabled for all local inference and memory tests.
- Any crash/ANR/OOM, model-load failure, cancellation latency, or unexpected task state. Stop the campaign if the device becomes unstable; do not repeatedly retry a failing native load.

## Pass criteria and current blockers

The Core path passes only if all offline task, direct single-step local chat, explicit two-step `/summarize-and-actions`, Brain snapshot/evidence validation, memory, encrypted persistence, cancellation, and process-death/recovery checks above pass on the Vivo Y16 without network fallback. Generalized model-generated 2–5-step planning is not currently wired into the runtime and must not be counted as implemented or accepted. A source-only build or a GitHub Runner test is not device acceptance.

The updater signed E2E is a separate blocked gate pending the Owner's release signing identity. Binary multimodal analysis, microphone capture, and location reads are outside the current Android implementation and must not be represented as available.
