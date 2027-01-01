# GGUF local inference bootstrap

Use this Codespaces path when the Ollama Registry and Hugging Face domains
cannot be resolved. It consumes the official artifact from
`.github/workflows/dw-model-relay.yml` and runs inference locally through
llama.cpp.

## Prepare and run

1. Open **Actions → DW Official Model Relay** in the repository.
2. Select **Run workflow** on `main`, then wait for a successful run.
3. Download the `dw-qwen15b-gguf` artifact ZIP from that run.
4. Upload the ZIP into the Codespaces workspace root. Do not commit it.
5. Run:

```bash
bash scripts/prepare_gguf_local_inference.sh ./dw-qwen15b-gguf.zip
```

The script also accepts the extracted artifact directory.

## Safety and verification

- Requires Linux x86_64, 3 GiB available RAM and 4 GiB free disk.
- Selectively extracts the Qwen2.5-Coder 1.5B Q4_K_M model and checks SHA-256 against the
  provenance manifest; it does not unpack arbitrary ZIP paths.
- Downloads the pinned official llama.cpp CPU release `b13683` and verifies
  its SHA-256 before extraction.
- Runs only on `127.0.0.1:11436`, with a 8,192-token context, one slot and
  bounded CPU threads.
- Uses DW's existing loopback-only OpenAI-compatible provider and runs the
  real one-request `scripts/dw_local_acceptance.py` harness.
- Stops its own server on failure or memory guard abort. On PASS it leaves the
  server running and records its PID/log under `~/.dw-llama-local/`.

No cloud inference, external fallback, mailbox runner, owner database, Android
runtime, or production service is used. The model/runtime remain under the
Codespaces home directory and are not committed.

A PASS proves the local request/response and isolated durability gates on this
Codespaces host. It does not prove broad coding quality or accept any other
roadmap phase.
