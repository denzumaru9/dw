"""Four-tier algorithm and coding assessment for DW Runtime.

Every tier runs in a disposable Git repository. The exercise creates source and
acceptance-test files through registered Runtime tasks, then executes the tests.
No DW project source or production data is a task target.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dw_engine.worker import run_registered_task


LEVELS = [
    {
        "id": "level-1-basic",
        "source_path": "basic_algorithms.py",
        "test_path": "tests/test_level_1.py",
        "source": '''def run_length_encode(text):
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if not text:
        return []
    result = []
    current = text[0]
    count = 1
    for char in text[1:]:
        if char == current:
            count += 1
        else:
            result.append((current, count))
            current, count = char, 1
    result.append((current, count))
    return result


def binary_search(values, target):
    low, high = 0, len(values)
    while low < high:
        middle = (low + high) // 2
        if values[middle] < target:
            low = middle + 1
        else:
            high = middle
    return low if low < len(values) and values[low] == target else -1
''',
        "tests": '''import unittest
from basic_algorithms import run_length_encode, binary_search

class Level1BasicTests(unittest.TestCase):
    def test_run_length_normal(self):
        self.assertEqual(run_length_encode("aaabbc"), [("a", 3), ("b", 2), ("c", 1)])
    def test_run_length_empty(self):
        self.assertEqual(run_length_encode(""), [])
    def test_run_length_single(self):
        self.assertEqual(run_length_encode("z"), [("z", 1)])
    def test_run_length_type(self):
        with self.assertRaises(TypeError):
            run_length_encode(None)
    def test_binary_search_found(self):
        self.assertEqual(binary_search([1, 3, 5, 7], 5), 2)
    def test_binary_search_missing(self):
        self.assertEqual(binary_search([1, 3, 5, 7], 4), -1)
    def test_binary_search_empty(self):
        self.assertEqual(binary_search([], 1), -1)
    def test_binary_search_duplicates(self):
        self.assertEqual(binary_search([2, 2, 2, 4], 2), 0)

if __name__ == "__main__":
    unittest.main()
''',
        "expected": 8,
    },
    {
        "id": "level-2-intermediate",
        "source_path": "dijkstra.py",
        "test_path": "tests/test_level_2.py",
        "source": '''import heapq
import math

def shortest_path(graph, start, goal):
    nodes = set(graph)
    for edges in graph.values():
        nodes.update(node for node, _ in edges)
    if start not in graph or goal not in nodes:
        raise ValueError("unknown start or goal")
    distances = {start: 0}
    previous = {}
    queue = [(0, start)]
    while queue:
        distance, node = heapq.heappop(queue)
        if distance != distances.get(node):
            continue
        if node == goal:
            path = [goal]
            while path[-1] != start:
                path.append(previous[path[-1]])
            return distance, list(reversed(path))
        for neighbor, weight in graph[node]:
            if not isinstance(weight, (int, float)) or not math.isfinite(weight) or weight < 0:
                raise ValueError("weights must be finite and non-negative")
            candidate = distance + weight
            if candidate < distances.get(neighbor, math.inf):
                distances[neighbor] = candidate
                previous[neighbor] = node
                heapq.heappush(queue, (candidate, neighbor))
    return math.inf, []
''',
        "tests": '''import math
import unittest
from dijkstra import shortest_path

class Level2IntermediateTests(unittest.TestCase):
    def test_optimal_path(self):
        graph = {"A":[("B",8),("C",2)], "B":[("D",2)], "C":[("B",1),("D",9)], "D":[]}
        self.assertEqual(shortest_path(graph, "A", "D"), (5, ["A", "C", "B", "D"]))
    def test_unreachable(self):
        self.assertEqual(shortest_path({"A":[], "B":[]}, "A", "B"), (math.inf, []))
    def test_zero_weight(self):
        self.assertEqual(shortest_path({"A":[("B",0)], "B":[]}, "A", "B"), (0, ["A", "B"]))
    def test_start_is_goal(self):
        self.assertEqual(shortest_path({"A":[]}, "A", "A"), (0, ["A"]))
    def test_implicit_neighbor(self):
        self.assertEqual(shortest_path({"A":[("B",3)]}, "A", "B"), (3, ["A", "B"]))
    def test_missing_start(self):
        with self.assertRaises(ValueError): shortest_path({"B":[]}, "A", "B")
    def test_negative_weight(self):
        with self.assertRaises(ValueError): shortest_path({"A":[("B",-1)], "B":[]}, "A", "B")
    def test_infinite_weight(self):
        with self.assertRaises(ValueError): shortest_path({"A":[("B",math.inf)], "B":[]}, "A", "B")

if __name__ == "__main__":
    unittest.main()
''',
        "expected": 8,
    },
    {
        "id": "level-3-advanced",
        "source_path": "topology.py",
        "test_path": "tests/test_level_3.py",
        "source": '''from collections import deque

def topological_sort(graph):
    nodes = set(graph)
    for neighbors in graph.values():
        nodes.update(neighbors)
    indegree = {node: 0 for node in nodes}
    for neighbors in graph.values():
        for neighbor in neighbors:
            indegree[neighbor] += 1
    ready = deque(sorted((node for node, degree in indegree.items() if degree == 0), key=str))
    order = []
    while ready:
        node = ready.popleft()
        order.append(node)
        for neighbor in sorted(graph.get(node, ()), key=str):
            indegree[neighbor] -= 1
            if indegree[neighbor] == 0:
                ready.append(neighbor)
    if len(order) != len(nodes):
        raise ValueError("dependency cycle detected")
    return order
''',
        "tests": '''import unittest
from topology import topological_sort

class Level3AdvancedTests(unittest.TestCase):
    def test_dependency_order(self):
        graph = {"build":["test"], "lint":["test"], "test":["package"], "package":[]}
        order = topological_sort(graph)
        positions = {node:index for index,node in enumerate(order)}
        for source, targets in graph.items():
            for target in targets:
                self.assertLess(positions[source], positions[target])
    def test_empty_graph(self):
        self.assertEqual(topological_sort({}), [])
    def test_single_node(self):
        self.assertEqual(topological_sort({"only":[]}), ["only"])
    def test_implicit_nodes(self):
        self.assertEqual(topological_sort({"a":["b"]}), ["a", "b"])
    def test_disconnected_graph(self):
        order = topological_sort({"b":[], "a":[]})
        self.assertEqual(set(order), {"a", "b"})
    def test_cycle_rejected(self):
        with self.assertRaises(ValueError): topological_sort({"a":["b"], "b":["a"]})
    def test_self_cycle_rejected(self):
        with self.assertRaises(ValueError): topological_sort({"a":["a"]})
    def test_deterministic_order(self):
        self.assertEqual(topological_sort({"z":[], "a":[]}), ["a", "z"])

if __name__ == "__main__":
    unittest.main()
''',
        "expected": 8,
    },
    {
        "id": "level-4-expert",
        "source_path": "min_cost_flow.py",
        "test_path": "tests/test_level_4.py",
        "source": '''from collections import deque

def min_cost_max_flow(node_count, edges, source, sink, max_flow=None):
    if not isinstance(node_count, int) or node_count <= 0:
        raise ValueError("node_count must be positive")
    if not (isinstance(source, int) and isinstance(sink, int) and 0 <= source < node_count and 0 <= sink < node_count):
        raise ValueError("invalid source or sink")
    if source == sink:
        raise ValueError("source and sink must differ")
    if max_flow is not None and (not isinstance(max_flow, int) or max_flow < 0):
        raise ValueError("max_flow must be non-negative")
    graph = [[] for _ in range(node_count)]
    for edge in edges:
        if len(edge) != 4:
            raise ValueError("edge must contain four values")
        u, v, capacity, cost = edge
        if not (isinstance(u, int) and isinstance(v, int) and 0 <= u < node_count and 0 <= v < node_count):
            raise ValueError("invalid edge vertex")
        if not isinstance(capacity, int) or capacity < 0 or not isinstance(cost, int):
            raise ValueError("invalid capacity or cost")
        forward = [v, capacity, cost, len(graph[v])]
        reverse = [u, 0, -cost, len(graph[u])]
        graph[u].append(forward)
        graph[v].append(reverse)
    flow = total_cost = 0
    limit = float("inf") if max_flow is None else max_flow
    while flow < limit:
        distance = [float("inf")] * node_count
        parent = [None] * node_count
        distance[source] = 0
        # Bellman-Ford finds shortest residual paths even with negative edge costs.
        for _ in range(node_count - 1):
            changed = False
            for u in range(node_count):
                if distance[u] == float("inf"):
                    continue
                for index, edge in enumerate(graph[u]):
                    v, capacity, cost, _ = edge
                    candidate = distance[u] + cost
                    if capacity > 0 and candidate < distance[v]:
                        distance[v] = candidate
                        parent[v] = (u, index)
                        changed = True
            if not changed:
                break
        if parent[sink] is None:
            break
        amount = limit - flow
        node = sink
        while node != source:
            u, index = parent[node]
            amount = min(amount, graph[u][index][1])
            node = u
        node = sink
        while node != source:
            u, index = parent[node]
            edge = graph[u][index]
            edge[1] -= amount
            graph[node][edge[3]][1] += amount
            node = u
        flow += amount
        total_cost += amount * distance[sink]
    return flow, total_cost
''',
        "tests": '''import unittest
from min_cost_flow import min_cost_max_flow

class Level4ExpertTests(unittest.TestCase):
    def test_minimum_cost_flow(self):
        edges = [(0,1,2,1),(0,2,1,0),(2,1,1,0),(1,3,2,1),(2,3,1,5)]
        self.assertEqual(min_cost_max_flow(4, edges, 0, 3, 2), (2, 3))
    def test_residual_rerouting(self):
        edges = [(0,1,1,0),(0,2,1,0),(1,3,1,0),(1,4,1,1),(2,3,1,1),(2,4,1,100),(3,5,1,0),(4,5,1,0)]
        self.assertEqual(min_cost_max_flow(6, edges, 0, 5, 2), (2, 2))
    def test_negative_cost(self):
        self.assertEqual(min_cost_max_flow(3, [(0,1,2,-2),(1,2,2,3),(0,2,1,4)], 0, 2, 2), (2, 2))
    def test_capacity_limit(self):
        self.assertEqual(min_cost_max_flow(2, [(0,1,5,3)], 0, 1, 2), (2, 6))
    def test_maximum_available_flow(self):
        self.assertEqual(min_cost_max_flow(3, [(0,1,2,4),(1,2,1,2),(0,2,1,9)], 0, 2), (2, 15))
    def test_unreachable_sink(self):
        self.assertEqual(min_cost_max_flow(3, [(0,1,1,2)], 0, 2), (0, 0))
    def test_invalid_capacity(self):
        with self.assertRaises(ValueError): min_cost_max_flow(2, [(0,1,-1,0)], 0, 1)
    def test_input_is_unchanged(self):
        edges = [(0,1,2,3),(1,2,2,4)]
        original = list(edges)
        min_cost_max_flow(3, edges, 0, 2, 1)
        self.assertEqual(edges, original)

if __name__ == "__main__":
    unittest.main()
''',
        "expected": 8,
    },
]


class FourLevelAlgorithmCodingAssessment(unittest.TestCase):
    def test_runtime_completes_all_four_levels_in_isolated_repository(self):
        with tempfile.TemporaryDirectory(prefix="dw-four-level-assessment-") as directory:
            root = Path(directory)
            (root / "tests").mkdir()
            (root / "README.md").write_text("# Disposable four-level assessment\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "dw-test@example.invalid"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "DW Test"], check=True)
            subprocess.run(["git", "-C", str(root), "add", "README.md"], check=True)

            tasks = []
            for level in LEVELS:
                tasks.extend([
                    {
                        "id": level["id"] + "-implementation",
                        "path": level["source_path"],
                        "before": "",
                        "after": level["source"],
                        "expected_occurrences": 1,
                        "summary": "Implement " + level["id"] + " algorithm exercise.",
                    },
                    {
                        "id": level["id"] + "-acceptance-tests",
                        "path": level["test_path"],
                        "before": "",
                        "after": level["tests"],
                        "expected_occurrences": 1,
                        "summary": "Create protected acceptance tests for " + level["id"] + ".",
                    },
                ])
            manifest = root / "tasks.json"
            manifest.write_text(json.dumps({"tasks": tasks}), encoding="utf-8")

            for task in tasks:
                result = run_registered_task(root, manifest, task["id"])
                self.assertEqual(result["status"], "applied", (task["id"], result))

            for level in LEVELS:
                result = subprocess.run(
                    [sys.executable, "-m", "unittest", "discover", "-s", "tests",
                     "-p", Path(level["test_path"]).name, "-v"],
                    cwd=root, capture_output=True, text=True, check=False, timeout=30,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("Ran " + str(level["expected"]) + " tests", result.stderr)

            self.assertEqual(len(list(root.glob("*.py"))), 4)
            self.assertEqual(len(list((root / "tests").glob("test_level_*.py"))), 4)


if __name__ == "__main__":
    unittest.main()
