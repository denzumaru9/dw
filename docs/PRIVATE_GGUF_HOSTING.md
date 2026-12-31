# Private GGUF Hosting and Cloud Acceptance

**Current status (2026-12-31):** this document describes the active **0.5B** private GGUF workflow `.github/workflows/dw-private-gguf-acceptance.yml`, which still supports manual `publish-and-test` and `test-hosted` modes on `main`. The separate **1.5B** benchmark workflow `.github/workflows/dw-qwen-15b-benchmark.yml` is fetch-only and does not publish or mutate its private Hugging Face repository. Both are on-demand ephemeral-runner workflows, not permanent inference endpoints. Model hosting/runtime success does not prove coding-quality acceptance.

> See [DW Model Catalog](DW_MODEL_CATALOG.md) for the per-variant model and acceptance matrix. Follow only the workflow that matches the selected model variant; never infer that the 1.5B fetch-only behavior applies to this 0.5B workflow.
Purpose: keep the Qwen GGUF in private persistent storage and run real DW acceptance on a hosted GitHub runner, without opening Codespaces or depending on a Chrome session.

## What this provides

- A private Hugging Face model repository, created automatically by the workflow.
- The official Qwen GGUF is downloaded from its upstream repository at one immutable revision, with its license, model card, file size, and SHA-256 recorded.
- The workflow uploads the model to the private repository, downloads it back, and verifies the stored copy before inference.
- A standard GitHub-hosted Ubuntu runner starts the pinned llama.cpp CPU runtime on 127.0.0.1 and runs scripts/dw_local_acceptance.py against the actual GGUF.
- Only small acceptance evidence is retained as a seven-day Actions artifact. The GGUF and HF token are never uploaded as Actions artifacts or committed to DW.

This is **private model storage plus on-demand inference/acceptance**, not a permanent always-on API endpoint. It is designed to use the standard free runner while the DW repository remains public. No paid runner, GPU, Hugging Face Space, or paid fallback is selected.

## One-time owner setup

1. In Hugging Face account settings, create a user access token with permission to create and write model repositories.
2. In the DW GitHub repository, open **Settings → Secrets and variables → Actions → New repository secret**.
3. Set the secret name to **HF_TOKEN** and paste the token there. Never paste it into ChatGPT, a commit, an issue, or a workflow input.
4. Merge this PR into main so GitHub can expose the manual workflow.

No manual model upload or Codespaces file transfer is needed. The workflow fetches the exact upstream Qwen GGUF itself.

## First run: create private storage and test it

1. Open **Actions → DW Private GGUF Hosting and Acceptance**.
2. Select **Run workflow** on main.
3. Choose publish-and-test.
4. Keep the default private repository ID **denzumaru9/dw-qwen25-coder-05b-q2k**, or change it to another repository under your Hugging Face namespace.
5. Start the workflow.

The workflow creates the model repository with private visibility, uploads the model and provenance, verifies that the repository is still private, downloads the stored copy again, checks its SHA-256, and then runs actual local GGUF inference and DW acceptance.

## Later runs

Choose test-hosted to download the already-hosted private model and repeat the real acceptance test without re-uploading it.

## Security and cost boundaries

- The workflow runs only on main through manual dispatch.
- GitHub permissions are read-only (contents: read).
- The Hugging Face token is read from the Actions secret and is never printed.
- The model repository must be private; the script refuses a public repository.
- llama.cpp binds only to loopback on the ephemeral runner. No public inference port is opened.
- The model is deleted with the ephemeral runner after the job. Only acceptance evidence is retained for seven days.
- No workflow merges code, deploys DW, changes llm_provider.py, or enables an external inference provider.
- If the repository becomes private or GitHub indicates that the runner would incur a charge, do not proceed with a paid runner.

## Acceptance definition

A green ordinary CI run is not model acceptance. Acceptance requires the hosted run to prove all of the following:

1. Private model repository creation or retrieval succeeded.
2. The downloaded private copy matches the stored provenance size and SHA-256.
3. The pinned llama.cpp server becomes healthy on loopback.
4. The real DW harness reports PASS, backend local, exactly one inference call, and external_fallback: false.
5. The workflow retains the JSON evidence but not the model or token.

Until that exact run passes, report hosting as configured/pending rather than accepted.
