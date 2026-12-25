"""Complete tracked-repository inventory and static dependency graph.

This module accounts for every Git-tracked file, not only selected runtime modules.
It distinguishes inventory/ownership from behavioral proof: static edges never imply
that a component's runtime contract or acceptance behavior has been validated.
"""
from __future__ import annotations

import ast
import hashlib
from collections import Counter
from pathlib import Path
import re
import subprocess
from typing import Any


IGNORED_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".pdf", ".zip", ".gz", ".gguf", ".bin"}
CODE_SUFFIXES = {".py", ".pyi", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".kt", ".kts", ".java", ".sql", ".sh"}
SYMBOL_RE = re.compile(
    r"(?m)^\s*(?:export\s+)?(?:async\s+)?(?:class|function|interface|type|enum|const|let|fun|def)\s+([A-Za-z_$][\w$]*)"
)
IMPORT_RE = re.compile(r"(?m)^\s*import\s+(?:[^;]+?\s+from\s+)?[\"']([^\"']+)[\"']")


def _tracked_paths(root: Path) -> tuple[list[str], str]:
    try:
        result = subprocess.run(
            ["git", "ls-files", "-z"], cwd=root, capture_output=True,
            check=True, timeout=20, shell=False,
        )
        return sorted(x.decode("utf-8") for x in result.stdout.split(b"\0") if x), "git_tracked"
    except (OSError, subprocess.SubprocessError):
        paths = []
        for base, dirs, names in __import__("os").walk(root):
            dirs[:] = [d for d in dirs if d not in {".git", ".venv", "venv", "__pycache__", "node_modules", "build", "dist"}]
            for name in names:
                paths.append((Path(base) / name).relative_to(root).as_posix())
        return sorted(paths), "filesystem_fallback"


def _owner(path: str) -> tuple[str, str, str]:
    p = Path(path)
    parts = p.parts
    if path.startswith("tests/"):
        return "test_suite", "test", "ci_or_local_test"
    if path.startswith(".github/"):
        return "github_automation", "workflow_or_policy", "github_actions"
    if path.startswith("android/"):
        return "android_terminal_client", "device_client_or_build", "android_build_or_device"
    if path.startswith("services/dw-memory-gateway/"):
        return "hosted_memory_gateway", "gateway_or_migration", "external_service"
    if path.startswith("services/dw-memory-service/"):
        return "hosted_memory_service", "service_or_migration", "external_service"
    if path.startswith("dw_engine/brain/"):
        return "unified_brain", "control_plane", "runtime"
    if path.startswith("dw_engine/"):
        return "dw_engine", "runtime_library", "runtime_or_explicit_capability"
    if path.startswith("scripts/"):
        return "engineering_and_operations_scripts", "script", "explicit_cli_or_ci"
    if path.startswith("benchmarks/"):
        return "benchmark_contracts", "benchmark_data", "benchmark_runner"
    if path.startswith("docs/") or p.suffix.lower() in {".md", ".txt"}:
        return "project_documentation", "documentation", "human_or_tool_reference"
    if path in {"deterministic_worker.py", "dw_context_engine.py", "engineering_memory.py",
                "gemini_runner.py", "independent_reviewer.py", "llm_provider.py",
                "local_coding_engine.py", "recovery_agent.py", "roadmap_dispatcher.py"}:
        return "root_runtime_adapters", "runtime_adapter", "runtime_or_explicit_capability"
    if path in {"roadmap_execution.json", "roadmap_evidence.json", "deterministic_tasks.json"}:
        return "roadmap_and_task_state", "state_or_contract", "roadmap_dispatcher"
    if path.startswith("services/"):
        return "hosted_services", "service_support", "external_service"
    if path.startswith("android/"):
        return "android_terminal_client", "device_client", "android_build_or_device"
    if p.name in {".gitignore", ".dockerignore"}:
        return "repository_configuration", "ignore_policy", "build_or_git"
    if p.suffix.lower() in {".yml", ".yaml"}:
        return "repository_automation", "automation_configuration", "github_actions_or_tooling"
    if p.suffix.lower() in {".json", ".toml", ".ini", ".properties", ".example"}:
        return "repository_configuration", "configuration_or_contract", "consumer_specific"
    if p.suffix.lower() in IGNORED_SUFFIXES:
        return "repository_assets", "binary_asset", "consumer_specific"
    return "unclassified", "unclassified", "requires_explicit_owner"


def _python_module(path: str) -> str:
    p = Path(path)
    if p.name == "__init__.py":
        return ".".join(p.parent.parts)
    return ".".join(p.with_suffix("").parts)


def _python_imports(path: str, source: str) -> list[str]:
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError:
        return []
    module = _python_module(path)
    package = module.rpartition(".")[0]
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base_parts = package.split(".") if package else []
                if node.level > 1:
                    base_parts = base_parts[: max(0, len(base_parts) - node.level + 1)]
                base = ".".join([*base_parts, node.module or ""]).strip(".")
            else:
                base = node.module or ""
            if base:
                imports.add(base)
    return sorted(imports)


def audit_complete_repository(root: Path) -> dict[str, Any]:
    root = Path(root).resolve(strict=True)
    paths, inventory_source = _tracked_paths(root)
    files: list[dict[str, Any]] = []
    module_by_path = {p: _python_module(p) for p in paths if p.endswith(".py")}
    known_modules = set(module_by_path.values())
    python_import_edges: set[tuple[str, str]] = set()
    parse_failures: list[dict[str, str]] = []
    total_symbols = 0
    code_count = 0
    python_symbols_by_module: dict[str, set[str]] = {}
    python_calls_by_module: dict[str, set[str]] = {}
    for path in paths:
        owner, role, activation = _owner(path)
        suffix = Path(path).suffix.lower()
        full_path = root / path
        exists = full_path.is_file()
        record: dict[str, Any] = {
            "path": path, "owner": owner, "role": role,
            "activation_boundary": activation, "suffix": suffix or "[none]",
            "exists": exists,
        }
        if exists:
            raw = full_path.read_bytes()
            record["byte_size"] = len(raw)
            record["sha256"] = hashlib.sha256(raw).hexdigest()
        if suffix in CODE_SUFFIXES and record["exists"]:
            code_count += 1
            try:
                source = (root / path).read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                source = ""
                record["read_error"] = True
            if suffix in {".py", ".pyi"}:
                try:
                    tree = ast.parse(source, filename=path)
                    symbols = [
                        node.name for node in ast.walk(tree)
                        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                    ]
                    calls = set()
                    for node in ast.walk(tree):
                        if isinstance(node, ast.Call):
                            if isinstance(node.func, ast.Name):
                                calls.add(node.func.id)
                            elif isinstance(node.func, ast.Attribute):
                                calls.add(node.func.attr)
                    python_symbols_by_module[module_by_path[path]] = set(symbols)
                    python_calls_by_module[module_by_path[path]] = calls
                    imports = _python_imports(path, source)
                    parse_status = "parsed"
                    for imported in imports:
                        candidates = [imported]
                        candidates.extend(imported + "." + part for part in ("__init__",))
                        for candidate in candidates:
                            if candidate in known_modules and candidate != module_by_path[path]:
                                python_import_edges.add((module_by_path[path], candidate))
                except SyntaxError as exc:
                    symbols, imports, parse_status = [], [], "syntax_error"
                    parse_failures.append({"path": path, "error": str(exc)})
            else:
                symbols = SYMBOL_RE.findall(source)
                imports = IMPORT_RE.findall(source)
                parse_status = "lexically_indexed"
            total_symbols += len(symbols)
            record.update({
                "parse_status": parse_status,
                "symbol_count": len(symbols),
                "symbols": sorted(set(symbols)),
                "imports": imports,
                **({"call_names": sorted(python_calls_by_module.get(module_by_path.get(path, ""), set()))}
                   if suffix in {".py", ".pyi"} else {}),
            })
        files.append(record)

    owner_counts = Counter(item["owner"] for item in files)
    role_counts = Counter(item["role"] for item in files)
    suffix_counts = Counter(item["suffix"] for item in files)
    missing = [item["path"] for item in files if not item["exists"]]
    unowned = [item["path"] for item in files if item["owner"] == "unclassified"]
    edges = [{"from": a, "to": b} for a, b in sorted(python_import_edges)]
    symbol_owners: dict[str, set[str]] = {}
    for module, symbols in python_symbols_by_module.items():
        for symbol in symbols:
            symbol_owners.setdefault(symbol, set()).add(module)
    call_edges = sorted({
        (caller, target)
        for caller, calls in python_calls_by_module.items()
        for call in calls
        for target in symbol_owners.get(call, set())
        if target != caller
    })
    status = "inventory_complete" if not missing and not unowned and not parse_failures else "inventory_gaps"
    return {
        "schema_version": 1,
        "repository": root.name,
        "status": status,
        "inventory_source": inventory_source,
        "tracked_file_count": len(paths),
        "accounted_file_count": len(files),
        "unowned_file_count": len(unowned),
        "missing_file_count": len(missing),
        "code_file_count": code_count,
        "indexed_symbol_count": total_symbols,
        "python_parse_failure_count": len(parse_failures),
        "file_counts_by_owner": dict(sorted(owner_counts.items())),
        "file_counts_by_role": dict(sorted(role_counts.items())),
        "file_counts_by_suffix": dict(sorted(suffix_counts.items())),
        "missing_files": missing,
        "unowned_files": unowned,
        "python_parse_failures": parse_failures,
        "python_internal_import_edge_count": len(edges),
        "python_internal_import_edges": edges,
        "python_potential_call_edge_count": len(call_edges),
        "python_potential_call_edges": [
            {"from": caller, "to": target, "basis": "same-name AST call candidate; runtime trace not proven"}
            for caller, target in call_edges
        ],
        "files": files,
        "limitations": [
            "Complete tracked-file accounting is not proof that every file is behaviorally integrated.",
            "Python internal import edges are static dependencies, not runtime call traces.",
            "TypeScript, Kotlin, shell and SQL symbols/imports are lexically indexed, not compiler-resolved.",
            "Human documentation, fixtures and configuration are assigned explicit owners and activation boundaries; they are not runtime-callable modules.",
            "Unreferenced files require human/contract classification; they must not be auto-wired merely to increase graph density.",
        ],
    }
