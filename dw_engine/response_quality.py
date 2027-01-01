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
    """Filter complete repeated lines while preserving partial-chunk streaming and cancellation."""
    seen: set[str] = set()
    partial_line = ""
    in_code_fence = False

    for chunk in chunks:
        if not isinstance(chunk, str):
            raise TypeError("Inference stream chunks must be strings.")
        if not chunk:
            continue
        segments = chunk.splitlines(keepends=True)
        if not segments:
            yield chunk
            continue
        for segment in segments:
            has_newline = segment.endswith("\n")
            content = segment[:-1] if has_newline else segment
            if not has_newline:
                partial_line += content
                yield segment
                continue

            line = partial_line + content
            had_partial = bool(partial_line)
            partial_line = ""
            if line.lstrip().startswith((chr(96) * 3, "~~~")):
                in_code_fence = not in_code_fence
            elif not in_code_fence:
                key = _line_key(line)
                if key and key in seen:
                    # A complete duplicate line in this chunk can be skipped.
                    # If part of it was already streamed, stop rather than
                    # joining later output onto a visible duplicate fragment.
                    if had_partial:
                        return
                    continue
                if key:
                    seen.add(key)
                    if len(seen) > max_lines:
                        seen.clear()
                        seen.add(key)
            yield segment
