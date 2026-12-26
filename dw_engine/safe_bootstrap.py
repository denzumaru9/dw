"""Exact-path safe-bootstrap authorization for creating new source files.

The allowlist is supplied by a trusted dispatcher before model inference. Model
output is never consulted when constructing or expanding this immutable grant.
"""
from __future__ import annotations

import json
from pathlib import Path, PurePosixPath

from .paths import UnsafePath, confined_path

_ALLOWED_ROOTS = ("src/", "app/", "lib/", "scripts/")
_ALLOWED_EXTENSIONS = {
    ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".kt", ".java",
    ".xml", ".css", ".scss", ".json", ".md", ".yml", ".yaml", ".toml",
    ".txt", ".sh", ".sql", ".html", ".htm", ".svg", ".cpp", ".cc",
    ".cxx", ".hpp", ".hh", ".hxx", ".h",
}
_BLOCKED_PARTS = {
    "auth", "authentication", "authorization", "security", "permission",
    "permissions", "identity", "session", "crypto", "cryptography",
    "secret", "secrets", "credential", "credentials", "private_keys",
    ".ssh", "billing", "payment", "deploy", "deployment", "production",
}
_BLOCKED_NAMES = {
    ".env", "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa",
    "package.json", "pnpm-lock.yaml", "yarn.lock", "package-lock.json",
}
_BLOCKED_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}
_SENSITIVE_NAME_MARKERS = (
    "secret", "credential", "private_key", "id_rsa", "token", "password", "api_key",
)


def _validate_exact_path(raw_path: object, root: Path) -> str | None:
    if not isinstance(raw_path, str) or not raw_path or len(raw_path) > 240:
        return "each grant must be a non-empty relative path no longer than 240 characters"
    if "\\" in raw_path or raw_path.startswith("/") or "\x00" in raw_path:
        return "absolute paths, NUL bytes, and backslash separators are prohibited"
    if any(char in raw_path for char in "*?[]{}"):
        return "wildcards and pattern syntax are prohibited; grants must be exact paths"
    path = PurePosixPath(raw_path)
    if path.as_posix() != raw_path or any(part in {"", ".", ".."} for part in path.parts):
        return "path must already be normalized and may not contain traversal or dot segments"
    if not any(raw_path.startswith(prefix) for prefix in _ALLOWED_ROOTS):
        return "new files are limited to src/, app/, lib/, or scripts/"
    if path.suffix.lower() not in _ALLOWED_EXTENSIONS:
        return "file extension is not in the source allowlist"
    parts = {part.lower() for part in path.parts}
    stem_parts = set(path.stem.lower().replace("-", "_").split("_"))
    if parts & _BLOCKED_PARTS or stem_parts & _BLOCKED_PARTS:
        return "sensitive authentication, security, credential, deployment, and payment paths are prohibited"
    name = path.name.lower()
    if (name in _BLOCKED_NAMES or name.startswith(".env.")
            or any(marker in name for marker in _SENSITIVE_NAME_MARKERS)):
        return "sensitive files, dependency manifests, and lockfiles are prohibited"
    if path.suffix.lower() in _BLOCKED_SUFFIXES:
        return "private-key and certificate file types are prohibited"
    try:
        target = confined_path(root, raw_path, must_exist=False)
    except (UnsafePath, OSError, RuntimeError, ValueError):
        return "path traverses a symlink or escapes the repository"
    root_resolved = root.resolve()
    if root_resolved not in target.parents:
        return "path must remain inside the repository"
    if target.exists():
        return "new-file grant must name a path that does not already exist"
    if not target.parent.is_dir():
        return "parent directory must already exist"
    return None


def parse_bootstrap_allowed_paths(raw: str, root: Path, *, max_paths: int = 8):
    """Parse a JSON array of exact new-file grants; invalid input fails closed."""
    if not raw:
        return frozenset(), None
    try:
        values = json.loads(raw)
    except (TypeError, ValueError):
        return frozenset(), "DW_BOOTSTRAP_ALLOWED_PATHS must be a JSON array"
    if not isinstance(values, list) or not values or len(values) > max_paths:
        return frozenset(), f"authorization must be a non-empty JSON array of at most {max_paths} exact paths"
    if any(not isinstance(value, str) for value in values):
        return frozenset(), "every authorization entry must be a string path"
    if len(set(values)) != len(values):
        return frozenset(), "duplicate new-file paths are prohibited"
    accepted = []
    for value in values:
        error = _validate_exact_path(value, root)
        if error:
            return frozenset(), f"{value!r}: {error}"
        accepted.append(value)
    return frozenset(accepted), None


def is_authorized_new_file(path: str, root: Path, authorized_paths) -> bool:
    """Re-check a still-absent path against the exact immutable grant."""
    if path not in authorized_paths:
        return False
    return _validate_exact_path(path, root) is None
