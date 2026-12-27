# DW Training and Fine-Tuning Lifecycle

DW now has two local training backends exposed through Runtime and Unified Brain.

## 1. Native statistical baseline

- Deterministic character n-gram training and incremental updates.
- Held-out next-character accuracy, context coverage, and negative log-likelihood.
- Dataset/model SHA-256 fingerprints.
- Atomic local checkpoints with integrity verification and resume.
- Version registry with evaluation thresholds, explicit promotion, and rollback.

## 2. Optional transformer LoRA backend

- Uses locally cached Hugging Face causal-language-model weights only.
- Uses PEFT LoRA adapters; it does not rewrite the base model weights.
- Can initialize a new adapter or continue training an existing adapter.
- Saves Trainer checkpoints and a final adapter directory with a manifest and SHA-256 fingerprint.
- Includes a separate transformer adapter registry that copies immutable adapter snapshots, verifies their hashes, and gates promotion/rollback by held-out evaluation score.
- Uses separate train/evaluation text lists and rejects exact duplicate examples across the split.
- Requires optional packages from `requirements-training.txt`.
- Every Transformers model/tokenizer load uses `local_files_only=True` and `trust_remote_code=False`; remote model IDs and downloads are prohibited.
- No automatic adapter promotion, provider switching, deployment, or hosted checkpoint upload.

Unified Brain capability `native_training` exposes training/evaluation/checkpoint/registry operations and explicit LoRA adapter training operations.

## Important limitations

- The statistical backend is not a transformer.
- LoRA updates adapter weights, not the base Qwen weights. This is the normal parameter-efficient fine-tuning path.
- Actual LoRA training has **not yet been demonstrated against a real local model in CI**; CI tests the offline boundary, input validation, and native lifecycle without downloading model weights.
- Before using LoRA, install `requirements-training.txt`, ensure the base model directory is already present locally, and use a held-out evaluation set that was not used for training.
- Model architecture target modules may differ; default `q_proj` and `v_proj` are common but must match the local model.
- Hardware capacity is model- and environment-dependent. The backend uses CPU when CUDA is unavailable, gradient checkpointing, and conservative batch defaults; this does not guarantee a given model will fit in memory.
- Checkpoints and adapters remain in the local Runtime state directory. Nothing is uploaded to Cloudflare or another hosted store.

## Unified Brain operations

- `train_model`, `fine_tune_model`, `evaluate_model`
- `save_checkpoint`, `resume_checkpoint`
- `register_model_version`, `promote_model_version`, `rollback_model_version`
- `train_transformer_lora_adapter`, `fine_tune_transformer_lora_adapter`
- `register_transformer_adapter_version`, `promote_transformer_adapter_version`, `rollback_transformer_adapter_version`, `get_active_transformer_adapter`

Run the dependency-free acceptance tests:

```bash
python -m unittest tests.test_dw_training_pipeline tests.test_dw_native_training_brain tests.test_dw_system_integration -v
```
