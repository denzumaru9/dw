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


@dataclass(frozen=True)
class EvaluationReport:
    samples: int
    characters: int
    next_character_accuracy: float
    coverage: float
    mean_negative_log_likelihood: float

    def to_dict(self):
        return self.__dict__.copy()


def evaluate(model: NativeNgramLanguageModel, held_out_texts: list[str]) -> EvaluationReport:
    """Measure next-character prediction on held-out strings without training on them."""
    import math
    if not isinstance(model, NativeNgramLanguageModel):
        raise TypeError("model must be a NativeNgramLanguageModel")
    if not isinstance(held_out_texts, list) or not held_out_texts:
        raise ValueError("held_out_texts must be a non-empty list")
    if any(not isinstance(t, str) or not t.strip() or len(t) > 1_000_000 for t in held_out_texts):
        raise ValueError("each held-out sample must be non-empty text of at most 1 MB")
    correct = covered = total = 0
    loss = 0.0
    for text in held_out_texts:
        padded = ("\\u0002" * model.order) + text + "\\u0003"
        for index in range(model.order, len(padded)):
            probabilities = model.next_token_probabilities(padded[index-model.order:index])
            target = padded[index]
            total += 1
            if probabilities:
                covered += 1
                probability = probabilities.get(target, 0.0)
                if probability > 0:
                    loss -= math.log(probability)
                    if max(probabilities, key=lambda token: (probabilities[token], token)) == target:
                        correct += 1
                else:
                    loss -= math.log(1e-12)
            else:
                loss -= math.log(1e-12)
    return EvaluationReport(
        samples=len(held_out_texts), characters=total,
        next_character_accuracy=correct / total if total else 0.0,
        coverage=covered / total if total else 0.0,
        mean_negative_log_likelihood=loss / total if total else 0.0,
    )
