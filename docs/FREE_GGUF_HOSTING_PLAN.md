# Zero-Cost GGUF Storage and Inference Plan

Status: PREPARED — external account setup and real inference have not been performed.
Scope: prepare a zero-cost path that does not require the owner's Codespaces session.
No paid service, trial, credit card, paid fallback, public model endpoint, or production deployment is authorized.

## Decision

Use two separate services for two separate jobs:

1. **Persistent model storage:** a private Hugging Face Hub model repository.
2. **On-demand inference/test runtime:** a standard GitHub-hosted Actions runner, invoked manually.

This is a test/runtime path, not a permanent always-on inference API.

## Why this combination

### Private model storage

The current GGUF is approximately 415 MB. Hugging Face documents 100 GB of private storage for a free user or organization account. The model repository must remain private. Do not upload the model to a public repository unless the owner separately confirms that the model license and redistribution terms allow it.

Official limits: https://huggingface.co/docs/hub/storage-limits

### Free inference runner

The DW repository is currently public. GitHub documents standard GitHub-hosted runners as free and unlimited for public repositories. The standard `ubuntu-latest` runner currently provides 4 vCPU and 16 GB RAM, enough to attempt CPU inference for the existing small 0.5B quantized GGUF. Performance is not guaranteed and must be measured.

Official runner and billing details:
- https://docs.github.com/en/actions/reference/runners/github-hosted-runners
- https://docs.github.com/en/actions/concepts/billing-and-usage

If the repository becomes private, the free-use assumptions change. The workflow must fail closed rather than use paid minutes or a paid runner.

## Why not use Hugging Face Spaces as the default server

Hugging Face documents CPU Basic at 2 vCPU / 16 GB RAM / 50 GB non-persistent disk, but its current documentation says creating compute-backed Gradio or Docker Spaces requires a paid plan; free personal accounts have a limited ZeroGPU Gradio option. Free hardware can also sleep after inactivity. Therefore Spaces is not selected as a dependable, free, always-on DW API.

Official documentation:
- https://huggingface.co/docs/hub/spaces-overview
- https://huggingface.co/docs/hub/spaces-gpus

## Intended workflow

The future manual workflow should:

1. Run only through `workflow_dispatch` on the trusted default branch.
2. Require a private Hugging Face model repository ID and a repository-scoped, read-only Hugging Face token stored as a GitHub Actions secret named `HF_TOKEN`.
3. Download the exact GGUF file into the ephemeral runner workspace. Never commit it, cache it publicly, or upload it as a public artifact.
4. Verify the expected file size and SHA-256 against the approved provenance manifest before execution.
5. Build or download the pinned llama.cpp CPU runtime and verify its checksum.
6. Run the existing DW local acceptance harness against the actual GGUF process. Record the model identity, file SHA-256, workflow run ID, prompts, raw outputs, latency, and pass/fail evidence.
7. Stop the model process and remove the downloaded model from the ephemeral workspace at job completion.
8. Use minimal GitHub permissions (`contents: read`), a bounded job timeout, no pull-request/fork trigger, no shell tracing, and no secret output.

The model server must bind only to loopback inside the runner. Do not expose a public port or create a persistent unauthenticated inference endpoint.

## Required owner setup (not performed by this documentation change)

- Create a private Hugging Face model repository in the owner's account.
- Add a repository-scoped read-only Hugging Face token to the DW repository's Actions secrets as `HF_TOKEN`.
- Set the non-secret repository variable `HF_MODEL_REPO_ID` to the private model repository ID.
- Confirm that the existing GGUF artifact's license/provenance permits private mirroring.
- Authorize the dedicated manual workflow implementation and its first run.

Never paste a token into chat, source code, an issue, a commit, or workflow logs. Do not use a write-capable token for model download.

## Current blockers

- The Hugging Face repository and token have not been created/configured.
- The existing GGUF is currently in the owner's Codespaces filesystem; this assistant's GitHub repository connector cannot read that local file.
- The workflow implementation and a real hosted inference run have not been completed.
- This plan does not change `llm_provider.py`, enable external inference, or claim that DW can run as a persistent hosted service.

## Acceptance gate

The setup is complete only when a manually dispatched GitHub Actions run:
- downloads the private model without exposing credentials;
- verifies the exact expected SHA-256;
- starts the pinned llama.cpp CPU runtime;
- receives a non-empty response from the actual GGUF model;
- completes the DW acceptance harness;
- records reproducible evidence and removes temporary model data;
- incurs no charge and does not expose a public inference endpoint.

A green CI run without actual GGUF inference is not model acceptance.
