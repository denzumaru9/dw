"""Review-only structural impact analysis for one-file Python patch proposals.

The analyzer compares caller-supplied source snapshots. It never reads or writes
repository files, executes code, imports analyzed modules, or accesses network.
"""
from __future__ import annotations

import ast
import hashlib
import re
from dataclasses import asdict, dataclass
from typing import Any

from .native_patch import PatchProposalError, _content_bytes, _validate_target_path


@dataclass(frozen=True)
class SymbolChange:
    name: str
    kind: str
    change: str


@dataclass(frozen=True)
class PatchImpactReport:
    status: str
    target_path: str
    base_sha256: str
    proposed_sha256: str
    symbols: tuple[SymbolChange, ...]
    imports_added: tuple[str, ...]
    imports_removed: tuple[str, ...]
    top_level_statement_counts: tuple[int, int]
    syntax_valid: bool
    risk_level: str
    risk_reasons: tuple[str, ...]
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["symbols"] = [asdict(item) for item in self.symbols]
        for key in ("imports_added", "imports_removed", "top_level_statement_counts",
                    "risk_reasons", "limitations"):
            result[key] = list(result[key])
        return result


def _symbol_map(tree: ast.Module) -> dict[tuple[str, str], str]:
    found: dict[tuple[str, str], str] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            kind = "class" if isinstance(node, ast.ClassDef) else "function"
            normalized = ast.dump(node, annotate_fields=True, include_attributes=False)
            found[(kind, node.name)] = normalized
    return found


def _imports(tree: ast.Module) -> set[str]:
    values: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            values.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            prefix = "." * node.level + (node.module or "")
            values.update(prefix + ":" + alias.name for alias in node.names)
    return values


def analyze_python_patch_impact(
    target_path: str,
    original_content: str,
    proposed_content: str,
    *,
    expected_base_sha256: str,
) -> PatchImpactReport:
    """Compare Python module structure and return conservative risk signals."""
    path = _validate_target_path(target_path)
    if not path.endswith(".py"):
        raise PatchProposalError("structural impact analysis currently supports Python files only")
    old_bytes = _content_bytes(original_content, "original content")
    new_bytes = _content_bytes(proposed_content, "proposed content")
    if not isinstance(expected_base_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_base_sha256):
        raise PatchProposalError("a lowercase 64-character expected base SHA-256 is required")
    old_hash = hashlib.sha256(old_bytes).hexdigest()
    if old_hash != expected_base_sha256:
        raise PatchProposalError("base content hash mismatch; refusing stale impact analysis")
    if original_content == proposed_content:
        raise PatchProposalError("no-op changes do not need impact analysis")

    try:
        old_tree = ast.parse(original_content, filename=path)
        new_tree = ast.parse(proposed_content, filename=path)
    except SyntaxError as exc:
        raise PatchProposalError(f"Python syntax validation failed: {exc.msg}") from exc

    before, after = _symbol_map(old_tree), _symbol_map(new_tree)
    changes: list[SymbolChange] = []
    for key in sorted(set(before) | set(after)):
        if key not in before:
            changes.append(SymbolChange(key[1], key[0], "added"))
        elif key not in after:
            changes.append(SymbolChange(key[1], key[0], "removed"))
        elif before[key] != after[key]:
            changes.append(SymbolChange(key[1], key[0], "modified"))

    old_imports, new_imports = _imports(old_tree), _imports(new_tree)
    added_imports = tuple(sorted(new_imports - old_imports))
    removed_imports = tuple(sorted(old_imports - new_imports))
    reasons: list[str] = []
    if any(item.change == "removed" for item in changes):
        reasons.append("top_level_symbol_removed")
    if any(item.change == "modified" for item in changes):
        reasons.append("top_level_symbol_modified")
    if added_imports:
        reasons.append("new_import_dependency")
    if removed_imports:
        reasons.append("import_removed")
    ignored = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)
    old_exec = sum(not isinstance(node, ignored) for node in old_tree.body)
    new_exec = sum(not isinstance(node, ignored) for node in new_tree.body)
    # A module docstring is documentation, not a new runtime action for triage.
    if old_tree.body and isinstance(old_tree.body[0], ast.Expr) and isinstance(
        old_tree.body[0].value, (ast.Str, ast.Constant)
    ) and isinstance(getattr(old_tree.body[0].value, "value", None), str):
        old_exec -= 1
    if new_tree.body and isinstance(new_tree.body[0], ast.Expr) and isinstance(
        new_tree.body[0].value, (ast.Str, ast.Constant)
    ) and isinstance(getattr(new_tree.body[0].value, "value", None), str):
        new_exec -= 1
    if new_exec > old_exec:
        reasons.append("additional_module_level_executable_statements")
    elif new_exec < old_exec:
        reasons.append("module_level_executable_statement_removed")

    if any(item.change == "removed" for item in changes) or new_exec > old_exec:
        risk = "high"
    elif reasons:
        risk = "medium"
    else:
        risk = "low"

    return PatchImpactReport(
        status="analyzed",
        target_path=path,
        base_sha256=old_hash,
        proposed_sha256=hashlib.sha256(new_bytes).hexdigest(),
        symbols=tuple(changes),
        imports_added=added_imports,
        imports_removed=removed_imports,
        top_level_statement_counts=(len(old_tree.body), len(new_tree.body)),
        syntax_valid=True,
        risk_level=risk,
        risk_reasons=tuple(dict.fromkeys(reasons)),
        limitations=(
            "AST comparison does not prove behavioral correctness or security.",
            "Dynamic imports, reflection, runtime effects, and cross-file dependencies are not resolved.",
            "Risk levels are conservative review triage signals, not approval decisions.",
            "Only top-level function, async-function, and class symbols are compared.",
        ),
    )
