# Android llama.cpp integration — source and runtime status

**Audit baseline:** `main` source as of 2026-12-31.  
**Status:** native source is present; Gradle build wiring, Core composition, model load, and physical-device acceptance are not established.

## Source present

The current repository contains:

- `android/app/src/main/java/id/dw/terminal/core/inference/LocalInferenceProvider.kt` — provider-neutral interface and an explicit unavailable placeholder.
- `LlamaCppInferenceProvider.kt` — Kotlin wrapper around the JNI API, bounded generation/cancellation, model digest checks, and lifecycle events.
- `LocalModelManager.kt` — user-selected GGUF import into app-private storage, SHA-256 and GGUF magic checks, resource preflight, and staged replacement.
- `android/app/src/main/cpp/CMakeLists.txt` — CMake project fetching llama.cpp at immutable commit `7b923e60af99239b876f33c192b736623ab573cf`.
- `android/app/src/main/cpp/llama_jni.cpp` — native model load/generation/cancellation/release bridge.

The native implementation currently accepts the Qwen2 architecture family and checks for a compatible ChatML template. It is not a general-purpose GGUF architecture loader.

## Integration gaps

The presence of those files does not mean the app can load a model:

1. `android/app/build.gradle.kts` currently does not declare `externalNativeBuild` / CMake configuration or ABI filters for this native target.
2. `DwCoreRuntime.kt` does not instantiate or bind `LlamaCppInferenceProvider`. The current deterministic conversation route explicitly states that it performs no GGUF load, JNI call, or generative fallback.
3. `LocalInferenceProvider.kt` still contains `UnavailableLocalInferenceProvider`; the provider-neutral interface is not proof of an active implementation.
4. No verified native library artifact for the target ABI is recorded in this audit.
5. No Android NDK build, native model load, generation, cancellation, resource-pressure test, or Vivo Y16 acceptance is established.

## Model constraints

- The model manager accepts only an explicitly user-selected GGUF; it does not auto-download or bundle weights.
- The current importer has a 700 MiB maximum model size.
- JNI currently requires model metadata architecture `qwen2` and a compatible ChatML template.
- The project-wide local coder standard is Qwen2.5-Coder 1.5B. Its Q4_K_M GGUF exceeds the current 700 MiB import ceiling and has not passed Vivo Y16 memory/runtime acceptance. Android model loading therefore remains blocked; no 0.5B fallback is supported.
- The Qwen2.5 1.5B GGUF profiles are larger than the current 700 MiB importer ceiling and cannot be treated as supported Android choices without a separately reviewed size/resource change.

## Required completion sequence

1. Wire CMake through Gradle and define the supported Android ABIs.
2. Build the pinned llama.cpp/JNI library in the consolidated Android validation run.
3. Instantiate the real provider in the existing `DwCoreRuntime` composition root without creating a second conversation surface or bypassing Owner policy.
4. Preserve explicit model import, integrity checks, resource preflight, user-triggered load, cancellation, and no-network-fallback behavior.
5. Run Kotlin/unit/instrumentation tests and one native build on the exact candidate commit.
6. Run the explicit GGUF round-trip, cancellation, and resource-pressure checks on Vivo Y16. Record model revision, quantization, SHA-256, runtime version, memory/storage, latency, and outcome.

## Acceptance status

| Gate | Current status |
|---|---|
| Kotlin provider interface | Source present |
| Kotlin llama.cpp wrapper | Source present |
| C++ JNI and CMake source | Source present |
| Pinned upstream llama.cpp commit | Recorded |
| Gradle native build integration | Missing |
| Provider bound into `DwCoreRuntime` | Missing |
| Android model artifact selected and loaded | Not verified |
| Android native build | Not run / not evidenced |
| Vivo Y16 local inference | Not run |
| Phase 13 acceptance | Pending |

This document supersedes the 2026-12-28 source-correction note that said JNI/CMake source was absent. The source has since been added; the runtime integration and acceptance gaps remain.

See [DW Model Catalog](DW_MODEL_CATALOG.md), [Phone-First Architecture](PHONE_FIRST_ARCHITECTURE.md), [Python-to-Kotlin Module Map](PYTHON_ANDROID_MODULE_MAP.md), and [Phase 13 Vivo Y16 Acceptance](PHASE13_VIVO_Y16_DEVICE_ACCEPTANCE.md).
