"""Static Python architecture analysis: imports, cycles, and layer boundaries."""
from __future__ import annotations
import ast, os
from collections import defaultdict, deque
from pathlib import Path
from typing import Mapping
IGNORED = {".git", ".venv", "venv", "__pycache__", "node_modules", "build", "dist"}

def _module_name(path: Path, root: Path) -> str:
    parts = list(path.relative_to(root).with_suffix("").parts)
    if parts[-1] == "__init__": parts.pop()
    return ".".join(parts)

def _resolve_from(module: str, level: int, imported: str | None, is_package: bool = False) -> str:
    package = module if is_package else module.rpartition(".")[0]
    parts = package.split(".") if package else []
    base = ".".join(parts[:max(0, len(parts) - level + 1)]) if level else ""
    return ".".join(x for x in (base, imported or "") if x)

def _internal_target(candidate: str, modules: set[str]) -> str | None:
    if candidate in modules: return candidate
    matches = [name for name in modules if name.startswith(candidate + ".")]
    return min(matches, key=len) if matches else None

def _strong_components(graph: Mapping[str, set[str]]) -> list[list[str]]:
    index = 0; indices = {}; low = {}; stack = []; on_stack = set(); components = []
    def visit(node):
        nonlocal index
        indices[node] = low[node] = index; index += 1
        stack.append(node); on_stack.add(node)
        for neighbor in sorted(graph[node]):
            if neighbor not in indices:
                visit(neighbor); low[node] = min(low[node], low[neighbor])
            elif neighbor in on_stack: low[node] = min(low[node], indices[neighbor])
        if low[node] == indices[node]:
            component = []
            while True:
                member = stack.pop(); on_stack.remove(member); component.append(member)
                if member == node: break
            if len(component) > 1 or node in graph[node]: components.append(sorted(component))
    for node in sorted(graph):
        if node not in indices: visit(node)
    return sorted(components)

def analyze_python_architecture(root: Path, *, layers: Mapping[str, str] | None = None,
                                allowed_dependencies: Mapping[str, set[str]] | None = None) -> dict:
    """Analyze internal Python imports without executing repository code."""
    root = root.resolve(strict=True); files = []
    for current, directories, filenames in os.walk(root, followlinks=False):
        directories[:] = sorted(n for n in directories if n not in IGNORED and not (Path(current) / n).is_symlink())
        for filename in sorted(filenames):
            path = Path(current) / filename
            if path.suffix == ".py" and not path.is_symlink(): files.append(path)
    module_paths = {_module_name(path, root): path for path in files}; modules = set(module_paths)
    graph = {name: set() for name in modules}; parse_errors = []
    for module_name, path in sorted(module_paths.items()):
        try: tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, UnicodeDecodeError, SyntaxError) as exc:
            parse_errors.append({"module": module_name, "error": str(exc)[:300]}); continue
        for node in ast.walk(tree):
            candidates = []
            if isinstance(node, ast.Import): candidates.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = _resolve_from(module_name, node.level, node.module, path.name == "__init__.py"); candidates.append(base)
                candidates.extend(base + "." + alias.name for alias in node.names)
            for candidate in candidates:
                target = _internal_target(candidate, modules)
                if target and target != module_name: graph[module_name].add(target)
    cycles = _strong_components(graph); indegree = {n: len(targets) for n, targets in graph.items()}; dependents = defaultdict(set)
    for source, targets in graph.items():
        for dependency in targets: dependents[dependency].add(source)
    queue = deque(sorted(n for n, degree in indegree.items() if degree == 0)); order = []
    while queue:
        node = queue.popleft(); order.append(node)
        for dependent in sorted(dependents[node]):
            indegree[dependent] -= 1
            if indegree[dependent] == 0: queue.append(dependent)
    reverse = dependents
    acyclic = len(order) == len(graph)
    def layer_for(name):
        matches = [(p, layer) for p, layer in (layers or {}).items() if name == p or name.startswith(p + ".")]
        return max(matches, key=lambda item: len(item[0]))[1] if matches else None
    violations = []
    for source, targets in sorted(graph.items()):
        source_layer = layer_for(source)
        if source_layer is None or source_layer not in (allowed_dependencies or {}): continue
        for target in sorted(targets):
            target_layer = layer_for(target)
            if target_layer is not None and target_layer not in allowed_dependencies[source_layer]:
                violations.append({"source": source, "target": target, "source_layer": source_layer, "target_layer": target_layer})
    fan_in = {n: len(reverse[n]) for n in sorted(graph)}; fan_out = {n: len(graph[n]) for n in sorted(graph)}
    return {"schema": 1, "mode": "static_python_import_analysis", "module_count": len(graph),
            "edge_count": sum(map(len, graph.values())), "parse_errors": parse_errors,
            "cycles": cycles, "acyclic": acyclic, "topological_order": order if acyclic else [],
            "fan_in": fan_in, "fan_out": fan_out, "layer_violations": violations,
            "limitations": ["Dynamic imports and runtime injection are not fully discoverable.",
                            "An acyclic import graph does not prove correct runtime architecture."]}
