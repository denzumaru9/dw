"""Structured human-clarification requests for offline DW runs."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any


class ClarificationError(ValueError):
    pass


def normalize_request(data: Any, *, task: str = "") -> dict:
    """Validate a model-authored request; never treat an empty explanation as a question."""
    if not isinstance(data, dict):
        raise ClarificationError("Clarification response must be a JSON object.")
    question = data.get("question")
    reason = data.get("reason")
    missing = data.get("missing_information", [])
    if not isinstance(question, str) or not 12 <= len(question.strip()) <= 1200:
        raise ClarificationError("Clarification question must contain 12-1200 characters.")
    if not isinstance(reason, str) or not 8 <= len(reason.strip()) <= 1200:
        raise ClarificationError("Clarification reason must contain 8-1200 characters.")
    if not isinstance(missing, list) or len(missing) > 8 or any(
        not isinstance(item, str) or not item.strip() or len(item) > 240 for item in missing
    ):
        raise ClarificationError("missing_information must be a list of at most 8 short strings.")
    task_text = re.sub(r"\s+", " ", str(task)).strip()[:500]
    payload = {
        "schema": 1,
        "status": "NEEDS_INPUT",
        "question": question.strip(),
        "reason": reason.strip(),
        "missing_information": [item.strip() for item in missing],
        "task": task_text,
    }
    payload["request_id"] = hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:20]
    return payload


def write_request(data: Any, *, task: str = "", output_path: str | Path | None = None) -> dict:
    """Persist a bounded clarification request atomically for a CLI or CI operator."""
    payload = normalize_request(data, task=task)
    target = Path(output_path or os.getenv("DW_CLARIFICATION_OUTPUT", ".dw/clarification-request.json"))
    if target.is_symlink():
        raise ClarificationError("Clarification output path cannot be a symlink.")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not target.is_file():
        raise ClarificationError("Clarification output target must be a regular file.")
    fd, temporary = tempfile.mkstemp(prefix=".dw-clarification-", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return payload


def read_request(path: str | Path = ".dw/clarification-request.json") -> dict:
    target = Path(path)
    if target.is_symlink() or not target.is_file():
        raise ClarificationError("No safe pending clarification request was found.")
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != 1 or data.get("status") != "NEEDS_INPUT":
        raise ClarificationError("Pending clarification request has an unsupported format.")
    normalized = normalize_request(data, task=data.get("task", ""))
    if data.get("request_id") != normalized["request_id"]:
        raise ClarificationError("Pending clarification request ID does not match its contents.")
    return normalized


def save_answer(answer: str, *, request_path: str | Path = ".dw/clarification-request.json",
                output_path: str | Path = ".dw/clarification-answer.json") -> dict:
    """Bind an operator answer to the exact pending request, preventing stale replies."""
    if not isinstance(answer, str) or not answer.strip() or len(answer.strip()) > 4000:
        raise ClarificationError("Answer must contain 1-4000 characters.")
    request = read_request(request_path)
    target = Path(output_path)
    if target.is_symlink():
        raise ClarificationError("Clarification answer path cannot be a symlink.")
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": 1,
        "status": "ANSWERED",
        "request_id": request["request_id"],
        "answer": answer.strip(),
    }
    fd, temporary = tempfile.mkstemp(prefix=".dw-answer-", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return payload


def consume_answer(*, request_path: str | Path = ".dw/clarification-request.json",
                   answer_path: str | Path = ".dw/clarification-answer.json") -> str | None:
    """Return an answer only when it belongs to the current pending question."""
    try:
        request = read_request(request_path)
        target = Path(answer_path)
        if target.is_symlink() or not target.is_file():
            return None
        answer = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    if (not isinstance(answer, dict) or answer.get("schema") != 1
            or answer.get("status") != "ANSWERED"
            or answer.get("request_id") != request["request_id"]):
        return None
    value = answer.get("answer")
    return value.strip() if isinstance(value, str) and value.strip() else None
