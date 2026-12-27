# DW Native Training Lifecycle (initial implementation)

DW now has a local-only, dependency-free training lifecycle for a small character n-gram language model, exposed through the Runtime and Unified Brain.

## Implemented

- Deterministic local training and incremental fine-tuning that updates existing transition counts.
- Held-out next-character evaluation reporting accuracy, context coverage, and mean negative log-likelihood.
- Dataset/model SHA-256 fingerprints in training reports.
- Atomic local checkpoints with integrity verification, schema validation, and resume.
- Local model registry with evaluation-score threshold, regression threshold, explicit promotion, and rollback.
- Unified Brain capability: `native_training`, with operations for train, fine-tune, evaluate, save/resume checkpoint, register/promote/rollback versions, and status.
- Acceptance tests for training, generation, fine-tuning, held-out evaluation, checkpoint integrity/resume, symlink rejection, registry gates, rollback, and Brain routing.

## Safety and operational boundaries

- Training is local only; no network access, external inference provider, hosted storage, or automatic deployment is used.
- Promotion is explicit and requires a caller-supplied evaluation score; there is no automatic promotion.
- Checkpoints are stored beneath the Runtime's local state directory, not in the repository by default.
- Do not mix training and held-out evaluation examples; the API accepts separate lists but dataset splitting/curation remains the operator's responsibility.

## Explicit model limitation

This is a small statistical character n-gram model, **not a neural transformer**. It does not modify Qwen or any existing DW inference-provider weights. No tokenizer, GPU backend, LoRA/PEFT, or transformer fine-tuning is included. The feature proves DW can execute and manage a local training lifecycle, not that it can fine-tune an LLM.

Run tests:

```bash
python -m unittest tests.test_dw_training_pipeline tests.test_dw_native_training_brain -v
```
