"""Deterministic reverse-dependency impact analysis over DW's static repository graph."""
from __future__ import annotations

from collections import deque
from typing import Any


class ImpactAnalysisError(ValueError):
    """Raised when repository impact inputs exceed the supported contract."""


def analyze_change_impact(
    graph: dict[str, Any],
    changed_paths: list[str] | tuple[str, ...],
    *,
    max_results: int = 500,
) -> dict[str, Any]:
    """Find files/symbols that depend on changed files without executing source.

    Graph edges point from a consumer to the dependency it consumes. Impact
    therefore walks the graph in reverse, starting with every node defined in
    each changed path. Results are stable, bounded, and explicitly incomplete
    when the source graph was truncated or the result budget was reached.
    """
    if not isinstance(graph, dict):
        raise ImpactAnalysisError("graph must be a graph dictionary.")
    nodes = graph.get("nodes")
    edges = graph.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise ImpactAnalysisError("graph must contain node and edge lists.")
    if isinstance(max_results, bool) or not isinstance(max_results, int) or not 1 <= max_results <= 5000:
        raise ImpactAnalysisError("max_results must be an integer in 1..5000.")
    if not isinstance(changed_paths, (list, tuple)) or not changed_paths:
        raise ImpactAnalysisError("changed_paths must be a non-empty list or tuple.")
    normalized = []
    for path in changed_paths:
        if (not isinstance(path, str) or not path or path.startswith("/")
                or "\\" in path or any(part in {"", ".", ".."} for part in path.split("/"))):
            raise ImpactAnalysisError("changed_paths must contain confined POSIX relative paths.")
        normalized.append(path)
    if len(set(normalized)) != len(normalized):
        raise ImpactAnalysisError("changed_paths must be unique.")

    node_by_id = {}
    path_nodes = {}
    for node in nodes:
        if not isinstance(node, dict) or not all(isinstance(node.get(k), str) for k in ("id", "kind", "path")):
            raise ImpactAnalysisError("graph contains a malformed node.")
        if node["id"] in node_by_id:
            raise ImpactAnalysisError("graph contains duplicate node identifiers.")
        node_by_id[node["id"]] = node
        path_nodes.setdefault(node["path"], []).append(node["id"])

    reverse = {}
    for edge in edges:
        if not isinstance(edge, dict) or not all(isinstance(edge.get(k), str) for k in ("source", "target", "kind")):
            raise ImpactAnalysisError("graph contains a malformed edge.")
        if edge["source"] not in node_by_id or edge["target"] not in node_by_id:
            raise ImpactAnalysisError("graph contains an edge with an unknown endpoint.")
        reverse.setdefault(edge["target"], set()).add(edge["source"])

    unknown = sorted(set(normalized) - set(path_nodes))
    seeds = sorted({node_id for path in normalized for node_id in path_nodes.get(path, ())})
    queue = deque(seeds)
    visited = set(seeds)
    while queue and len(visited) < max_results + len(seeds):
        current = queue.popleft()
        for dependent in sorted(reverse.get(current, ())):
            if dependent not in visited:
                visited.add(dependent)
                queue.append(dependent)

    impacted_nodes = [node_by_id[item] for item in sorted(visited)
                      if item not in seeds]
    impacted_files = sorted({item["path"] for item in impacted_nodes
                             if item["kind"] == "file"})
    impacted_symbols = sorted(
        ({"path": item["path"], "name": item.get("name", "")}
         for item in impacted_nodes if item["kind"] == "symbol"),
        key=lambda item: (item["path"], item["name"]),
    )
    truncated = bool(graph.get("truncated")) or bool(queue) or len(impacted_nodes) > max_results
    return {
        "changed_paths": sorted(normalized),
        "unknown_changed_paths": unknown,
        "impacted_files": impacted_files[:max_results],
        "impacted_symbols": impacted_symbols[:max_results],
        "impacted_file_count": len(impacted_files),
        "impacted_symbol_count": len(impacted_symbols),
        "graph_truncated": bool(graph.get("truncated")),
        "truncated": truncated,
        "complete": not unknown and not truncated,
        "method": "static_reverse_dependency_graph",
    }
