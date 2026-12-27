"""Reproducible training and incremental fine-tuning orchestration."""
from __future__ import annotations
from dataclasses import dataclass
from hashlib import sha256
import json
from .model import NativeNgramLanguageModel

@dataclass(frozen=True)
class TrainingReport:
    operation: str
    samples: int
    epochs: int
    steps_before: int
    steps_after: int
    dataset_sha256: str
    model_sha256: str
    def to_dict(self):
        return self.__dict__.copy()

def _digest(value) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(encoded).hexdigest()

def train(model: NativeNgramLanguageModel, texts: list[str], *, epochs: int = 1) -> TrainingReport:
    if not isinstance(model, NativeNgramLanguageModel):
        raise TypeError("model must be a NativeNgramLanguageModel")
    before = model.training_steps
    model.fit(texts, epochs=epochs)
    return TrainingReport("train", len(texts), epochs, before, model.training_steps,
                          _digest(texts), _digest(model.to_dict()))

def fine_tune(model: NativeNgramLanguageModel, texts: list[str], *, epochs: int = 1) -> TrainingReport:
    """Continue from existing learned parameters; never resets prior weights."""
    if not isinstance(model, NativeNgramLanguageModel):
        raise TypeError("model must be a NativeNgramLanguageModel")
    if not model.transitions:
        raise ValueError("fine-tuning requires a previously trained model")
    before = model.training_steps
    model.fit(texts, epochs=epochs)
    return TrainingReport("fine_tune", len(texts), epochs, before, model.training_steps,
                          _digest(texts), _digest(model.to_dict()))
