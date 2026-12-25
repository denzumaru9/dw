"""Review-only, hash-preconditioned unified patch proposals.

This module never opens, writes, or executes repository files. It accepts source
text supplied by the caller, builds a one-file unified diff, then applies that
diff in memory to prove exact applicability against the supplied base content.
"""
from __future__ import annotations

import ast
import difflib
import hashlib
import re
from dataclasses import asdict, dataclass
from pathlib import PurePosixPath
from typing import Any


class PatchProposalError(ValueError):
    """A patch cannot be safely proposed or verified."""


_MAX_SOURCE_BYTES = 1_000_000
_SHA256 = re.compile(r"[0-9a-f]{64}\\Z")
_HUNK = re.compile(r"@@ -(\\d+)(?:,(\\d+))? \\+(\\d+)(?:,(\\d+))? @@(?:.*)\\n?\\Z")


@dataclass(frozen=True)
class PatchProposal:
    status: str
    target_path: str
    base_sha256: str
    proposed_sha256: str
    unified_diff: str
    changed_lines: int
    verified_in_memory: bool
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _validate_target_path(target_path: str) -> str:
    if not isinstance(target_path, str) or not target_path or "\\x00" in target_path:
        raise PatchProposalError("target path must be a non-empty repository-relative path")
    if "\\\\" in target_path or target_path.startswith("/") or re.match(r"^[A-Za-z]:", target_path):
        raise PatchProposalError("absolute, drive-qualified, and backslash paths are forbidden")
    parts = target_path.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise PatchProposalError("empty, dot, and traversal path components are forbidden")
    path = PurePosixPath(target_path)
    if path.is_absolute() or path.as_posix() != target_path or not path.suffix:
        raise PatchProposalError("target must be a normalized repository-relative file path")
    return target_path


def _content_bytes(content: str, label: str) -> bytes:
    if not isinstance(content, str) or "\\x00" in content:
        raise PatchProposalError(f"{label} must be NUL-free UTF-8 text")
    try:
        encoded = content.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise PatchProposalError(f"{label} is not valid UTF-8 text") from exc
    if len(encoded) > _MAX_SOURCE_BYTES:
        raise PatchProposalError(f"{label} exceeds the {_MAX_SOURCE_BYTES}-byte safety limit")
    return encoded


def apply_unified_diff_in_memory(target_path: str, original_content: str, patch: str) -> str:
    """Apply a strict one-file unified diff to text in memory; never touches disk."""
    target_path = _validate_target_path(target_path)
    source = _content_bytes(original_content, "original content")
    _content_bytes(patch, "patch")
    source_lines = original_content.splitlines(keepends=True)
    patch_lines = patch.splitlines(keepends=True)
    expected_headers = [f"--- a/{target_path}\\n", f"+++ b/{target_path}\\n"]
    if len(patch_lines) < 3 or patch_lines[:2] != expected_headers:
        raise PatchProposalError("patch headers do not identify exactly the authorized target")
    output: list[str] = []
    source_cursor = 0
    patch_cursor = 2
    saw_hunk = False

    while patch_cursor < len(patch_lines):
        header = patch_lines[patch_cursor]
        match = _HUNK.fullmatch(header)
        if not match:
            raise PatchProposalError("malformed unified-diff hunk header")
        saw_hunk = True
        old_start = int(match.group(1))
        old_count = int(match.group(2) or "1")
        new_count = int(match.group(4) or "1")
        position = old_start - 1 if old_count else old_start
        if position < source_cursor or position > len(source_lines):
            raise PatchProposalError("hunk position is outside the original content")
        output.extend(source_lines[source_cursor:position])
        source_cursor = position
        patch_cursor += 1
        consumed = produced = 0

        while patch_cursor < len(patch_lines) and not patch_lines[patch_cursor].startswith("@@ "):
            line = patch_lines[patch_cursor]
            if line.startswith("\\ No newline at end of file"):
                patch_cursor += 1
                continue
            if not line or line[0] not in {" ", "+", "-"}:
                raise PatchProposalError("unsupported unified-diff control line")
            marker, value = line[0], line[1:]
            if marker in {" ", "-"}:
                if source_cursor >= len(source_lines) or source_lines[source_cursor] != value:
                    raise PatchProposalError("patch context does not match the supplied original content")
                source_cursor += 1
                consumed += 1
            if marker in {" ", "+"}:
                output.append(value)
                produced += 1
            patch_cursor += 1

        if consumed != old_count or produced != new_count:
            raise PatchProposalError("unified-diff hunk line counts are inconsistent")

    if not saw_hunk:
        raise PatchProposalError("patch contains no changes")
    output.extend(source_lines[source_cursor:])
    result = "".join(output)
    _content_bytes(result, "patched content")
    return result


def create_patch_proposal(
    target_path: str,
    original_content: str,
    proposed_content: str,
    *,
    expected_base_sha256: str,
) -> PatchProposal:
    """Create and verify a one-file patch against an explicit content hash.

    The proposal is review-only: it returns diff text and does not apply or write it.
    """
    target_path = _validate_target_path(target_path)
    original_bytes = _content_bytes(original_content, "original content")
    proposed_bytes = _content_bytes(proposed_content, "proposed content")
    if not isinstance(expected_base_sha256, str) or not _SHA256.fullmatch(expected_base_sha256):
        raise PatchProposalError("a lowercase 64-character expected base SHA-256 is required")
    base_hash = hashlib.sha256(original_bytes).hexdigest()
    if base_hash != expected_base_sha256:
        raise PatchProposalError("base content hash mismatch; refusing a stale patch proposal")
    if original_content == proposed_content:
        raise PatchProposalError("no-op changes do not produce a patch proposal")
    if target_path.endswith(".py"):
        try:
            ast.parse(proposed_content, filename=target_path)
        except SyntaxError as exc:
            raise PatchProposalError(f"proposed Python source has invalid syntax: {exc.msg}") from exc

    diff_lines = difflib.unified_diff(
        original_content.splitlines(keepends=True),
        proposed_content.splitlines(keepends=True),
        fromfile=f"a/{target_path}",
        tofile=f"b/{target_path}",
        n=3,
        lineterm="\\n",
    )
    patch = "".join(diff_lines)
    reapplied = apply_unified_diff_in_memory(target_path, original_content, patch)
    if reapplied != proposed_content:
        raise PatchProposalError("in-memory patch verification did not reproduce proposed content")
    changed = sum(1 for line in patch.splitlines() if line.startswith(("+", "-")) and not line.startswith(("+++", "---")))
    return PatchProposal(
        "ready_for_review",
        target_path,
        base_hash,
        hashlib.sha256(proposed_bytes).hexdigest(),
        patch,
        changed,
        True,
        "One-file patch was reproduced exactly in memory; no repository file was read or written.",
    )
