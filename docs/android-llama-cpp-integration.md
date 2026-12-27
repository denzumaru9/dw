# Android llama.cpp integration — source status correction

**Status on audited main (2026-12-28): NOT PRESENT / NOT ACCEPTED.**

This document previously described a completed JNI llama.cpp integration,
GGUF import/load UI, and an isolated local chat panel. A direct audit of the
current `main` tree at `f71368c9bc1a4763d350a4e2f9c9110703b82119` did not
find the source or build configuration required for those claims.

## Source evidence

The audited Android tree contains only:
- `MainActivity.kt`
- `DeviceCapabilities.kt`
- `TerminalApi.kt`
- `TokenVault.kt`
- `TerminalOutbox.kt`
- `OutboxFlushWorker.kt`
- `TerminalInboxSyncWorker.kt`

The tree does not contain:
- JNI bridge Kotlin/C++ source or `externalNativeBuild` configuration.
- `CMakeLists.txt`, NDK integration, or pinned llama.cpp source.
- `LlamaCppLocalInferenceEngine`, GGUF import/loader, or local chat UI.
- Local model storage/preflight or on-device inference acceptance code.

The current Gradle build declares a normal Kotlin/Compose Android application
and does not configure a native inference build. The current MainActivity
implements the Terminal gateway client, not an on-device LLM.

Historical PR numbers, workflow runs, or APK artifact identifiers in older
work-log entries are historical records only. They do not prove that those
files are present on current main. Source code and current build configuration
take precedence.

## Target design (not implemented yet)

The intended future integration is:
- CPU-first llama.cpp JNI adapter, with pinned upstream source and license.
- Android API 26+ baseline, including the owner's Android 12/API 31 device.
- arm64-v8a support first; other ABIs only after build and device tests.
- Owner-selected GGUF import into app-private storage; no broad storage
  permission, automatic model download, bundled model weights, or auto-load.
- Strict model size, free-storage, available-RAM, context, token, thread,
  timeout, and cancellation bounds.
- One native inference context per process until concurrency is proven safe.
- Explicit preflight failure when the device cannot safely load a model.
- Integration with the local DW Brain conversation path, not a disconnected
  demo panel.
- Actual offline multi-turn inference acceptance on Vivo Y16.

## Required implementation sequence

1. Define `InferenceProvider` and conversation contracts shared with Python.
2. Add native Android build integration and a small JNI wrapper.
3. Add bounded GGUF import, integrity validation, private storage, and safe
   preflight.
4. Connect model output to the Android DW Core host and conversation state.
5. Add unit/native tests, then a consolidated device acceptance campaign.
6. Record model identity, quantization, memory/latency, context limits,
   cancellation, multi-turn behavior, and offline proof.

## Acceptance status

- Android JNI source: **NOT IMPLEMENTED on audited main**.
- Android local model loading: **NOT IMPLEMENTED on audited main**.
- Vivo Y16 local inference: **NOT RUN**.
- Offline Android DW Core conversation: **NOT RUN**.
- Phase 1 and Phase 7: remain **IN_PROGRESS**; no acceptance state is changed.

See [Phone-First Architecture](PHONE_FIRST_ARCHITECTURE.md) and
[Python-to-Kotlin Module Map](PYTHON_ANDROID_MODULE_MAP.md).
