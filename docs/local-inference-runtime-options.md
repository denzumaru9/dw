# Local Inference Runtime Options

Status: llama.cpp Android runtime integration is implemented in code; model selection, installation, and on-device inference remain unverified.  
Date: 2026-12-23

## Required constraints

- Rp0 / USD0 recurring infrastructure cost.
- Inference must run locally and remain usable without an internet connection after the model is present.
- No hosted model, paid API, hidden fallback, or required cloud service.
- Model weights must not be bundled into the APK by default; they are large, separately licensed artifacts.
- Runtime and model supply chain must be pinned, inspectable, and verifiable.
- Device-specific performance must be measured on the actual Android device. A successful build or mocked test is not proof of usable inference.

## Current architecture gap

The Python `llm_provider.py` adapter accepts only an HTTP loopback endpoint. `dw inference status` inspects configuration; `dw inference probe` sends a small request from the machine/process where that Python command runs.

A loopback address such as `127.0.0.1` always refers to that same host. Therefore, when the Python responder runs on a GitHub-hosted runner, its loopback endpoint is on the hosted runner—not on the owner's Android phone. The hosted runner cannot reach an Android phone's localhost through this setting. The current probe does not prove Android-side model availability.

The Android app now builds a pinned llama.cpp CPU runtime through NDK/CMake and exposes it behind a Kotlin LocalInferenceEngine/JNI boundary. The Python loopback adapter and Android native runtime remain separate inference paths; the Android/Gateway/runner transport is deferred to final integration.

## Candidate evaluation

### 1. llama.cpp Android binding — owner-approved native runtime

Official Android documentation describes:
- An Android example under `examples/llama.android`.
- GGUF model metadata loading from a `ContentResolver` URI or app-private file.
- A Kotlin `InferenceEngine` API and token output through Kotlin `Flow`.
- A Termux route for command-line execution without root.
- An Android NDK cross-build path for `arm64-v8a`.

The upstream project is MIT-licensed. Model weights retain their own independent licenses; the runtime license does not grant rights to model files.

**Fit:** This is the most direct candidate for the existing Kotlin app because inference can run in-process, stream tokens through Kotlin Flow, and avoid a local HTTP server or hosted runner. It also provides a CPU-oriented Android path, with optional hardware-specific acceleration.

**Costs and risks:** Native C++/JNI integration, NDK and CMake maintenance, APK size, ABI compatibility, model storage, memory pressure, battery use, and model-specific licensing. The Termux approach is useful for experimentation but creates a separate process and lifecycle from DW Terminal; it is not the preferred production integration.

### 2. MLC LLM Android SDK — secondary candidate

The official Android deployment guide requires Rust tooling, Android Studio, NDK/CMake, pre-converted model weights, and model-specific compiled libraries. Its documented demo APK is built for a Samsung S23 with Snapdragon 8 Gen 2, and the guide states that a physical device is required for meaningful mobile-GPU execution.

The upstream project is Apache-2.0-licensed. Model weights and converted artifacts still require separate license and provenance checks.

**Fit:** A possible option if the actual device has a compatible GPU and a suitable pre-converted model.

**Costs and risks:** More build steps and model-specific packaging, GPU/hardware sensitivity, and greater uncertainty before the target device is measured. It is not selected as the first implementation path.

### 3. LiteRT / Google AI Edge

Google describes LiteRT as an on-device Android inference runtime, including GPU execution through Google Play services. This is a useful candidate for model-specific Android inference, but the material reviewed here does not establish a drop-in replacement for DW's OpenAI-compatible local chat endpoint. A concrete supported language model, API surface, and compatibility path would need to be selected and tested before adoption.

**Decision:** Keep as a future evaluation option; do not add it as a dependency in this stage.

## Recommended architecture direction

1. A local, read-only device-capability report is implemented in DW Terminal. It displays supported ABIs, Android API level, memory class, available/total memory, app-private available storage, CPU core count, and Android low-memory status. The report is generated on demand, stays on-device, and is not persisted or uploaded. It does not collect serial numbers, account identifiers, or location.
2. Select a model only after the owner has reviewed the device report and model license/size requirements. No model is selected by this document.
3. The owner approved a pinned llama.cpp Android CPU integration behind a Kotlin `LocalInferenceEngine` interface. The implementation now imports a user-selected GGUF into app-private storage, validates its signature/path, and requires a separate manual load action; do not silently download or bundle weights.
4. The current Android JNI path returns a bounded completed response and supports explicit cancellation between generated tokens. Kotlin Flow/token streaming and Android/Gateway/runner transport remain deferred to final integration. The Python SSE implementation remains a separate local-host adapter.
5. Keep the existing remote Gateway/runner path separate. Do not assume a hosted GitHub runner can call an Android loopback endpoint. Any later remote/local handoff needs an explicit architecture and owner approval.

## Supply-chain and model gates

Before adding a native runtime or model:
- Pin the exact upstream source commit and NDK/CMake versions.
- Preserve the upstream license and required notices.
- Build native libraries from pinned source; record source commit and resulting artifact SHA-256.
- Verify ABI and Android API compatibility against the actual device.
- Record model repository, immutable revision, model-file SHA-256, quantization, tokenizer, context size, memory requirements, and model license.
- Keep model weights separate from the APK and require an explicit owner action before any large download.
- Do not load executable code or native libraries from an untrusted model directory.
- Do not claim offline operation until the installed model completes a real inference with network access disabled.

## Current decision and limitations

- Approved native dependency: **llama.cpp** at pinned commit `b580dc116e822c85138c7dfcfc396ec60645cb23`.
- Android implementation includes private GGUF import, signature/path checks, explicit model load, conservative memory preflight, and a local multi-turn chat panel.
- The standardized local coder for Python/GitHub workflows is **Qwen2.5-Coder 1.5B**. The Android candidate is Qwen2.5-Coder 1.5B Q4_K_M GGUF only after its artifact provenance, Android import ceiling, RAM preflight, and Vivo Y16 runtime compatibility are validated. The current 700 MiB import ceiling excludes this 1.5B artifact, so Android model loading remains blocked; no 0.5B fallback is retained.
- Verified Android inference on the owner's device: **no**.
- Verified device performance or memory headroom: **no**.
- Python loopback probe: verifies only the host where the Python command runs.
- Android/Gateway/runner token-stream transport and incremental UI rendering remain part of final integration. The standalone local chat UI already supports cancellation but currently receives completed responses.
- No device benchmark or final owner-authorized `uji` has been performed.

## Official references

- llama.cpp Android guide: https://github.com/ggml-org/llama.cpp/blob/master/docs/android.md
- llama.cpp Android build guide: https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md
- llama.cpp license: https://github.com/ggml-org/llama.cpp/blob/master/LICENSE
- MLC LLM Android guide: https://llm.mlc.ai/docs/deploy/android.html
- MLC LLM license: https://github.com/mlc-ai/mlc-llm/blob/main/LICENSE
- Google AI Edge / LiteRT: https://developers.googleblog.com/en/smaller-apps-and-faster-gpu-inference-with-litert-in-google-play-services/
