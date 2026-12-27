"""Local training lifecycle service owned by one DW Runtime instance."""
from __future__ import annotations
from pathlib import Path
from .checkpoint import load_checkpoint, save_checkpoint
from .model import NativeNgramLanguageModel
from .registry import ModelRegistry
from .trainer import evaluate, fine_tune, train

class NativeTrainingService:
    """Explicit local-only training facade; no network, auto-promotion, or provider mutation."""
    def __init__(self, root: str | Path):
        self.root = Path(root).absolute()
        if self.root.is_symlink():
            raise ValueError("training root must not be a symlink")
        self.root.mkdir(parents=True, exist_ok=True)
        self.registry = ModelRegistry(self.root / "registry")
        from .adapter_registry import TransformerAdapterRegistry
        self.transformer_registry = TransformerAdapterRegistry(self.root / "transformer-registry")
        self.current = NativeNgramLanguageModel()
        self.current_checkpoint: str | None = None

    def train(self, texts: list[str], *, epochs: int = 1) -> dict:
        report = train(self.current, texts, epochs=epochs)
        return report.to_dict()

    def fine_tune(self, texts: list[str], *, epochs: int = 1) -> dict:
        report = fine_tune(self.current, texts, epochs=epochs)
        return report.to_dict()

    def evaluate(self, held_out_texts: list[str]) -> dict:
        return evaluate(self.current, held_out_texts).to_dict()

    def save(self, name: str = "latest") -> dict:
        if not isinstance(name, str) or not name or len(name) > 64 or any(
            char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for char in name
        ):
            raise ValueError("checkpoint name must be a safe identifier")
        path = self.root / (name + ".dwckpt")
        digest = save_checkpoint(self.current, path, metadata={"checkpoint": name})
        self.current_checkpoint = str(path)
        return {"path": str(path), "sha256": digest}

    def resume(self, path: str | Path) -> dict:
        model, metadata = load_checkpoint(path)
        self.current = model
        self.current_checkpoint = str(Path(path).absolute())
        return {"metadata": metadata, "training_steps": model.training_steps,
                "samples_seen": model.samples_seen}

    def register(self, version: str, *, evaluation_score: float) -> dict:
        path = self.registry.register(version, self.current, evaluation_score=evaluation_score)
        return {"version": version, "checkpoint": str(path)}

    def promote(self, version: str, *, minimum_score: float = 0.8, max_regression: float = 0.02) -> dict:
        self.registry.promote(version, minimum_score=minimum_score, max_regression=max_regression)
        self.current = self.registry.load_active()
        return {"active_version": version, "training_steps": self.current.training_steps}

    def rollback(self, version: str) -> dict:
        self.registry.rollback(version)
        self.current = self.registry.load_active()
        return {"active_version": version, "training_steps": self.current.training_steps}

    def train_transformer_lora(self, *, base_model_path, train_texts, eval_texts,
                               output_name="transformer-candidate", existing_adapter_path=None,
                               resume_from_checkpoint=None, **options) -> dict:
        if not isinstance(output_name, str) or not output_name or len(output_name) > 64 or any(
            char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for char in output_name
        ):
            raise ValueError("output_name must be a safe identifier")
        from .transformer_lora import train_lora_adapter
        output = self.root / "transformer-adapters" / output_name
        report = train_lora_adapter(
            base_model_path=base_model_path, train_texts=train_texts, eval_texts=eval_texts,
            output_adapter_path=output, existing_adapter_path=existing_adapter_path,
            resume_from_checkpoint=resume_from_checkpoint, **options,
        )
        return report.to_dict()

    def register_transformer_adapter(self, version: str, adapter_path, *, evaluation_score: float) -> dict:
        return self.transformer_registry.register(version, adapter_path, evaluation_score=evaluation_score)

    def promote_transformer_adapter(self, version: str, *, minimum_score: float = 0.8,
                                    max_regression: float = 0.02) -> dict:
        return self.transformer_registry.promote(version, minimum_score=minimum_score,
                                                 max_regression=max_regression)

    def rollback_transformer_adapter(self, version: str) -> dict:
        return self.transformer_registry.rollback(version)

    def active_transformer_adapter(self) -> dict:
        return {"path": self.transformer_registry.active_path()}

    def status(self) -> dict:
        return {"backend": "native_character_ngram", "transformer_finetuning": False,
                "current_training_steps": self.current.training_steps,
                "current_samples_seen": self.current.samples_seen,
                "checkpoint": self.current_checkpoint,
                "registry_root": str(self.registry.root),
                "automatic_promotion": False, "network_access": False}
