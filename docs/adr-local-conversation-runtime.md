# DW Runtime Architecture Decision Record

Status: accepted implementation constraint  
Date: 2026-12-23

## Decision

DW conversation inference has two explicitly separate adapters:

1. The existing Python provider may connect only to a configured local loopback runtime on the same host where the Python process runs.
2. Android now has a native, CPU-only llama.cpp integration boundary behind Kotlin `LocalInferenceEngine`, built from a pinned upstream commit and called through JNI.

Neither adapter may silently fall back to a hosted model, API-key lookup, provider rotation, paid service, or remote inference endpoint. The Android engine does not contact the Python loopback provider.

## Android runtime boundary

- llama.cpp source is pinned to commit `b580dc116e822c85138c7dfcfc396ec60645cb23`.
- The Android build compiles the upstream native core with NDK `27.2.12479018` and CMake `3.22.1`.
- The initial packaged ABI is `arm64-v8a`; the app minSdk remains 26, including Android API 31.
- JNI exposes explicit model load, bounded generation, cancellation, and release.
- The Kotlin engine accepts only a non-empty GGUF file with a valid magic signature located directly inside the app-private `files/models` directory.
- CPU-only, 512-token context, two threads, 12,000-byte prompt limit, and maximum 128 generated tokens and 8,192 UTF-8 response bytes are conservative integration defaults, not measured device recommendations.
- Owner-selected GGUF import UI is implemented with Android's document picker, bounded private copy, no broad storage permission, no overwrite, GGUF signature validation, a displayed SHA-256 fingerprint, and no download.
- Model load is a separate explicit action guarded by API/ABI, low-memory, and conservative available-RAM preflight.
- A local chat panel is available before Gateway login; it keeps a bounded in-memory multi-turn history (1,400-byte prompt budget, 500-byte current message, up to two prior turns), offers explicit cancellation with a distinct cancelled result, clears context when the model changes/unloads, and has no network/tool access. The history is not yet persisted.
- Native source retrieval during build is pinned; no model weights are fetched or bundled.

## Conversation boundary

- Conversation context is assembled from a bounded chronological mailbox window.
- The current owner message is supplied separately from prior history.
- Structured responses are available through `generate_json()` and `ConversationEngine.reply_structured()`. The provider explicitly requests JSON mode and validates a top-level JSON object; malformed JSON and scalar/array outputs fail closed. Runtime/model compatibility with JSON mode remains unverified until exercised against the selected on-device model.
- The Android local engine also exposes `generateStructured()` using the pinned upstream `grammars/json.gbnf` grammar and validates the returned top-level object; the local chat UI offers a dedicated JSON action. It does not yet enforce caller-supplied JSON schemas; on-device model behavior remains unverified.
- The configured dynamic context budget includes the current owner message, retrieved knowledge, and conversation history together. The current request is preserved in full or rejected before inference when it exceeds the budget; knowledge receives at most one third of the remaining budget and history uses the rest, retaining the newest turns.
- Fixed system instructions are outside the dynamic-content character budget.
- OpenAI-compatible local runtimes may stream Server-Sent Events. Stream parsing is bounded by response bytes and output characters; an owner cancellation event stops iteration and closes the local connection. After response headers arrive, cancellation is checked at least once per short socket-read interval; connection setup and response headers remain bounded by the configured request timeout.
- Android JNI generation currently returns a bounded completed string rather than streaming tokens to the UI. The local chat UI exposes cancellation; cancellation is checked between generated tokens and generation has a 120-second deadline, while native model load and prompt prefill are not interruptible yet.
- Android/Gateway/runner token-stream transport remains deferred to final integration. The standalone local chat UI supports cancellation but currently receives completed responses rather than incremental token streaming.
- The model receives text only and has no shell, repository, browser, database, device, or infrastructure tools.
- Owner messages and retrieved history are untrusted input, not policy.
- The responder must not claim tool execution or external observations.
- Provider absence or failure produces an explicit, actionable unavailable response. It must never silently substitute a canned success acknowledgement.

## Runtime and cost

The project remains Rp0/USD0. The pinned native source is fetched at build time from its upstream Git repository; model weights are never fetched by the build. A loopback address resolves on the same host where the Python process runs. A hosted GitHub runner's `127.0.0.1` is the hosted runner, not the owner's Android phone. The explicit Python probe verifies only the host where it runs and does not prove Android-side model availability.

## Consequences

The Android app now has an explicit owner-driven model import/load and local chat path. The final consolidated validation on PR #56 head `dfb1c37c0e8c8d3a3f13e0cc65400e2035b0710f` passed Android unit tests, native APK build, Standalone Engineering, and Memory Service CI. This validates source/build/test integration only; model load, generation, performance, memory headroom, cancellation on-device, and offline behavior remain unverified until owner-device acceptance with the selected model after the explicit `uji` command. See `docs/android-llama-cpp-integration.md`.
