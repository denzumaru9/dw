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
    if path.startswith("dw_training/"):
        return "native_training", "training_lifecycle", "explicit_local_training"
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
                "gemini_runner.py", "independent_reviewer.py", "inferway_provider.py", "llm_provider.py",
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


def _python_package(path: str) -> str:
    module = _python_module(path)
    return module if Path(path).name == "__init__.py" else module.rpartition(".")[0]


def _python_imports(path: str, source: str) -> list[str]:
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError:
        return []
    module = _python_module(path)
    package = _python_package(path)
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



def _resolve_from_module(path: str, node: ast.ImportFrom) -> str:
    package = _python_package(path)
    if not node.level:
        return node.module or ""
    base_parts = package.split(".") if package else []
    if node.level > 1:
        base_parts = base_parts[: max(0, len(base_parts) - node.level + 1)]
    return ".".join([*base_parts, node.module or ""]).strip(".")


def _python_import_bindings(path: str, tree: ast.AST, known_modules: set[str],
                            symbols_by_module: dict[str, set[str]]) -> list[dict[str, Any]]:
    """Resolve internal imports to referenced names and source-level call expressions."""
    caller = _python_module(path)
    nodes = list(ast.walk(tree))
    bindings: list[dict[str, Any]] = []
    for node in nodes:
        if isinstance(node, ast.ImportFrom):
            base = _resolve_from_module(path, node)
            for alias in node.names:
                target, symbol = base, alias.name
                if alias.name != "*" and base + "." + alias.name in known_modules:
                    target, symbol = base + "." + alias.name, None
                if target not in known_modules:
                    continue
                local = alias.asname or alias.name
                if alias.name == "*":
                    bindings.append({"target_module": target, "symbol": "*", "local_name": "*",
                                     "line": node.lineno, "reference_count": None,
                                     "call_count": None, "resolution": "wildcard_import_dynamic"})
                    continue
                refs = sum(1 for item in nodes if isinstance(item, ast.Name)
                           and item.id == local and isinstance(item.ctx, ast.Load))
                calls = sum(1 for item in nodes if isinstance(item, ast.Call)
                            and isinstance(item.func, ast.Name) and item.func.id == local)
                bindings.append({
                    "target_module": target, "symbol": symbol, "local_name": local,
                    "line": node.lineno, "reference_count": refs, "call_count": calls,
                    "resolution": "package_reexport" if Path(path).name == "__init__.py" else (
                        "imported_symbol" if symbol in symbols_by_module.get(target, set())
                        else "imported_name_not_indexed"
                    ),
                })
        elif isinstance(node, ast.Import):
            for alias in node.names:
                target = alias.name
                if target not in known_modules:
                    continue
                if alias.asname:
                    local = alias.asname
                elif "." not in alias.name:
                    local = alias.name
                else:
                    continue
                refs = sum(1 for item in nodes if isinstance(item, ast.Name)
                           and item.id == local and isinstance(item.ctx, ast.Load))
                target_symbols = symbols_by_module.get(target, set())
                referenced_symbols = sorted({
                    item.attr for item in nodes
                    if isinstance(item, ast.Attribute)
                    and isinstance(item.value, ast.Name)
                    and item.value.id == local
                })
                calls = sum(1 for item in nodes if isinstance(item, ast.Call)
                            and isinstance(item.func, ast.Attribute)
                            and isinstance(item.func.value, ast.Name)
                            and item.func.value.id == local and item.func.attr in target_symbols)
                bindings.append({
                    "target_module": target, "symbol": None, "local_name": local,
                    "line": node.lineno, "reference_count": refs, "call_count": calls,
                    "referenced_symbols": referenced_symbols,
                    "resolution": "module_alias",
                })
    return bindings

def audit_complete_repository(root: Path) -> dict[str, Any]:
    root = Path(root).resolve(strict=True)
    paths, inventory_source = _tracked_paths(root)
    files: list[dict[str, Any]] = []
    module_by_path = {p: _python_module(p) for p in paths if p.endswith((".py", ".pyi"))}
    known_modules = set(module_by_path.values())
    python_import_edges: set[tuple[str, str]] = set()
    parse_failures: list[dict[str, str]] = []
    total_symbols = 0
    code_count = 0
    python_symbols_by_module: dict[str, set[str]] = {}
    python_calls_by_module: dict[str, set[str]] = {}
    python_source_by_path: dict[str, str] = {}
    file_records_by_path: dict[str, dict[str, Any]] = {}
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
                python_source_by_path[path] = source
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
        file_records_by_path[path] = record

    binding_reference_edges: set[tuple[str, str]] = set()
    binding_call_edges: set[tuple[str, str]] = set()
    package_reexport_edges: set[tuple[str, str]] = set()
    unused_internal_imports: list[dict[str, Any]] = []
    for path, source in python_source_by_path.items():
        try:
            tree = ast.parse(source, filename=path)
        except SyntaxError:
            continue
        bindings = _python_import_bindings(path, tree, known_modules, python_symbols_by_module)
        file_records_by_path[path]["internal_import_bindings"] = bindings
        caller = module_by_path[path]
        for binding in bindings:
            target = binding["target_module"]
            if binding["reference_count"] is None:
                continue
            if binding["reference_count"] > 0:
                binding_reference_edges.add((caller, target))
            elif binding["resolution"] == "package_reexport":
                package_reexport_edges.add((caller, target))
            else:
                unused_internal_imports.append({
                    "path": path, **binding,
                    "basis": "internal import alias has no AST load reference; dynamic use is not excluded",
                })
            if binding["call_count"] and binding["call_count"] > 0:
                binding_call_edges.add((caller, target))


    symbol_reference_counts: dict[tuple[str, str], int] = {}
    for record in file_records_by_path.values():
        for binding in record.get("internal_import_bindings", []):
            if binding.get("resolution") in {"imported_symbol", "package_reexport"} and binding.get("symbol"):
                symbol_reference_counts[(binding["target_module"], binding["symbol"])] = (
                    symbol_reference_counts.get((binding["target_module"], binding["symbol"]), 0)
                    + (1 if binding.get("resolution") == "package_reexport" else (binding.get("reference_count") or 0))
                )
            elif binding.get("resolution") == "module_alias":
                for symbol in binding.get("referenced_symbols", []):
                    symbol_reference_counts[(binding["target_module"], symbol)] = (
                        symbol_reference_counts.get((binding["target_module"], symbol), 0) + 1
                    )

    top_level_definitions: list[dict[str, Any]] = []
    unreferenced_definitions: list[dict[str, Any]] = []
    duplicate_definitions: dict[tuple[str, str], list[dict[str, Any]]] = {}
    entrypoint_names = {
        "main", "cli", "app", "application", "create_app", "create_worker",
        "handler", "lambda_handler", "worker", "run", "setup", "teardown",
        "__getattr__", "__dir__",
    }
    for path, source in python_source_by_path.items():
        try:
            tree = ast.parse(source, filename=path)
        except SyntaxError:
            continue
        module = module_by_path[path]
        local_loads = Counter(
            item.id for item in ast.walk(tree)
            if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load)
        )
        exported_names: set[str] = set()
        for statement in tree.body:
            value = None
            targets = []
            if isinstance(statement, ast.Assign):
                targets = statement.targets
                value = statement.value
            elif isinstance(statement, ast.AnnAssign):
                targets = [statement.target]
                value = statement.value
            if any(isinstance(target, ast.Name) and target.id == "__all__" for target in targets):
                if isinstance(value, (ast.List, ast.Tuple, ast.Set)):
                    exported_names.update(
                        item.value for item in value.elts
                        if isinstance(item, ast.Constant) and isinstance(item.value, str)
                    )
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            kind = "class" if isinstance(node, ast.ClassDef) else "function"
            name = node.name
            local_refs = local_loads[name]
            imported_refs = symbol_reference_counts.get((module, name), 0)
            fingerprint = hashlib.sha256(
                ast.dump(node, include_attributes=False).encode("utf-8")
            ).hexdigest()
            definition = {
                "path": path, "module": module, "name": name, "kind": kind,
                "line": node.lineno, "ast_sha256": fingerprint,
                "local_reference_count": local_refs,
                "imported_reference_count": imported_refs,
                "reference_count": local_refs + imported_refs,
            }
            top_level_definitions.append(definition)
            duplicate_definitions.setdefault((kind, fingerprint), []).append(definition)
            public_or_entrypoint = (
                name in entrypoint_names or name in exported_names
                or name.startswith("test_") or name.startswith("Test")
                or bool(node.decorator_list)
            )
            if definition["reference_count"] == 0 and not public_or_entrypoint:
                unreferenced_definitions.append({
                    **definition,
                    "basis": "no local or resolved internal import references; dynamic or external consumers are not excluded",
                })

    exact_duplicate_groups = [
        {
            "kind": kind,
            "name": definitions[0]["name"],
            "ast_sha256": fingerprint,
            "definitions": [
                {"path": item["path"], "module": item["module"], "line": item["line"]}
                for item in definitions
            ],
            "basis": "exact normalized AST match; semantic equivalence is not inferred",
        }
        for (kind, fingerprint), definitions in duplicate_definitions.items()
        if len(definitions) > 1
    ]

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
        "schema_version": 2,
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
        "python_internal_import_reference_edge_count": len(binding_reference_edges) + len(package_reexport_edges),
        "python_internal_import_reference_edges": [
            {"from": caller, "to": target, "basis": "resolved imported alias has AST load references; runtime execution not proven"}
            for caller, target in sorted(binding_reference_edges)
        ] + [
            {"from": caller, "to": target, "basis": "package initializer re-export; runtime call not implied"}
            for caller, target in sorted(package_reexport_edges)
        ],
        "python_internal_import_call_edge_count": len(binding_call_edges),
        "python_internal_import_call_edges": [
            {"from": caller, "to": target, "basis": "resolved imported alias appears in an AST call expression; runtime execution not proven"}
            for caller, target in sorted(binding_call_edges)
        ],
        "python_unreferenced_internal_import_count": len(unused_internal_imports),
        "python_unreferenced_internal_imports": unused_internal_imports,
        "python_top_level_definition_count": len(top_level_definitions),
        "python_unreferenced_definition_candidate_count": len(unreferenced_definitions),
        "python_unreferenced_definition_candidates": unreferenced_definitions,
        "python_exact_duplicate_definition_group_count": len(exact_duplicate_groups),
        "python_exact_duplicate_definition_groups": exact_duplicate_groups,
        "python_potential_call_edge_count": len(call_edges),
        "python_potential_call_edges": [
            {"from": caller, "to": target, "basis": "same-name AST call candidate; runtime trace not proven"}
            for caller, target in call_edges
        ],
        "files": files,
        "limitations": [
            "Complete tracked-file accounting is not proof that every file is behaviorally integrated.",
            "Python internal import edges and alias-reference/call edges are static source evidence, not runtime execution traces.",
            "Unreferenced imports and top-level definitions are review candidates, not deletion instructions; dynamic loading, reflection, decorators and external APIs can create consumers invisible to this static pass.",
            "Exact duplicate definitions require identical normalized AST; semantic duplicates with different syntax are not detected.",
            "TypeScript, Kotlin, shell and SQL symbols/imports are lexically indexed, not compiler-resolved.",
            "Human documentation, fixtures and configuration are assigned explicit owners and activation boundaries; they are not runtime-callable modules.",
            "Unreferenced files require human/contract classification; they must not be auto-wired merely to increase graph density.",
        ],
    }
