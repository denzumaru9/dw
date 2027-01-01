# Qwen2.5-1.5B-Instruct integration profile

## Audit

The official upstream model is `Qwen/Qwen2.5-1.5B-Instruct`. Its published model card identifies a 1.54B-parameter Qwen2 causal language model with 28 layers, hidden size 1,536, 12 query heads, 2 key/value heads, a 32,768-token context, and up to 8,192 generated tokens. The upstream license is Apache-2.0.

The official GGUF conversion is published separately at
`Qwen/Qwen2.5-1.5B-Instruct-GGUF`. DW selects the Q4_K_M artifact
`qwen2.5-1.5b-instruct-q4_k_m.gguf` (approximately 1.12 GB). This format
is compatible with DW's existing llama.cpp loopback runtime. The original
Safetensors repository is not directly loadable by the current GGUF/llama.cpp
bootstrap; use the official GGUF conversion instead.

## Distinction from the existing coding model

DW already has a separate `1.5b` profile for
`Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF`. That is a coding-specialized
checkpoint. The new `1.5b-instruct` profile is the general instruction
model. They are distinct model identities and must not share provenance
manifests or be reported as the same benchmark result.

## DW integration

The model selector in `scripts/dw_hosted_gguf.py` now supports:

- `0.5b`: retired; unsupported by the current model selector.
- `1.5b`: existing Qwen2.5-Coder 1.5B Q4_K_M profile.
- `1.5b-instruct`: official Qwen2.5 1.5B Instruct Q4_K_M profile.
- `3b`: existing Qwen2.5-Coder 3B profile.

The existing private-model relay can be used with the new profile by setting
`DW_MODEL_VARIANT=1.5b-instruct` and selecting a distinct private
`DW_HF_MODEL_REPO_ID` destination. The relay records the exact upstream
revision, file size, and SHA-256 in its provenance manifest, then downloads
the private copy again and verifies it. Never commit model weights or tokens
to the DW repository.

The resulting local GGUF is served by the existing loopback-only llama.cpp
endpoint. Configure `DW_LOCAL_MODEL` to the server alias for this model and
keep `DW_LOCAL_MODEL_URL` on a loopback address. The Brain continues to use
DW's model-independent inference interface; no hosted inference provider or
external fallback is introduced.

## What this integration does not claim

- It does not copy Qwen's weights into DW's native deterministic modules.
- It does not make DW-Native an independent language model.
- It does not prove the Instruct model is better than the Coder model.
- It does not perform distillation or fine-tuning.
- It does not download, publish, or execute model weights during ordinary CI.
- It does not change the default model variant or replace the existing Coder
  benchmark.

## Acceptance still required

1. Run `tests/test_dw_hosted_gguf.py` to verify profile selection and
   provenance guards.
2. Publish/fetch the selected Instruct GGUF only through an explicitly
   invoked local/owner-controlled workflow, using a separate private
   destination and a protected Hugging Face token.
3. Verify the returned file against its provenance manifest.
4. Run a real local Brain request with the Instruct model and record backend,
   model alias, prompt, output, runtime version, and resource context.
5. Run the same fixed capability suite against Instruct and Coder profiles,
   reporting generation, syntax/validation, execution, and assertions
   separately. A model download or healthy endpoint is not a coding PASS.
6. Keep the Instruct model as an optional candidate until comparative
   acceptance evidence justifies a default change.

## Upstream references

- https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct
- https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF
- https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/blob/main/qwen2.5-1.5b-instruct-q4_k_m.gguf
