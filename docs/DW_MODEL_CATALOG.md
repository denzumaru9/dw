# DW Model Catalog

**Audit baseline:** `main` at `c8ac0c41eebfdeb1ffdd8044b92f1066b94b14f5` (2026-12-31).  
**Purpose:** distinguish model/provider source support, runtime wiring, artifact availability, and successful acceptance. A model name in a workflow or document is not proof that its weights are installed or that its task quality passed.

## Status vocabulary

- **Integrated adapter** — DW has code that can call the provider/runtime.
- **Profile supported** — model identity and artifact/provenance are described in code or a workflow.
- **Runtime-tested** — a real inference request completed in a named environment.
- **Task-quality accepted** — generated/recognized output passed the intended task acceptance suite.
- **Not integrated / pending** — candidate or source exists, but required composition/build/runtime/device evidence is missing.

## Python text inference

DW Python uses one explicitly selected provider at a time through `dw_engine/inference.py`, `llm_provider.py`, and `inferway_provider.py`. The default is local loopback. Inferway is available only when explicitly selected with `DW_CODING_PROVIDER=inferway` and a valid `INFERWAY_API_KEY`. There is no provider rotation or automatic fallback. HTTP 402 is a hard stop; retry behavior is bounded.

| Model / profile | Source and configuration | Integration status | Acceptance / limits |
|---|---|---|---|
| Qwen2.5-Coder 0.5B Instruct, GGUF Q2_K | `scripts/dw_hosted_gguf.py`, variant `0.5b`; official repo `Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF`; private destination `denzumaru9/dw-qwen25-coder-05b-q2k` | Profile supported; `dw-private-gguf-acceptance.yml` supports manual `publish-and-test` and `test-hosted`; usable through local OpenAI-compatible loopback | Small local/relay profile. Model availability is environment-specific. Historical 0.5B algorithm attempt did not pass the coding-quality acceptance. Private hosting and runtime smoke are not task-quality acceptance. |
| Qwen2.5-Coder 0.5B Instruct, Ollama Q4_K_M | `scripts/prepare_low_memory_local_inference.sh` | Low-memory smoke-test profile supported | Intended for a single transport/runtime smoke request, not coding-quality acceptance. Do not conflate this quantization with the Q2_K GGUF relay profile. |
| Qwen2.5-Coder 1.5B Instruct, Ollama Q5_0 | `scripts/prepare_local_inference.sh`; Terminal Runner workflow selects `qwen2.5-coder:1.5b-instruct-q5_0` | Integrated in the Python local-inference workflow and event-driven Terminal Runner configuration | Historical one-turn and multi-turn local runtime acceptance passed on GitHub-hosted runners. This proves runtime/context behavior, not broad coding quality or physical Android operation. |
| Qwen2.5-Coder 1.5B Instruct, GGUF Q4_K_M | `scripts/dw_hosted_gguf.py`, variant `1.5b`; private repository `denzumaru9/dw-qwen25-coder-15b-q4km` | Profile supported; private artifact fetch and SHA-256 verification configured in the manual 1.5B benchmark workflow | The workflow's historical model-hosting/runtime setup passed. The recorded coding benchmark was cancelled while the high-level algorithm test began; multi-language coding acceptance was not reached. Not task-quality accepted. |
| Qwen2.5-1.5B Instruct, GGUF Q4_K_M | Variant `1.5b-instruct`; `docs/QWEN25_15B_INSTRUCT_INTEGRATION.md` | Optional profile supported by the relay; distinct from the Coder checkpoint | Comparative real-Brain and task-suite acceptance remains pending. Not the default. |
| Qwen2.5-Coder 3B Instruct, GGUF Q4_K_M | Variant `3b`; pinned upstream revision and SHA-256 in `scripts/dw_hosted_gguf.py`; manual workflow `dw-qwen-3b-pr-benchmark.yml` | Pinned candidate/profile and benchmark harness exist | Workflow job is branch-gated to `feature/algorithm-mastery-foundation`; this is not the default main runtime. Do not report it as accepted without a completed run on that branch and inspected evidence. Its configured license label is `qwen-research`; verify the upstream terms before redistribution. |
| Qwen4 35B-A3B Uncensored via Inferway | `DW_INFERWAY_MODEL=qwen/qwen4-35b-a3b-uncensored`; `inferway_provider.py`; `dw-inferway-acceptance.yml` | **Provider adapter integrated; model explicitly selectable** | Latest recorded live acceptance in the repository evidence returned HTTP 429 before completion. Authentication/completion/streaming/self-coding must be re-proven by a successful live run. No fallback to paid or other providers. Free quota is not guaranteed availability. |

### Provider names that are not model integrations

- `gemini_runner.py` is a legacy module/file name for DW's coding runner. It calls the configured DW provider through `llm_provider`; it does **not** establish a Google Gemini model adapter.
- Cloudflare Workers AI, including the historical `@cf/zai-org/glm-4.7-flash` route, has been removed from the DW inference runtime. Cloudflare is a gateway/mailbox/memory service, not the current model host.
- Ollama is an optional local model server/runtime used by some scripts/workflows; it is not a separate DW model provider. DW talks to its OpenAI-compatible loopback endpoint.
- llama.cpp is an inference runtime, not a model.

## Python multimodal models and local processors

| Capability | Model/runtime | DW integration status | Acceptance boundary |
|---|---|---|---|
| Speech-to-text (Indonesian) | whisper.cpp with Whisper **base multilingual** (`ggml-base.bin`); optional tiny multilingual profile | Local STT adapter and bootstrap/acceptance harness are present; model path is supplied through `DW_WHISPER_MODEL_PATH` | Model file and whisper.cpp binary must exist in the execution environment. Real audio acceptance is required; repository source alone does not prove that the model is installed or accepted. |
| Image understanding | llama.cpp multimodal server + SmolVLM-500M-Instruct Q8_0 GGUF and matching mmproj GGUF | Local VLM adapter/configuration and acceptance harness are present | Both GGUF files and the local server are required. A real image-understanding acceptance must pass; configured endpoint alone is not readiness. |
| Image OCR | Tesseract language data + Pillow | Processor integration present | OCR is text extraction, not semantic image understanding. |
| PDF | pypdf | Bounded local text extraction integrated | Scanned-PDF OCR is not claimed by this processor. |
| Video | FFmpeg frame sampling + Tesseract | Bounded frame sampling/OCR integration present | Samples at most eight frames; not full semantic video understanding. |
| Text-to-speech | eSpeak NG | Local synthesis adapter present | eSpeak is a speech engine, not a generative language model. |

See `docs/MULTIMODAL_LOCAL_RUNTIME.md`. The model paths are external local artifacts; model weights are not committed to this repository.

## Android / Kotlin model status (Phase 13)

The Android tree contains a provider interface, a Qwen2-family llama.cpp JNI implementation, a GGUF import/preflight manager, CMake source pinned to llama.cpp commit `7b923e60af99239b876f33c192b736623ab573cf`, and native C++ source. The JNI code checks the GGUF architecture for `qwen2` and the expected ChatML template.

**This is source-level implementation only, not a usable Android model integration yet:**

- `android/app/build.gradle.kts` does not currently declare `externalNativeBuild` / CMake wiring.
- `DwCoreRuntime.kt` does not instantiate or bind `LlamaCppInferenceProvider`; the deterministic Core route explicitly does not load a model.
- `LocalInferenceProvider.kt` still provides an unavailable placeholder implementation.
- The model manager caps imports at 700 MiB and requires explicit user-selected GGUF import; no model is bundled or automatically downloaded.
- No exact Android GGUF has been accepted on Vivo Y16. Native compilation, load, generation, cancellation, memory pressure, and device performance remain unverified.

Therefore **no named model is currently accepted as integrated/operational in the Android app**. Qwen2.5 0.5B GGUF is the closest candidate class under the current size/architecture limits, but it remains a candidate until the Android build and device gates pass. The 1.5B GGUF profiles exceed the current 700 MiB import ceiling.

See `docs/android-llama-cpp-integration.md`, `docs/PHONE_FIRST_ARCHITECTURE.md`, and `docs/PHASE13_VIVO_Y16_DEVICE_ACCEPTANCE.md`.

## Training

DW contains an optional local training/adapter pipeline using PyTorch, Transformers, PEFT, and Accelerate (`requirements-training.txt`, `dw_training/`). This is training infrastructure, not evidence that a named foundation model has been trained, fine-tuned, promoted, or integrated as an inference default. A specific base checkpoint and adapter need their own provenance and acceptance record.

## Rules for changing this catalog

1. Record exact upstream model ID, immutable revision, file name, quantization, license, file size, and SHA-256.
2. Separate source/profile support from artifact availability in each environment.
3. Separate runtime round-trip from task-quality acceptance.
4. Record the actual runtime, host/device, context, output cap, and no-fallback setting.
5. Do not claim Android readiness from Python or GitHub-hosted runner evidence.
6. Never commit model weights, provider keys, or private model contents.
