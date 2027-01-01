"""Deterministic request understanding shared by Terminal and Brain routing."""
from __future__ import annotations

import re
from typing import Any

_CODE_ACTION = re.compile(
    r"(?:^|\b(?:and|then|also|please|tolong|mohon|lalu|kemudian|serta|help me|bantu saya|bantu aku|saya perlu kamu|"
    r"saya ingin kamu|aku ingin kamu|can you|could you|i need you to|i want you to)\b)\s*"
    r"(?:to\s+)?(?:implement|write|create|build|generate|add|change|modify|update|fix|repair|refactor|"
    r"implementasikan|buatkan|membuat|buat|menulis|tulis|menambahkan|tambahkan|mengubah|ubah|memperbaiki|perbaiki|betulkan|memperbarui|perbarui|membangun|bangun|mengembangkan|mengedit)\b",
    re.IGNORECASE,
)
_EXPLAIN = re.compile(
    r"\b(?:explain|describe|what is|what does|how does|why does|review|audit|analy[sz]e|"
    r"jelaskan|terangkan|apa itu|apa fungsi|bagaimana cara kerja|mengapa|kenapa|tinjau|ulas|audit)\b",
    re.IGNORECASE,
)
_REVIEW_ONLY = re.compile(
    r"\b(?:review|audit|analy[sz]e|debug|inspect|explain|jelaskan|analisis|audit|periksa|"
    r"tinjau|ulas|diagnosis|diagnose)\b", re.IGNORECASE,
)
_TARGET = re.compile(r"(?:^|\s)(?:src|app|lib|scripts)/[\w./-]+", re.IGNORECASE)

_REFERENCE = re.compile(
    r"\b(?:ini|itu|tersebut|sebelumnya|tadi|di atas|di bawah|yang sama|hal itu|"
    r"this|that|it|previous one|above|below)\b", re.IGNORECASE,
)
_QUESTION = re.compile(r"\b(?:apa|siapa|kapan|di mana|dimana|mengapa|kenapa|bagaimana|"
                       r"jelaskan|sebutkan|what|who|when|where|why|how|explain)\b", re.IGNORECASE)
_CLARIFICATION = re.compile(r"\b(?:maksud saya|yang saya maksud|bukan itu|saya koreksi|"
                            r"i mean|not that|let me clarify)\b", re.IGNORECASE)
_RESEARCH = re.compile(r"\b(?:riset|teliti|cari informasi|sumber terbaru|research|browse the web|search the web)\b", re.IGNORECASE)
_REPO = re.compile(r"\b(?:repository|repo|codebase|kodebase|basis kode)\b", re.IGNORECASE)
_CAPABILITY = re.compile(r"\b(?:kemampuan|kapabilitas|capability|identitas|arsitektur|batasan)\b", re.IGNORECASE)
_PATH = re.compile(r"(?<![\w])(?:[\w.-]+/)+[\w.-]+")
_CONSTRAINT = re.compile(r"\b(?:jangan|tanpa|hanya|wajib|harus|maksimal|minimal|sebelum|setelah|"
                         r"do not|don't|only|must|without|before|after|under|at most)\b", re.IGNORECASE)


def understand_request(task: str) -> dict[str, Any]:
    """Return a bounded, non-authorizing semantic profile for a user request.

    This profile helps response planning. It never grants tool or repository
    permissions; the existing Brain policy and capability checks remain final.
    """
    raw = str(task or "")
    text = re.sub(r"\[[A-Z_]+=[^\]]+\]", "", raw)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return {
            "intent": "ambiguous", "reason": "empty_task", "entities": [],
            "references": [], "constraints": [], "needs_clarification": True,
            "confidence": 0.0,
        }

    code_action = bool(_CODE_ACTION.search(text))
    explanation = bool(_EXPLAIN.search(text))
    review = bool(_REVIEW_ONLY.search(text))
    research = bool(_RESEARCH.search(text))
    repository = bool(_REPO.search(text))
    capability = bool(_CAPABILITY.search(text))
    correction = bool(_CLARIFICATION.search(text))
    has_target = bool(_TARGET.search(text))
    question = bool(_QUESTION.search(text))

    if correction:
        intent, reason = "clarification", "explicit_user_correction"
    elif research:
        intent, reason = "research", "research_request_marker"
    elif code_action:
        intent, reason = "code", "explicit_implementation_action"
    elif repository and (review or question or has_target):
        intent, reason = "repository_analysis", "repository_target_and_analysis"
    elif capability and (question or explanation):
        intent, reason = "capability_query", "capability_question"
    elif review:
        intent, reason = "conversation", "explanation_or_review_without_write_request"
    elif explanation or question:
        intent, reason = "conversation", "informational_question"
    elif has_target:
        intent, reason = "ambiguous", "target_without_explicit_write_action"
    else:
        intent, reason = "ambiguous", "no_explicit_task_intent"

    entities = []
    for value in _PATH.findall(text)[:8]:
        entities.append({"type": "path", "value": value})
    if repository:
        entities.append({"type": "domain", "value": "repository"})
    if capability:
        entities.append({"type": "domain", "value": "DW capability"})
    references = [match.group(0) for match in _REFERENCE.finditer(text)][:8]
    constraints = [match.group(0) for match in _CONSTRAINT.finditer(text)][:12]
    needs_clarification = intent == "ambiguous" or (
        intent == "code" and not has_target and len(text) < 12
    )
    confidence = 0.92 if intent not in {"ambiguous"} else 0.35
    return {
        "intent": intent,
        "reason": reason,
        "entities": entities,
        "references": references,
        "constraints": constraints,
        "needs_clarification": needs_clarification,
        "review_requested": review,
        "confidence": confidence,
    }

def classify_task_intent(task: str) -> dict[str, str]:
    """Backward-compatible two-field classifier used by existing coding gates."""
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
