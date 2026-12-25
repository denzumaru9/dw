# Android llama.cpp integration

Status: native runtime, explicit model import/load UI, and local chat path implemented; final Android unit tests/native APK build/CI passed; device inference not yet verified.  
Date: 2026-12-23

## Scope

- Builds llama.cpp from a pinned upstream source commit during the Android native build.
- Exposes a Kotlin `LocalInferenceEngine` interface and a JNI-backed `LlamaCppLocalInferenceEngine`.
- CPU-only baseline, arm64-v8a ABI, Android minSdk 26, bounded context/output, and explicit cancellation between generated tokens.
- The owner can explicitly import a selected GGUF through Android's document picker; the app copies it into app-private `files/models` without broad storage permission.
- Import is bounded to 450 MiB and preserves 64 MiB free-space reserve; temporary copy is synced then renamed, existing models are never overwritten, and the GGUF magic header is checked before import/load, and the app computes a copyable SHA-256 fingerprint for owner-side provenance checks.
- Before loading, a conservative preflight checks API 26+, arm64-v8a, Android low-memory state, and available RAM against 2.5× model file size + 256 MiB. This estimate is a guardrail, not a compatibility guarantee.
- A separate local chat UI provides bounded in-memory multi-turn context and explicit cancellation. It is accessible before Gateway login and does not use network or hosted inference.
- No model file, model download URL, hosted inference endpoint, or remote fallback is included.

## Pinned native source

- Project: https://github.com/ggml-org/llama.cpp
- Commit: `b580dc116e822c85138c7dfcfc396ec60645cb23`
- License: MIT; upstream notice must remain available with distributed binaries.
- CMake fetches this exact commit. It does not fetch model weights.
- NDK: `27.2.12479018`
- CMake: `3.22.1`
- ABI: `arm64-v8a`
- Android minSdk remains 26 so Android 12 / API 31 devices are supported by the app-level configuration.

The upstream sample app currently declares minSdk 33, so it cannot be adopted directly for the owner's Android API 31 device. This integration builds the upstream llama.cpp core for Android and supplies a small DW-owned JNI bridge instead.

## Runtime bounds

- CPU-only (`n_gpu_layers = 0`); no GPU delegate is enabled.
- Context: 512 tokens.
- Batch: at most 128 tokens.
- Threads: 2.
- Native prompt input hard limit: 12,000 UTF-8 bytes; local chat applies a tighter 1,400-byte total prompt budget and 500-byte current-message limit.
- Generated output: at most 128 tokens (default 64) and 8,192 UTF-8 bytes.
- Structured output: the local chat UI offers a JSON action backed by the pinned upstream GBNF JSON-object grammar and a top-level object parser; arbitrary JSON schemas are not yet supported.
- Generation has a 120-second deadline and checks cancellation between generated tokens; prompt prefill and native model loading are not currently interruptible.
- Only one native context is supported per process.

These are conservative starting limits, not a claim that any particular GGUF model fits the target device. The owner device has 3.72 GB total RAM, 1.20 GB available at report time, 256 MB app heap, and 613 MB app-private storage. Native allocations are outside the Java heap limit, but still consume process/device memory. Model choice and load remain explicit owner actions. The import UI never downloads or selects a model automatically.

## Use boundary

The owner explicitly chooses a local GGUF in the Android document picker. DW validates its extension, copies it into app-private storage, then requires a separate explicit `Muat` action. The app never downloads, bundles, auto-selects, or auto-loads model weights. Model import and local conversation are available before Gateway login. Do not copy a model into the APK.

## Remaining verification

- Final consolidated validation passed on PR #56 head `dfb1c37c0e8c8d3a3f13e0cc65400e2035b0710f`: Android unit tests and native APK build succeeded (run `51282343664`), with Standalone Engineering (`51282343674`) and Memory Service (`51282343644`) also successful. Artifact `17640572885` is the single candidate APK for owner acceptance.
- The target device must separately verify model import, model loading, first-token latency, sustained generation, memory pressure, cancellation, multi-turn context, and offline operation after an owner-selected model is present.
- No device inference, model compatibility, performance, or offline acceptance is claimed by source implementation or a successful APK build. Local chat history is currently in-memory for the active session only.
- Streaming token delivery into the DW Terminal UI and Android/Gateway transport remain separate integration work.
- No final capability benchmark has been performed.

## Upstream references

- Android overview: https://github.com/ggml-org/llama.cpp/blob/b580dc116e822c85138c7dfcfc396ec60645cb23/docs/android.md
- Pinned source: https://github.com/ggml-org/llama.cpp/tree/b580dc116e822c85138c7dfcfc396ec60645cb23
- License: https://github.com/ggml-org/llama.cpp/blob/b580dc116e822c85138c7dfcfc396ec60645cb23/LICENSE

## Owner-authorized initial model candidate

- Selected for the first device compatibility trial: `tensorblock/Qwen2.5-0.5B-Instruct-GGUF`, file `Qwen2.5-0.5B-Instruct-Q3_K_M.gguf` (approximately 355 MB), repository revision `dea6c577a1aff1bea433f30987cc7926c07b5ede`.
- Source file: https://huggingface.co/tensorblock/Qwen2.5-0.5B-Instruct-GGUF/resolve/dea6c577a1aff1bea433f30987cc7926c07b5ede/Qwen2.5-0.5B-Instruct-Q3_K_M.gguf
- Expected SHA-256: `b8cd24438ac853e76935965776bd974730cedbee06b2982a0e584c38e9ef7762` (published on the source file page; verify the downloaded bytes before import).
- Model card declares Apache-2.0. The GGUF is a third-party quantization of Qwen2.5-0.5B-Instruct; the quantization repository states llama.cpp compatibility from commit `ec7f3ac`. DW's own pinned llama.cpp revision differs, so compatibility must be proven by the Android load/inference test rather than assumed.
- This Q3_K_M file is chosen over larger Q4 variants to reduce storage and working-set pressure. The source lists it at approximately 355 MB. With the current 2.5× file-size + 256 MiB preflight heuristic, expected free-memory demand is roughly 1.1 GiB. The owner's previously reported 1.20 GB available RAM leaves only a narrow margin; the preflight may correctly refuse if current free RAM is lower. Close other apps and re-check live memory before attempting load; never bypass the guard.
- The model is not bundled in the APK or repository. The app does not download it. Owner downloads the pinned file, verifies SHA-256, then imports it through the in-app document picker. A successful import or APK build is not proof of inference; load, generation, cancellation, and offline behavior still require device verification.

## Pull-request Android acceptance boundary

The Android PR workflow runs JVM unit tests and builds a debug APK with the pinned llama.cpp native runtime (JNI/CMake/NDK). This verifies compilation, packaged native integration, and the current unit-test contracts. It does not install the APK, import model weights, run inference on a physical device, or prove device memory/performance/offline acceptance. Those checks remain in the single consolidated final device campaign after the non-device integration gates are ready and the owner explicitly requests device testing. No interim APK installation is required.
