# DW Native Training Lifecycle (initial implementation)

This package establishes an executable, dependency-free local training lifecycle for a small character n-gram language model.

## Implemented

- Deterministic local training and incremental fine-tuning in `dw_training.trainer`.
- Learned transition parameters in `NativeNgramLanguageModel`.
- Dataset and model SHA-256 fingerprints in training reports.
- Atomic local checkpoints with integrity verification, schema validation, and resume by loading then continuing training.
- Local model registry with evaluation-score threshold, regression threshold, explicit promotion, and rollback.
- Acceptance tests for training, generation, incremental updates, checkpoint round-trip/resume, corruption rejection, symlink rejection, promotion rejection, and rollback.

## Explicit limitations

- This is a small statistical language-model baseline, **not a neural transformer**.
- It does not modify Qwen or any existing DW inference-provider weights.
- No GPU backend, LoRA/PEFT, transformer fine-tuning, or tokenizer for an existing LLM is included.
- Evaluation scores are supplied by the caller; the registry enforces thresholds but cannot prove evaluation quality itself.
- No model is automatically promoted. Promotion is an explicit local operation.
- Checkpoints remain local files; nothing is uploaded to Cloudflare or another hosted store.

Run tests:

```bash
python -m unittest tests.test_dw_training_pipeline -v
```
