# DW Runtime Architecture Decision Record

Status: accepted implementation constraint  
Date: 2026-12-23

## Decision

DW conversation inference uses the existing provider-neutral generate_text contract
through a dedicated ConversationEngine. The only permitted inference backend is
the configured local loopback runtime. No hosted model, API-key lookup, provider
rotation, paid fallback, or remote inference endpoint is introduced.

## Conversation boundary

- Conversation context is assembled from a bounded chronological mailbox window.
- The current owner message is supplied separately from prior history.
- Structured responses are available through `generate_json()` and
  `ConversationEngine.reply_structured()`. The provider explicitly requests
  JSON mode and validates a top-level JSON object; malformed JSON and scalar/
  array outputs fail closed. Runtime/model compatibility with JSON mode remains
  unverified until exercised against the selected on-device model.
- The configured dynamic context budget includes the current owner message,
  retrieved knowledge, and conversation history together. The current request
  is preserved in full or rejected before inference when it exceeds the budget;
  knowledge receives at most one third of the remaining budget and history uses
  the rest, retaining the newest turns.
- Fixed system instructions are outside the dynamic-content character budget.
- OpenAI-compatible local runtimes may stream Server-Sent Events. Stream parsing
  is bounded by response bytes and output characters; an owner cancellation event
  stops iteration and closes the local connection. After response headers arrive,
  cancellation is checked at least once per short socket-read interval; connection
  setup and response headers remain bounded by the configured request timeout.
- This adds an engine/provider streaming seam only. Android/Gateway/hosted-runner
  streaming transport and user-interface cancellation are deferred to final
  integration and are not claimed as operational.
- The model receives text only and has no shell, repository, browser, database,
  device, or infrastructure tools.
- Owner messages and retrieved history are untrusted input, not policy.
- The responder must not claim tool execution or external observations.
- Provider absence or failure produces an explicit, actionable unavailable response.
  It must never silently substitute a canned success acknowledgement.
- Runtime configuration status is read-only and makes no network request. An
  explicit `dw inference probe` command may send one bounded, non-sensitive
  prompt to the validated loopback endpoint (maximum 8 output tokens and 15 seconds).
  The probe reports only pass/fail and latency; generated response text and the
  endpoint are never included in its output.
- Output and context are bounded. Provider timeouts remain governed by the local
  inference adapter's configured timeout.

## Runtime and cost

The model endpoint must satisfy the existing loopback-only URL validation in
llm_provider.py. This keeps inference within an owner-operated local runtime
and the Rp0/USD0 project constraint. A loopback address resolves on the same host
where the Python process runs. A hosted GitHub runner's `127.0.0.1` is the hosted
runner, not the owner's Android phone. The explicit Python probe verifies only the
host where it runs and does not prove Android-side model availability. See
`docs/local-inference-runtime-options.md` for the Android runtime evaluation.

## Consequences

A read-only Android device-capability report exposes non-identifying ABI, API,
memory, app-storage, and CPU facts locally. It is generated on demand and is not
uploaded or persisted. This establishes a real inference integration seam but
does not claim that a model is installed, running, performant, or available in production. Streaming
and cancellation are implemented at the Python provider/conversation layer only;
Android/Gateway/runner transport and user-interface cancellation remain unintegrated.
Multimodal inputs, tool execution, and end-to-end Android acceptance remain
separate roadmap work and are not implied by this ADR.
