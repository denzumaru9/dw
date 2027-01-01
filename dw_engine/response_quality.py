"""Small deterministic output-quality guards for constrained local language models."""
from __future__ import annotations

import re
from collections.abc import Iterable, Iterator


_NUMBERED_PREFIX = re.compile(r"^\s*(?:(?:[-*+])|(?:\d{1,3}[.)]))\s+")


def _line_key(line: str) -> str:
    stripped = line.strip()
    is_list_item = bool(_NUMBERED_PREFIX.match(stripped))
    normalized = _NUMBERED_PREFIX.sub("", stripped)
    normalized = " ".join(normalized.casefold().split())
    return normalized if normalized and (len(normalized) >= 24 or is_list_item) else ""


def deduplicate_repeated_lines(text: str, *, max_lines: int = 512) -> str:
    """Remove exact repeated long lines, ignoring list numbering, without rewriting content."""
    if not isinstance(text, str) or not text:
        return ""
    seen: set[str] = set()
    output: list[str] = []
    in_code_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            output.append(line)
            in_code_fence = not in_code_fence
            continue
        if in_code_fence:
            output.append(line)
            continue
        key = _line_key(line)
        if key and key in seen:
            continue
        if key:
            seen.add(key)
            if len(seen) > max_lines:
                seen = set(list(seen)[-max_lines:])
        output.append(line)
    return "\n".join(output).strip()


def deduplicate_stream(chunks: Iterable[str], *, max_lines: int = 512) -> Iterator[str]:
    """Filter repeated lines incrementally so Terminal streaming remains enabled."""
    seen: set[str] = set()
    pending = ""
    in_code_fence = False

    def accept(line: str) -> bool:
        nonlocal in_code_fence
        if line.lstrip().startswith(("```", "~~~")):
            in_code_fence = not in_code_fence
            return True
        if in_code_fence:
            return True
        key = _line_key(line)
        if not key:
            return True
        if key in seen:
            return False
        seen.add(key)
        if len(seen) > max_lines:
            # Keep the newest keys; this is a bounded quality guard, not a memory store.
            seen.clear()
            seen.add(key)
        return True

    for chunk in chunks:
        if not isinstance(chunk, str):
            raise TypeError("Inference stream chunks must be strings.")
        pending += chunk
        while "\n" in pending:
            line, pending = pending.split("\n", 1)
            if accept(line):
                yield line + "\n"
    if pending and accept(pending):
        yield pending


