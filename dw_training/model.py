"""A deterministic, trainable character n-gram model for DW's native baseline."""
from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass, field

@dataclass
class NativeNgramLanguageModel:
    """Small statistical LM; explicitly not a transformer or Qwen fine-tuner."""
    order: int = 2
    transitions: dict[str, dict[str, int]] = field(default_factory=dict)
    samples_seen: int = 0
    training_steps: int = 0

    def __post_init__(self):
        if isinstance(self.order, bool) or not isinstance(self.order, int) or not 1 <= self.order <= 8:
            raise ValueError("order must be an integer between 1 and 8")
        self._validate_counts()

    def _validate_counts(self):
        if not isinstance(self.transitions, dict):
            raise ValueError("transitions must be an object")
        for context, outcomes in self.transitions.items():
            if not isinstance(context, str) or len(context) > self.order or not isinstance(outcomes, dict):
                raise ValueError("invalid transition context")
            for token, count in outcomes.items():
                if not isinstance(token, str) or len(token) != 1:
                    raise ValueError("tokens must be single characters")
                if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                    raise ValueError("transition counts must be non-negative integers")

    def fit(self, texts: list[str], *, epochs: int = 1) -> int:
        if not isinstance(texts, list) or not texts:
            raise ValueError("texts must be a non-empty list")
        if isinstance(epochs, bool) or not isinstance(epochs, int) or not 1 <= epochs <= 100:
            raise ValueError("epochs must be between 1 and 100")
        if any(not isinstance(t, str) or not t.strip() or len(t) > 1_000_000 for t in texts):
            raise ValueError("each sample must be non-empty text of at most 1 MB")
        counts = defaultdict(lambda: defaultdict(int))
        for _ in range(epochs):
            for text in texts:
                padded = ("\u0002" * self.order) + text + "\u0003"
                for index in range(self.order, len(padded)):
                    counts[padded[index-self.order:index]][padded[index]] += 1
        for context, outcomes in counts.items():
            bucket = self.transitions.setdefault(context, {})
            for token, count in outcomes.items():
                bucket[token] = bucket.get(token, 0) + count
        self.samples_seen += len(texts) * epochs
        self.training_steps += sum(len(t) + 1 for t in texts) * epochs
        return self.training_steps

    def next_token_probabilities(self, context: str) -> dict[str, float]:
        if not isinstance(context, str):
            raise TypeError("context must be text")
        counts = self.transitions.get(context[-self.order:], {})
        total = sum(counts.values())
        return {token: count / total for token, count in sorted(counts.items())} if total else {}

    def generate(self, prompt: str, *, max_new_tokens: int = 64) -> str:
        if not isinstance(prompt, str):
            raise TypeError("prompt must be text")
        if isinstance(max_new_tokens, bool) or not isinstance(max_new_tokens, int) or not 0 <= max_new_tokens <= 4096:
            raise ValueError("max_new_tokens must be between 0 and 4096")
        output = prompt
        for _ in range(max_new_tokens):
            probabilities = self.next_token_probabilities(output)
            if not probabilities:
                break
            token = max(probabilities, key=lambda item: (probabilities[item], item))
            if token == "\u0003":
                break
            output += token
        return output

    def to_dict(self) -> dict:
        return {"format": "dw-native-ngram-v1", "order": self.order,
                "transitions": {k: dict(sorted(v.items())) for k, v in sorted(self.transitions.items())},
                "samples_seen": self.samples_seen, "training_steps": self.training_steps}

    @classmethod
    def from_dict(cls, payload: dict) -> "NativeNgramLanguageModel":
        if not isinstance(payload, dict) or payload.get("format") != "dw-native-ngram-v1":
            raise ValueError("unsupported model payload")
        model = cls(order=payload.get("order"), transitions=payload.get("transitions", {}),
                    samples_seen=payload.get("samples_seen", 0), training_steps=payload.get("training_steps", 0))
        for name in ("samples_seen", "training_steps"):
            value = getattr(model, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        return model
