"""Bounded, read-only source search for explicitly selected repositories."""
from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath

from .repository import IGNORED

SOURCE_SUFFIXES = {
    ".py", ".pyi", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx",
    ".java", ".kt", ".kts", ".go", ".rs", ".rb", ".php", ".cs",
    ".c", ".h", ".cpp", ".hpp", ".swift", ".dart", ".sql", ".sh",
}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}
SENSITIVE_NAMES = {"id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"}
SENSITIVE_DIRS = {"secret", "secrets", "credential", "credentials", "private_keys", ".ssh"}
SECRET_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
)


def _valid_prefix(value: str | None) -> tuple[str, ...] | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("path_prefix must be a non-empty POSIX relative path.")
    candidate = PurePosixPath(value)
    if candidate.is_absolute() or any(part in {"", ".", ".."} for part in candidate.parts):
        raise ValueError("path_prefix must remain inside the repository.")
    return candidate.parts


def search_repository(
    root: Path,
    query: str,
    *,
    path_prefix: str | None = None,
    max_files: int = 2000,
    max_results: int = 100,
    max_file_bytes: int = 500_000,
) -> dict:
    """Search UTF-8 source files without executing code or following symlinks."""
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Repository root must be a directory.")
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 200 or "\x00" in query:
        raise ValueError("Search query must contain 1..200 characters.")
    for name, value, low, high in (
        ("max_files", max_files, 1, 10000),
        ("max_results", max_results, 1, 500),
        ("max_file_bytes", max_file_bytes, 1, 2_000_000),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"{name} must be between {low} and {high}.")

    prefix = _valid_prefix(path_prefix)
    if prefix is not None:
        prefix_path = root.joinpath(*prefix)
        cursor = root
        for part in prefix:
            cursor = cursor / part
            if cursor.is_symlink():
                raise ValueError("path_prefix cannot traverse a symbolic link.")
        try:
            resolved_prefix = prefix_path.resolve(strict=True)
        except OSError as exc:
            raise ValueError("path_prefix must identify an existing directory.") from exc
        if root not in resolved_prefix.parents or not resolved_prefix.is_dir():
            raise ValueError("path_prefix must identify a confined directory.")

    needle = query.strip().casefold()
    matches = []
    files_scanned = 0
    truncated = False
    for current, dirs, names in os.walk(root, topdown=True, followlinks=False):
        base = Path(current)
        rel_dir = base.relative_to(root).parts
        dirs[:] = sorted(
            name for name in dirs
            if name not in IGNORED and not (base / name).is_symlink()
            and (prefix is None or
                 tuple((base / name).relative_to(root).parts[:len(prefix)]) == prefix
                 or prefix[:len((base / name).relative_to(root).parts)] == (base / name).relative_to(root).parts)
        )
        if prefix is not None and rel_dir[:len(prefix)] != prefix[:len(rel_dir)]:
            continue
        for name in sorted(names):
            path = base / name
            if path.is_symlink() or not path.is_file() or path.suffix.lower() not in SOURCE_SUFFIXES:
                continue
            rel = path.relative_to(root).as_posix()
            if prefix is not None and not (rel == PurePosixPath(*prefix).as_posix()
                                           or rel.startswith(PurePosixPath(*prefix).as_posix() + "/")):
                continue
            low_name = name.lower()
            relative_parts = {part.lower() for part in path.relative_to(root).parts}
            if (low_name in SENSITIVE_NAMES or low_name == ".env" or low_name.startswith(".env.")
                    or path.suffix.lower() in SENSITIVE_SUFFIXES or relative_parts & SENSITIVE_DIRS):
                continue
            if files_scanned >= max_files:
                truncated = True
                break
            files_scanned += 1
            try:
                if path.stat().st_size > max_file_bytes:
                    continue
                content = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                continue
            for line_number, line in enumerate(content.splitlines(), 1):
                if needle not in line.casefold():
                    continue
                excerpt = line.strip()
                if any(pattern.search(excerpt) for pattern in SECRET_PATTERNS):
                    excerpt = "[redacted: sensitive-looking content]"
                else:
                    excerpt = excerpt[:240]
                matches.append({"path": rel, "line": line_number, "excerpt": excerpt})
                if len(matches) >= max_results:
                    truncated = True
                    break
            if truncated:
                break
        if truncated:
            break
    return {
        "query": query.strip(),
        "files_scanned": files_scanned,
        "match_count": len(matches),
        "matches": matches,
        "truncated": truncated,
    }
