# DW Local Runtime Acceptance

This procedure proves one real Python conversation request/response against an
already-installed local model and checks persistence/recovery using isolated
SQLite databases. It is designed for Phase 0/1 integration evidence.

## Hard boundaries

- The inference adapter accepts only an explicit HTTP loopback endpoint.
- No hosted provider, API key, cloud fallback, or paid service is used.
- The acceptance harness itself does not install a model or download weights.
  The separate, owner-invoked bootstrap script below can install the official
  Ollama runtime and one fixed local model; it never enables DW Terminal Runner.
- Run it on the same machine/container where the local model server listens.
  `127.0.0.1` is local to that process environment; a GitHub-hosted runner
  cannot reach a Codespaces or Android loopback service.
- The test writes only to a newly created temporary directory. It does not
  read, migrate, or modify the owner's existing memory, task ledger, or mailbox.
- This does not prove Android native inference or Android↔Gateway transport.

## Architecture decision: Python/Codespaces versus Android-local inference

Phase 0 requires real inference in the GitHub/Codespaces runtime. The supported
path for that gate is the Python local adapter in `llm_provider.py`, using an
already-running OpenAI-compatible chat-completions server bound to loopback.
Ollama's local OpenAI-compatible endpoint is the documented reference
configuration. The Python adapter rejects non-loopback URLs and redirects,
does not send an Authorization header, and has no hosted-provider fallback.

The endpoint is local to the Python process environment. In Codespaces,
`127.0.0.1` means the Codespaces container/VM; it does not refer to the
owner's Android phone. A model running only inside an Android app therefore
cannot satisfy the Phase 0 Codespaces inference gate.

The Android application has a separate on-device implementation:
`LlamaCppLocalInferenceEngine` loads an owner-selected GGUF file through
the pinned llama.cpp JNI CPU runtime. The Local Model panel's conversation is
currently an isolated on-device chat; it does not act as a Python
`llm_provider` endpoint and does not return inference results into the
Codespaces DW conversation/mailbox. It is therefore valid Android-local
inference functionality, but not evidence for the Phase 0 Codespaces
request/response gate. Android/device integration remains in the final
device acceptance campaign as required by the roadmap.

The current Android implementation also has explicit compatibility limits:
arm64-v8a, Android API 26+, owner-imported GGUF in app-private storage,
a 768 MiB import cap, CPU-only inference, 512-token context, two native
threads, and a maximum 128 generated tokens. Device RAM is checked before
loading using a conservative estimate; passing that estimate is not a
guarantee that a particular model will run. The application does not download
model weights. Do not assume an arbitrary model already installed in another
Android application can be accessed or imported; it must be available as an
owner-selected GGUF file.

**Phase 0 configuration decision:** use an already-installed model exposed by
a loopback OpenAI-compatible endpoint in the same Codespaces runtime. Keep the
Android GGUF path separate until the final device integration campaign. Do not
open a phone inference server to the public internet or weaken the Python
loopback restriction as a shortcut. A future Android-to-DW inference bridge
would require its own explicit, authenticated pull protocol and dedicated
contract/recovery tests; it is not implemented by the current mailbox.

## One-time Codespaces model preparation

For the Phase 0 smoke test, the selected starter model is
`qwen2.5-coder:1.5b-instruct-q5_0` (about 1.1 GB, Apache-2.0). It is a small
coding-focused model chosen to limit the initial download and memory footprint;
it is a transport smoke-test model, not a claim of production coding quality.

From the repository root in a Linux x86_64 Codespace, run:

```bash
bash scripts/prepare_local_inference.sh
```

The script checks for at least 4 GiB free disk and 3 GiB available RAM before
installing/downloading anything. If Ollama is absent, it uses the official
Ollama Linux installer. It starts Ollama bound to `127.0.0.1`, downloads only
the fixed model above, sets the DW loopback environment variables, and runs
the existing acceptance harness once. The model server log is written to
`~/ollama-dw-local.log`. The model and Ollama runtime remain in the Codespaces
environment after the test so a restart is not needed for the same session.
No cloud model, hosted inference, API key, or fallback is configured.

If the resource check fails, the script stops before installing or pulling the
model. If installation or model download fails, it stops without switching to
another provider. The bootstrap currently supports Linux x86_64 Codespaces.

## Configure an existing local model

The Python adapter expects an OpenAI-compatible chat-completions endpoint.
For an already-installed local Ollama model, the usual endpoint is:

```bash
export DW_LOCAL_MODEL_URL=http://127.0.0.1:11434/v1/chat/completions
export DW_LOCAL_MODEL='<exact-installed-coder-model-tag>'
```

Use the exact model tag reported by the local model server. Do not use a
placeholder literally. The conversation smoke test needs the coder model only.
The independent coding reviewer additionally requires a different model:

```bash
export DW_REVIEW_LOCAL_MODEL='<different-installed-reviewer-model-tag>'
```

The bootstrap selects only the fixed starter model above. For a manually
configured local server, use the exact model tag reported by that server. DW
never substitutes a mock or external provider.

## One-command acceptance run

From the repository root, in the same environment as the local model server:

```bash
python scripts/dw_local_acceptance.py
```

The script sends one real Indonesian request through
`TerminalResponder → ConversationEngine → llm_provider.generate_text`, checks
that the returned backend identity is exactly `local`, and verifies that the
request and response survive reopening the SQLite mailbox.

It then checks:
- Engineering Memory append, close/reopen, event retrieval, and hash-chain
  verification.
- Task Ledger registration/start, stale-lease recovery, persisted retry, and
  evidence-bound completion after reopening the database.
- Terminal crash recovery when a reply was persisted but the source message
  was not yet acknowledged; the existing reply must be reused without another
  model inference.

The script prints JSON only. It does not print the conversation text, endpoint,
or credentials. A `PASS` means the local model actually answered and the
isolated persistence checks passed. `BLOCKED` means configuration or local
inference was unavailable. `FAIL` means a check ran and did not meet its
assertion. Preserve the output as acceptance evidence without adding private
conversation content to a public commit.

## Multi-turn local conversation acceptance

The separate `scripts/dw_multiturn_acceptance.py` harness sends two consecutive
owner messages through `TerminalMailbox → TerminalResponder → ConversationEngine
→ local loopback inference`. The second message asks the model to recall a
unique marker supplied in the first turn. The harness verifies:
- Both turns were processed and both replies were delivered.
- Exactly two inference calls used backend `local` and the expected configured model.
- The second prompt contains both the first-turn marker and the first reply.
- The second response actually recalls the marker rather than echoing the question.
- The isolated mailbox history contains both owner messages and both replies.

The expected model defaults to the configured `DW_LOCAL_MODEL`; a dedicated
benchmark workflow can override it with `DW_MULTITURN_EXPECTED_MODEL`.
The GitHub local-inference acceptance workflow runs this after the one-turn
memory/task-ledger/recovery harness. The separate coding-capability benchmark
is gated to explicit manual workflow dispatch and is not run by ordinary PR
validation. GitHub Actions run [#51950572122](https://github.com/denzumaru9/dw/actions/runs/51950572122)
completed with `PASS` on 2026-12-26 using
`qwen2.5-coder:1.5b-instruct-q5_0`: two local inference calls, two processed
turns, four history rows, both replies delivered, and the synthetic marker
`DW-ORBIT-7319` recalled exactly on turn two. This proves multi-turn recall on
that GitHub-hosted Linux runner only; it does not prove Codespaces persistence,
Android inference, or production mailbox operation.

## Limits of this evidence

- Task recovery uses an expired lease timestamp to exercise the recovery
  transition; it does not kill/restart the DW process.
- SQLite close/reopen verifies persisted state in the same host environment;
  it is not a backup/restore or power-loss drill.
- The one prompt is a transport/runtime smoke test, not a model-quality
  benchmark.
- Full operational acceptance still requires process-level restart testing,
  owner-approved live Codespaces runtime evidence, and the later Android/device
  acceptance campaign.
