# GGUF local inference bootstrap

Use this Codespaces path when the Ollama Registry and Hugging Face domains
cannot be resolved. It consumes the official artifact from
`.github/workflows/dw-model-relay.yml` and runs inference locally through
llama.cpp.

## Prepare and run

1. Open **Actions → DW Official Model Relay** in the repository.
2. Select **Run workflow** on `main`, then wait for a successful run.
3. In the Codespaces terminal, use the GitHub CLI to download the short-lived artifact directly into a private temporary directory. This avoids uploading the model through a separate HTTP receiver:

```bash
mkdir -p "$HOME/.cache"
ARTIFACT_DIR="$(mktemp -d "$HOME/.cache/dw-model-relay.XXXXXX")"
RUN_ID="$(gh run list --workflow dw-model-relay.yml --branch main --limit 20 --json databaseId,status,conclusion,event --jq '[.[] | select(.status == "completed" and .conclusion == "success" and .event == "workflow_dispatch")][0].databaseId // empty')"
test -n "$RUN_ID" || { echo "No successful model-relay run found; dispatch DW Official Model Relay on main first." >&2; exit 2; }
gh run download "$RUN_ID" --name dw-qwen05b-gguf --dir "$ARTIFACT_DIR"
bash scripts/prepare_gguf_local_inference.sh "$ARTIFACT_DIR"
```

If the artifact has expired (retention is one day), run the manual relay workflow again and repeat the download commands. The model stays in Codespaces; no Android upload or public port is needed.

## Safety and verification

- Requires Linux x86_64, 1.5 GiB available RAM and 1 GiB free disk.
- Selectively extracts the expected model and checks SHA-256 against the
  provenance manifest; it does not unpack arbitrary ZIP paths.
- Downloads the pinned official llama.cpp CPU release `b13683` and verifies
  its SHA-256 before extraction.
- Runs only on `127.0.0.1:11436`, with a 2,048-token context, one slot and
  bounded CPU threads.
- Uses DW's existing loopback-only OpenAI-compatible provider and runs the
  real one-request `scripts/dw_local_acceptance.py` harness.
- Stops its own server on failure or low-memory abort. On PASS it leaves the
  server running and records its PID/log under `~/.dw-llama-local/`.

No cloud inference, external fallback, mailbox runner, owner database, Android
runtime, or production service is used. The model/runtime remain under the
Codespaces home directory and are not committed.

A PASS proves the local request/response and isolated durability gates on this
Codespaces host. It does not prove broad coding quality or accept any other
roadmap phase.
