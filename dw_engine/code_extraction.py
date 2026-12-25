"""Conservative extraction of model-generated source from Markdown responses."""
from __future__ import annotations

import re

_FENCE = re.compile(r"(?m)^\s*```([A-Za-z0-9_+.-]*)\s*\n(.*?)^\s*```\s*$", re.DOTALL)


def extract_code(raw: str, language: str) -> str:
    """Extract one fenced code block; reject ambiguous/mixed fenced output.

    Unfenced output is preserved verbatim for downstream syntax validation.
    Surrounding prose is discarded only when exactly one fence is present.
    """
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("model response is empty")
    matches = list(_FENCE.finditer(raw.strip()))
    if not matches:
        return raw.strip()
    if len(matches) != 1:
        raise ValueError("response contains multiple code fences; extraction is ambiguous")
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
