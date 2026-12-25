"""Conservative extraction of model-generated source from Markdown responses."""
from __future__ import annotations

import re

_FENCE = re.compile(r"(?m)^\s*```([A-Za-z0-9_+.-]*)\s*\n(.*?)^\s*```\s*$", re.DOTALL)
_FENCE_MARKER = re.compile(r"(?m)^\s*```")


def extract_code(raw: str, language: str) -> str:
    """Extract one fenced code block; reject ambiguous/mixed fenced output.

    Unfenced output is preserved verbatim for downstream syntax validation.
    Surrounding prose is discarded only when exactly one complete fence exists.
    """
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("model response is empty")
    text = raw.strip()
    markers = list(_FENCE_MARKER.finditer(text))
    if not markers:
        return text
    matches = list(_FENCE.finditer(text))
    if len(markers) != 2 or len(matches) != 1:
        raise ValueError("response contains malformed fences or multiple code fences")
    match = matches[0]
    label = match.group(1).lower()
    accepted = {
        "python": {"python", "py"},
        "javascript": {"javascript", "js", "node"},
        "cpp": {"cpp", "c++", "cxx"},
        "html": {"html", "htm"},
        "css": {"css"},
    }.get(language.lower(), {language.lower()})
    if label and label not in accepted:
        raise ValueError(f"fence language {label!r} does not match {language!r}")
    source = match.group(2).strip()
    if not source:
        raise ValueError("code fence is empty")
    return source
