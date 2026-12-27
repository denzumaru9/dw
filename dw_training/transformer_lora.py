"""Optional local-only Hugging Face/PEFT LoRA fine-tuning backend.

This backend never downloads models: base weights and existing adapters must be
present on disk, and every Transformers load uses local_files_only=True.
"""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import inspect
import json
from pathlib import Path
from typing import Any


class TransformerTrainingError(RuntimeError):
    pass


def _local_directory(value: str | Path, label: str) -> Path:
    path = Path(value).expanduser().absolute()
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        if current.is_symlink():
            raise TransformerTrainingError(f"{label} path must not contain symlinks")
    if not path.is_dir():
        raise TransformerTrainingError(f"{label} must be an existing local directory; remote model IDs are prohibited")
    return path


def _tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file() and p.name != "dw_training_manifest.json"):
        if path.is_symlink():
            raise TransformerTrainingError("adapter output contains a symlink")
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


@dataclass(frozen=True)
class LoRATrainingReport:
    base_model_path: str
    output_adapter_path: str
    resumed_from_adapter: bool
    train_samples: int
    eval_samples: int
    epochs: int
    train_metrics: dict[str, Any]
    eval_metrics: dict[str, Any]
    adapter_sha256: str

    def to_dict(self):
        return self.__dict__.copy()


def train_lora_adapter(
    *,
    base_model_path: str | Path,
    train_texts: list[str],
    eval_texts: list[str],
    output_adapter_path: str | Path,
    existing_adapter_path: str | Path | None = None,
    resume_from_checkpoint: str | Path | None = None,
    epochs: int = 1,
    max_length: int = 512,
    batch_size: int = 1,
    gradient_accumulation_steps: int = 8,
    learning_rate: float = 2e-4,
    lora_rank: int = 8,
    lora_alpha: int = 16,
    target_modules: tuple[str, ...] = ("q_proj", "v_proj"),
) -> LoRATrainingReport:
    """Train or continue a LoRA adapter using only a locally cached causal LM."""
    base = _local_directory(base_model_path, "base model")
    existing = _local_directory(existing_adapter_path, "existing adapter") if existing_adapter_path else None
    output = Path(output_adapter_path).expanduser().absolute()
    if output.exists() and output.is_symlink():
        raise TransformerTrainingError("output adapter path must not be a symlink")
    if output.exists() and any(output.iterdir()):
        raise TransformerTrainingError("output adapter directory must be empty to prevent checkpoint overwrite")
    if isinstance(epochs, bool) or not isinstance(epochs, int) or not 1 <= epochs <= 20:
        raise ValueError("epochs must be between 1 and 20")
    if isinstance(max_length, bool) or not isinstance(max_length, int) or not 8 <= max_length <= 4096:
        raise ValueError("max_length must be between 8 and 4096")
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or not 1 <= batch_size <= 16:
        raise ValueError("batch_size must be between 1 and 16")
    if isinstance(gradient_accumulation_steps, bool) or not isinstance(gradient_accumulation_steps, int) or not 1 <= gradient_accumulation_steps <= 128:
        raise ValueError("gradient_accumulation_steps must be between 1 and 128")
    if not isinstance(learning_rate, (int, float)) or isinstance(learning_rate, bool) or not 0 < learning_rate <= 0.01:
        raise ValueError("learning_rate must be greater than 0 and at most 0.01")
    if isinstance(lora_rank, bool) or not isinstance(lora_rank, int) or not 1 <= lora_rank <= 64:
        raise ValueError("lora_rank must be between 1 and 64")
    if isinstance(lora_alpha, bool) or not isinstance(lora_alpha, int) or not 1 <= lora_alpha <= 128:
        raise ValueError("lora_alpha must be between 1 and 128")
    if not isinstance(target_modules, tuple) or not target_modules or any(
        not isinstance(name, str) or not name or len(name) > 80 for name in target_modules
    ):
        raise ValueError("target_modules must be a non-empty tuple of module names")
    if not isinstance(train_texts, list) or not train_texts or not isinstance(eval_texts, list) or not eval_texts:
        raise ValueError("separate non-empty train_texts and eval_texts are required")
    if any(not isinstance(t, str) or not t.strip() or len(t) > 1_000_000 for t in train_texts + eval_texts):
        raise ValueError("all training and evaluation examples must be non-empty text of at most 1 MB")
    overlap = set(train_texts).intersection(eval_texts)
    if overlap:
        raise ValueError("exact duplicate examples must not cross the train/evaluation split")
    if resume_from_checkpoint is not None:
        checkpoint = Path(resume_from_checkpoint).expanduser().absolute()
        _local_directory(checkpoint, "resume checkpoint")

    try:
        import torch
        from torch.utils.data import Dataset
        from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments
        from peft import LoraConfig, PeftModel, TaskType, get_peft_model
    except ImportError as exc:
        raise TransformerTrainingError(
            "Optional LoRA dependencies are missing. Install requirements-training.txt in the local environment."
        ) from exc

    class TextDataset(Dataset):
        def __init__(self, texts):
            self.rows = []
            for text in texts:
                encoded = tokenizer(text, truncation=True, max_length=max_length,
                                    padding="max_length", return_tensors="pt")
                input_ids = encoded["input_ids"].squeeze(0)
                attention_mask = encoded["attention_mask"].squeeze(0)
                labels = input_ids.clone()
                labels[attention_mask == 0] = -100
                self.rows.append({"input_ids": input_ids, "attention_mask": attention_mask, "labels": labels})
        def __len__(self):
            return len(self.rows)
        def __getitem__(self, index):
            return self.rows[index]

    try:
        tokenizer = AutoTokenizer.from_pretrained(
            str(base), local_files_only=True, trust_remote_code=False
        )
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
        model = AutoModelForCausalLM.from_pretrained(
            str(base), local_files_only=True, trust_remote_code=False,
            torch_dtype=torch.float32,
        )
        if existing is not None:
            model = PeftModel.from_pretrained(model, str(existing), is_trainable=True,
                                              local_files_only=True)
        else:
            config = LoraConfig(
                task_type=TaskType.CAUSAL_LM, r=lora_rank, lora_alpha=lora_alpha,
                lora_dropout=0.05, target_modules=list(target_modules), bias="none",
            )
            model = get_peft_model(model, config)
        model.config.use_cache = False
        train_dataset = TextDataset(train_texts)
        eval_dataset = TextDataset(eval_texts)
        output.mkdir(parents=True, exist_ok=True)
        args_kwargs = {
            "output_dir": str(output / "trainer-checkpoints"),
            "num_train_epochs": epochs,
            "per_device_train_batch_size": batch_size,
            "per_device_eval_batch_size": 1,
            "gradient_accumulation_steps": gradient_accumulation_steps,
            "learning_rate": float(learning_rate),
            "logging_strategy": "epoch",
            "save_strategy": "epoch",
            "save_total_limit": 2,
            "load_best_model_at_end": True,
            "metric_for_best_model": "eval_loss",
            "greater_is_better": False,
            "report_to": [],
            "push_to_hub": False,
            "gradient_checkpointing": True,
            "fp16": False,
            "bf16": False,
            "dataloader_pin_memory": bool(torch.cuda.is_available()),
        }
        signature = inspect.signature(TrainingArguments)
        if "eval_strategy" in signature.parameters:
            args_kwargs["eval_strategy"] = "epoch"
        else:
            args_kwargs["evaluation_strategy"] = "epoch"
        if "use_cpu" in signature.parameters:
            args_kwargs["use_cpu"] = not torch.cuda.is_available()
        training_args = TrainingArguments(**args_kwargs)
        trainer_kwargs = {"model": model, "args": training_args,
                          "train_dataset": train_dataset, "eval_dataset": eval_dataset}
        trainer_signature = inspect.signature(Trainer)
        if "processing_class" in trainer_signature.parameters:
            trainer_kwargs["processing_class"] = tokenizer
        else:
            trainer_kwargs["tokenizer"] = tokenizer
        trainer = Trainer(**trainer_kwargs)
        train_result = trainer.train(
            resume_from_checkpoint=str(resume_from_checkpoint) if resume_from_checkpoint else None
        )
        eval_metrics = trainer.evaluate()
        final_adapter = output / "adapter"
        model.save_pretrained(final_adapter, safe_serialization=True)
        tokenizer.save_pretrained(final_adapter)
        adapter_hash = _tree_digest(final_adapter)
        metadata = {
            "schema": 1, "base_model_path": str(base),
            "base_config_sha256": hashlib.sha256((base / "config.json").read_bytes()).hexdigest(),
            "adapter_sha256": adapter_hash, "train_samples": len(train_texts),
            "eval_samples": len(eval_texts), "epochs": epochs,
        }
        (final_adapter / "dw_training_manifest.json").write_text(
            json.dumps(metadata, sort_keys=True, separators=(",", ":")), encoding="utf-8"
        )
        adapter_hash = _tree_digest(final_adapter)
        return LoRATrainingReport(
            str(base), str(final_adapter), existing is not None, len(train_texts),
            len(eval_texts), epochs, dict(train_result.metrics), dict(eval_metrics), adapter_hash,
        )
    except TransformerTrainingError:
        raise
    except Exception as exc:
        raise TransformerTrainingError(f"local LoRA training failed: {type(exc).__name__}: {str(exc)[:400]}") from exc
