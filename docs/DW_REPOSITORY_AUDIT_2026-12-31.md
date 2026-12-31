# DW Repository-Wide Audit — 2026-12-31

**Audited repository:** `denzumaru9/dw`  
**Baseline:** `main` at `c8ac0c41eebfdeb1ffdd8044b92f1066b94b14f5`  
**Repository snapshot:** 562 tracked file entries; public repository; Python is the primary active runtime.  
**Scope:** repository tree, Python composition and capability inventory, provider/model adapters, model relay and inference workflows, multimodal pipeline, Android/Kotlin/native source, roadmap metadata, and the documentation surfaces that describe those systems.

## Executive result

DW has a broad Python engineering runtime with a single Runtime composition root and Unified Brain control plane. The latest merged capability expansion (PR #309) added deterministic mechanical SI calculations and read-only historical market statistics and bound both into Unified Brain. The repository also contains model-backed local inference, optional explicit Inferway inference, local multimodal adapters, memory/task lifecycle, repository intelligence, validation, and evidence/recovery systems.

The principal documentation risk is **status conflation**: a model profile or native source file has sometimes been described as if it were installed, wired into the runtime, or accepted. This audit separates those states in [DW Model Catalog](DW_MODEL_CATALOG.md).

## Runtime and architecture findings

- Python composition root: `dw_engine/runtime.py`; policy/capability control plane: `dw_engine/brain/controller.py`.
- `dw_engine/integration.py` is a repository component inventory, not proof that every optional dependency or model is installed.
- Terminal remains the single user-facing communication surface; Brain and specialist capabilities are behind the existing runtime.
- Core domains include repository discovery/graph/impact/context, task planning and lifecycle, execution and toolchains, deterministic validation/evidence, memory/knowledge/recovery, local inference, multimodal processing, research adapters, architecture analysis, SQL migration review, native engineering, and optional training.
- PR #309 is merged at `c8ac0c41eebfdeb1ffdd8044b92f1066b94b14f5`. It adds `mechanical_engineering` and `historical_market_analysis` to the Unified Brain registry and component inventory, with direct and Brain invocation tests.
- Mechanical calculations are bounded educational SI calculations, not certified engineering design. Historical market analysis is descriptive/read-only; no exchange access, trading, wallet, or investment advice is added.
- No duplicate memory database or parallel orchestration framework was added for the capability expansion.

## Capability inventory from `dw_engine/integration.py`

The following is the repository's declared component inventory. Activation describes the boundary required to use a component; it is not a blanket claim that optional executables, remote services, credentials, model files, or device runtimes are currently available.

| Component | Current responsibility | Activation / boundary |
|---|---|---|
| `control_plane` | Unified Brain policy, objectives, orchestration, state | Runtime |
| `runtime_composition` | Python Runtime composition and CLI/workflow entry points | Runtime |
| `conversation_sessions` | Brain-mediated multi-turn conversation and mailbox history | Runtime |
| `repository_intelligence` | Repository inventory, graph, search, impact, context ranking | Runtime |
| `internet_research` | Source discovery, research planning, claim/source verification | Conditional runtime; authenticated search transport |
| `instruction_and_planning` | Goal contracts, problem analysis, structured task planning | Runtime |
| `native_engineering` | Typed-IR proposals, bounded experiments, patch review and evidence-bound benchmarks | Runtime; execution remains gated |
| `native_training` | Local statistical training and optional PEFT/LoRA adapter training | Runtime code; training dependencies/checkpoints are optional |
| `provider_inference` | Local loopback and explicit Inferway provider adapters | Explicit provider selection |
| `coding_engine` | Offline indexing, static source analysis, code extraction | Runtime |
| `mechanical_engineering` | Deterministic SI force/stress/energy/pressure/power calculations | Runtime; educational, not certified design |
| `historical_market_analysis` | Descriptive historical price-series statistics | Runtime; read-only, no trading |
| `reasoning_engine` | Evidence-first diagnosis and structured engineering reasoning | Runtime |
| `algorithm_verification` | Bounded differential/property checks for trusted callables | Runtime; not a security sandbox |
| `architecture_analysis` | Python import graph, cycles, fan-in/fan-out, layer checks | Runtime |
| `sql_migration_review` | Read-only heuristic PostgreSQL migration risk review | Runtime; not database execution |
| `knowledge_retrieval` | Curated technical and Owner-approved local knowledge retrieval | Runtime |
| `request_understanding` | Intent classification and structured clarification | Runtime |
| `execution_and_toolchains` | Confined patch execution and isolated worktrees | Explicit authorization |
| `validation_and_assurance` | Language validation, quality gates, evidence/review coverage | Runtime |
| `memory_and_knowledge` | Hash-chained journal, task ledger, encrypted knowledge, backup and opt-in sync | Runtime plus explicit sync |
| `recovery_and_evolution` | Bounded recovery and evidence-gated evolution | Runtime |
| `github_coordination` | PR planning and GitHub operations | Explicit GitHub action |
| `terminal_and_android` | Authenticated mailbox, Terminal runner and Android client transport | Device or manual/event workflow |
| `hosted_memory_services` | Cloudflare gateway and memory service | External service; not model inference |
| `operations_and_identity` | Local health, diagnostics, identity | Runtime |
| `media_processing` | Consent/digest-gated PDF, image, audio and video intake | Runtime; model/executable readiness is modality-specific |
| `roadmap_integrity` | Read-only roadmap, queue, authorization and acceptance consistency checks | Runtime |
| `self_model_introspection` | Read-only self-description from identity and capability contracts | Runtime |

The capability registry and component inventory are separate evidence surfaces: a declared component, Brain descriptor, bound handler, healthy local prerequisite, and successful end-to-end operation are different states. For example, a provider adapter may be implemented while its selected model is rate-limited; multimodal source may exist while the model files are absent; and Android JNI source may exist while Gradle/Core composition is missing.

## Provider and model findings

1. Python local inference is the default and requires an explicit local loopback URL and model identifier. The model is not bundled with the source tree.
2. Inferway is an explicit optional provider adapter, not a fallback. The configured default model identifier is Qwen4 35B-A3B Uncensored. The latest recorded live acceptance in the repository evidence returned HTTP 429 before the request lifecycle completed; do not report this model as currently accepted.
3. Cloudflare Workers AI is historical/removed. Cloudflare gateway and memory services are not inference providers.
4. `gemini_runner.py` is a legacy runner filename, not a Google Gemini integration.
5. Qwen2.5-Coder 0.5B, Qwen2.5-Coder 1.5B, Qwen2.5 1.5B Instruct, and Qwen2.5-Coder 3B profiles exist in the model relay/benchmark code. Their quantizations, hosting modes, and acceptance states differ; see the catalog.
6. Whisper base multilingual and SmolVLM-500M are documented local multimodal model profiles. They require separately provisioned local model files and real acceptance. OCR/TTS processors are not generative language models.
7. Android has Kotlin/C++/JNI/CMake llama.cpp source, but it is not yet a complete app inference integration: Gradle CMake wiring and Core provider binding are absent, and no Vivo Y16 model acceptance exists.

## Android status correction

The current tree contains:
- `LocalInferenceProvider.kt`
- `LlamaCppInferenceProvider.kt`
- `LocalModelManager.kt`
- `android/app/src/main/cpp/CMakeLists.txt`
- `android/app/src/main/cpp/llama_jni.cpp`

However:
- Gradle does not declare native CMake build integration.
- `DwCoreRuntime.kt` does not bind/instantiate the llama.cpp provider.
- The generic provider file still includes an unavailable placeholder.
- The importer requires a user-selected GGUF and limits it to 700 MiB.
- No native build, actual Android model load, local generation, or Vivo Y16 acceptance is established by this audit.

The old Android llama.cpp status-correction document said the JNI source was absent on 2026-12-28. That statement is now stale because the source files have since appeared in the current tree. The revised document now records source presence separately from runtime integration and device acceptance.

## Roadmap state observed

From `roadmap_execution.json` and `roadmap_evidence.json`:

- Phase 0: COMPLETE and Owner-accepted (19/19 manual checklist).
- Phases 1–6: implementation complete; formal acceptance remains pending.
- Phase 7: active Python engine integration.
- Phases 8–9: in progress.
- Phase 10: optional ChatGPT-DW bridge workstream complete; it is not an accepted roadmap phase.
- Phases 11–13: planned; Android is Phase 13 and is not in the current implementation queue.
- `accepted_phases` remains `[0]`. This audit does not change acceptance state.

Phase 7 still requires its remaining end-to-end Terminal coding-request integration and evidence. The capability expansion merge does not close Phase 7.

## Documentation inconsistencies corrected in this batch

- README: corrected provider wording, Terminal Runner trigger description, stale roadmap references, and linked the canonical model catalog/audit.
- ROADMAP: recorded PR #309 and the model catalog; retained implementation-vs-acceptance distinctions.
- `roadmap_execution.json`: refreshed merge-history metadata through PR #309 and recorded the already-granted narrow Owner Terminal coding scope. This documents existing authorization; it does not expand privileges or change the phase queue, implementation state, or accepted phases.
- Android llama.cpp document: corrected old “source absent” wording to current source-present/build-and-runtime-not-wired status.
- Workers AI document: clarified that Cloudflare Workers AI is removed, while explicit Inferway is still an optional Python provider; corrected Terminal Runner event-driven status.
- Engineering status: explicitly marked its 2026-12-24 contents historical and pointed to the current model catalog.

## Validation and boundaries

- The latest merged PR #309 had all configured checks green on its final head; deploy check was skipped.
- The full Python regression had passed 1,093 tests with 8 skipped on the validated capability-expansion revision. Do not interpret skipped tests as passes.
- This audit is a source/documentation audit, not a fresh execution of every runtime, live provider, multimodal model, Android NDK build, or physical-device acceptance.
- No secrets, credentials, authorization policies, CI privileges, production settings, deployment targets, or paid infrastructure were changed.
- No model weights or private model artifacts were added to the repository.
