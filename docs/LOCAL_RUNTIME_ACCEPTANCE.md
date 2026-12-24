# DW Local Runtime Acceptance

This procedure proves one real Python conversation request/response against an
already-installed local model and checks persistence/recovery using isolated
SQLite databases. It is designed for Phase 0/1 integration evidence.

## Hard boundaries

- The inference adapter accepts only an explicit HTTP loopback endpoint.
- No hosted provider, API key, cloud fallback, or paid service is used.
- This procedure does not install a model, download weights, start a model
  server, or enable DW Terminal Runner.
- Run it on the same machine/container where the local model server listens.
  `127.0.0.1` is local to that process environment; a GitHub-hosted runner
  cannot reach a Codespaces or Android loopback service.
- The test writes only to a newly created temporary directory. It does not
  read, migrate, or modify the owner's existing memory, task ledger, or mailbox.
- This does not prove Android native inference or Android↔Gateway transport.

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

No model is selected, downloaded, or updated by DW. If no suitable model is
already available, stop and report BLOCKED rather than substituting a mock or
external provider.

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
