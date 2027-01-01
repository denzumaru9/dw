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


_REQUEST_LINE = re.compile(r"^\s*(?:(?:[-*+])|(?:\d{1,3}[.)]))\s+(.+?)\s*$")
_ACTION_PREFIX = re.compile(r"^(?:tolong\s+)?(?:jelaskan|uraikan|sebutkan|cantumkan|bandingkan|analisis|terangkan)\s+", re.I)


def _normalize_requirement(value: str) -> str:
    tokens = re.findall(r"[\w-]+", value.casefold())
    # DW is a scope qualifier in requests such as "kemampuan DW".
    if len(tokens) > 1 and "dw" in tokens:
        tokens = [token for token in tokens if token != "dw"] or tokens
    # Normalize the common Indonesian possessive suffix without broad semantic guessing.
    return " ".join(token[:-3] if token.endswith("nya") and len(token) > 5 else token for token in tokens)


def extract_answer_requirements(request: str) -> list[str]:
    """Extract only explicit list items or clearly enumerated request clauses."""
    if not isinstance(request, str) or not request.strip():
        return []
    lines = [_REQUEST_LINE.match(line) for line in request.splitlines()]
    explicit = [match.group(1).strip(" .:;") for match in lines if match]
    if len(explicit) >= 2:
        return list(dict.fromkeys(item for item in explicit if item))[:12]
    compact = " ".join(request.split())
    action = _ACTION_PREFIX.match(compact)
    if not action:
        return []
    remainder = compact[action.end():].rstrip("?.! ")
    parts = re.split(r"\s*(?:,|;|\bdan\b|\bserta\b|\band\b)\s*", remainder, flags=re.I)
    requirements = [part.strip(" .:;") for part in parts if len(_normalize_requirement(part)) >= 2]
    return requirements[:12] if len(requirements) >= 2 else []


def verify_answer_completeness(request: str, answer: str) -> dict:
    """Check explicit multi-part coverage without claiming factual truth or calibrated confidence."""
    requirements = extract_answer_requirements(request)
    if not requirements:
        return {"status": "not_applicable", "requirements": [], "covered": [], "missing": []}
    answer_text = answer if isinstance(answer, str) else ""
    normalized_segments = [
        _normalize_requirement(segment)
        for segment in re.split(r"[.!?;\n]+", answer_text)
        if segment.strip()
    ]
    covered, missing, coverage = [], [], []
    for item in requirements:
        normalized = _normalize_requirement(item)
        tokens = set(normalized.split())
        best_segment = max(
            normalized_segments,
            key=lambda segment: len(tokens & set(segment.split())) / max(1, len(tokens)),
            default="",
        )
        matched_tokens = sorted(tokens & set(best_segment.split()))
        overlap = len(matched_tokens) / max(1, len(tokens))
        # Prefer conservative coverage: a partial keyword overlap must not
        # silently certify a requested multi-token item as answered.
        is_covered = bool(normalized and (
            normalized in best_segment or (len(tokens) > 1 and overlap >= 0.8)
        ))
        (covered if is_covered else missing).append(item)
        coverage.append({
            "requirement": item,
            "matched_tokens": matched_tokens,
            "token_coverage": round(overlap, 4),
            "covered": is_covered,
        })
    return {
        "status": "complete" if not missing else "incomplete",
        "requirements": requirements,
        "covered": covered,
        "missing": missing,
        "coverage": coverage,
    }
