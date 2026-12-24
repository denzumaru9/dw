"""Opt-in enqueue helpers for privacy-filtered hosted engineering memory."""
from __future__ import annotations

import hashlib
import os
import re
import uuid
from pathlib import Path
from typing import Any

from .memory import EngineeringMemory
from .memory_outbox import MemorySyncOutbox
from .memory_sync_contracts import create_event_envelope


def _language_for_paths(paths: list[str]) -> str:
    suffixes = {Path(path).suffix.lower() for path in paths if isinstance(path, str)}
    mapping = {
        ".py": "python", ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript",
        ".ts": "typescript", ".tsx": "typescript", ".cpp": "cpp", ".cc": "cpp",
        ".cxx": "cpp", ".hpp": "cpp", ".html": "html", ".htm": "html",
        ".css": "css", ".java": "java", ".kt": "kotlin", ".go": "go", ".rs": "rust",
    }
    languages = sorted({mapping[item] for item in suffixes if item in mapping})
    return languages[0] if len(languages) == 1 else "unknown"


def _topic_for_task(task_title: str, changed_paths: list[str]) -> str:
    text = (str(task_title) + " " + " ".join(str(path) for path in changed_paths)).lower()
    categories = (
        ("algorithm", ("algorithm", "flow", "graph", "sort", "search", "optimization")),
        ("parser", ("parse", "parser", "syntax", "html", "xml", "css", "token")),
        ("testing", ("test", "assert", "benchmark", "coverage")),
        ("compiler", ("compiler", "compile", "build", "linker", "toolchain")),
        ("web", ("html", "css", "javascript", "typescript", "frontend", "web")),
        ("database", ("database", "sqlite", "sql", "query", "schema", "d1")),
        ("runtime", ("runtime", "process", "timeout", "async", "thread", "memory")),
        ("architecture", ("architecture", "design", "integration", "interface", "contract")),
    )
    for category, keywords in categories:
        if any(keyword in text for keyword in keywords):
            return category
    return "other"


def _failure_class(check_names: list[str]) -> str:
    text = " ".join(str(item).lower() for item in check_names)
    if any(word in text for word in ("syntax", "parse", "compile error")):
        return "syntax"
    if any(word in text for word in ("type", "tsc", "pyright")):
        return "typecheck"
    if any(word in text for word in ("test", "pytest", "unittest", "jest", "vitest")):
        return "test_assertion"
    if any(word in text for word in ("lint", "ruff", "eslint", "clippy")):
        return "lint"
    if any(word in text for word in ("build", "cmake", "gradle", "maven")):
        return "build"
    return "quality_gate" if check_names else "unknown"


def enqueue_verified_repair_pattern(
    memory: EngineeringMemory,
    *,
    installation_id: str | None,
    task_id: str,
    failure_fingerprint: str,
    repair_fingerprint: str,
    changed_paths: list[str],
    failed_checks: list[str],
    verified_checks: int,
    task_title: str = "",
) -> bool:
    """Queue only hashes and bounded classifications; never source, prompts, or logs."""
    if not isinstance(memory, EngineeringMemory):
        raise TypeError("memory must be an EngineeringMemory instance")
    selected_id = installation_id or os.getenv("DW_MEMORY_INSTALLATION_ID", "")
    if not selected_id:
        return False
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", selected_id):
        raise ValueError("Installation ID is invalid")
    if not isinstance(task_id, str) or not task_id:
        raise ValueError("Task ID is required")
    if not re.fullmatch(r"[a-f0-9]{64}", failure_fingerprint) or not re.fullmatch(r"[a-f0-9]{64}", repair_fingerprint):
        raise ValueError("Repair fingerprints must be SHA-256 digests")
    if not isinstance(changed_paths, list) or len(changed_paths) > 16:
        raise ValueError("Changed path metadata is invalid")
    if isinstance(verified_checks, bool) or not isinstance(verified_checks, int) or not 1 <= verified_checks <= 100:
        raise ValueError("At least one and at most 100 verified checks are required")
    safe_check_names = [str(name)[:80] for name in failed_checks[:20]]
    opaque_task_id = "task-" + hashlib.sha256(task_id.encode("utf-8")).hexdigest()[:16]
    payload = {
        "task_id": opaque_task_id,
        "failure_fingerprint": failure_fingerprint,
        "repair_fingerprint": repair_fingerprint,
        "language": _language_for_paths(changed_paths),
        "topic": _topic_for_task(task_title, changed_paths),
        "failure_class": _failure_class(safe_check_names),
        "resolution_class": "bounded_repair_passed",
        "verified_checks": verified_checks,
    }
    outbox = MemorySyncOutbox(memory)
    with memory._connect() as db:
        latest = db.execute(
            "SELECT COALESCE(MAX(local_sequence),0) FROM sync_outbox WHERE installation_id=?",
            (selected_id,),
        ).fetchone()[0]
    envelope = create_event_envelope(
        event_id=str(uuid.uuid4()),
        installation_id=selected_id,
        local_sequence=int(latest) + 1,
        event_type="verified_repair_pattern",
        payload=payload,
    )
    return outbox.enqueue(envelope)
