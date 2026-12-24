"""Deterministic routing between conversation, coding, and clarification intents."""
from __future__ import annotations
import re

_CODE_ACTION = re.compile(
    r"(?:^|\\b(?:and|then|also|please|tolong|lalu|kemudian|serta|help me|bantu saya|bantu aku|"
    r"saya ingin kamu|aku ingin kamu|can you|could you|i need you to|i want you to)\\b)\\s*"
    r"(?:to\\s+)?(?:implement|write|create|build|generate|add|change|modify|update|fix|repair|refactor|"
    r"implementasikan|buatkan|buat|tulis|tambahkan|ubah|perbaiki|betulkan|perbarui|bangun)\\b",
    re.IGNORECASE,
),
_EXPLAIN = re.compile(
    r"\b(?:explain|describe|what is|what does|how does|why does|review|audit|analy[sz]e|"
    r"jelaskan|terangkan|apa itu|apa fungsi|bagaimana cara kerja|mengapa|kenapa|tinjau|ulas|audit)\b",
    re.IGNORECASE,
)
_REVIEW_ONLY = re.compile(
    r"\b(?:review|audit|analy[sz]e|debug|inspect|explain|jelaskan|analisis|audit|periksa|"
    r"tinjau|ulas|diagnosis|diagnose)\b",
    re.IGNORECASE,
)
_TARGET = re.compile(r"(?:^|\s)(?:src|app|lib|scripts)/[\w./-]+", re.IGNORECASE)


def classify_task_intent(task: str) -> dict[str, str]:
    """Classify before generation; uncertain intent must never authorize file writes."""
    text = re.sub(r"\[[A-Z_]+=[^\]]+\]", "", str(task or ""))
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return {"intent": "ambiguous", "reason": "empty_task"}
    code_action = bool(_CODE_ACTION.search(text))
    explanation = bool(_EXPLAIN.search(text))
    review = bool(_REVIEW_ONLY.search(text))
    has_target = bool(_TARGET.search(text))
    if code_action:
        return {"intent": "code", "reason": "explicit_implementation_action"}
    if explanation or review:
        return {"intent": "conversation", "reason": "explanation_or_review_without_write_request"}
    if has_target:
        return {"intent": "ambiguous", "reason": "target_without_explicit_write_action"}
    return {"intent": "ambiguous", "reason": "no_explicit_task_intent"}
