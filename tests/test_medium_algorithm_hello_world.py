"""Medium algorithm exercise plus a Hello World text-file task for DW Runtime."""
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

DIJKSTRA = """import heapq
import math


def shortest_path(graph, start, goal):
    nodes = set(graph)
    for edges in graph.values():
        nodes.update(neighbor for neighbor, _ in edges)
    if start not in graph or goal not in nodes:
        raise ValueError("start must exist and goal must be reachable as a graph node")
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
            path.reverse()
            return distance, path
        for neighbor, weight in graph[node]:
            if not math.isfinite(weight) or weight < 0:
                raise ValueError("edge weights must be finite and non-negative")
            candidate = distance + weight
            if candidate < distances.get(neighbor, math.inf):
                distances[neighbor] = candidate
                previous[neighbor] = node
                heapq.heappush(queue, (candidate, neighbor))
    return math.inf, []
"""

TESTS = """import unittest
from dijkstra import shortest_path


class DijkstraMediumTests(unittest.TestCase):
    def test_finds_cheapest_route(self):
        graph = {"A":[("B",4),("C",1)], "B":[("D",1)], "C":[("B",1),("D",7)], "D":[]}
        self.assertEqual(shortest_path(graph,"A","D"), (3,["A","C","B","D"]))
    def test_unreachable_goal(self):
        self.assertEqual(shortest_path({"A":[],"B":[]},"A","B"), (float("inf"),[]))
    def test_zero_weight_edge(self):
        self.assertEqual(shortest_path({"A":[("B",0)],"B":[]},"A","B"), (0,["A","B"]))
    def test_start_equals_goal(self):
        self.assertEqual(shortest_path({"A":[]},"A","A"), (0,["A"]))
    def test_implicit_neighbor_node(self):
        self.assertEqual(shortest_path({"A":[("B",2)]},"A","B"), (2,["A","B"]))
    def test_missing_start_rejected(self):
        with self.assertRaises(ValueError): shortest_path({"B":[]},"A","B")
    def test_missing_goal_rejected(self):
        with self.assertRaises(ValueError): shortest_path({"A":[]},"A","Z")
    def test_negative_weight_rejected(self):
        with self.assertRaises(ValueError): shortest_path({"A":[("B",-1)],"B":[]},"A","B")
    def test_non_finite_weight_rejected(self):
        with self.assertRaises(ValueError): shortest_path({"A":[("B",float("inf"))],"B":[]},"A","B")


if __name__ == "__main__":
    unittest.main()
"""

HELLO = "Hello World!\n"


class MediumAlgorithmAndHelloWorldTests(unittest.TestCase):
    def test_runtime_creates_algorithm_hello_world_text_and_runs_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "target"
            root.mkdir()
            (root / "README.md").write_text("# Disposable test repo\n", encoding="utf-8")
            (root / "tests").mkdir()
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "dw-test@example.invalid"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "DW Test"], check=True)
            subprocess.run(["git", "-C", str(root), "add", "README.md"], check=True)
            manifest = root / "tasks.json"
            tasks = [
                {"id":"create-dijkstra","path":"dijkstra.py","before":"","after":DIJKSTRA,
                 "expected_occurrences":1,"summary":"Implement Dijkstra shortest path with validation and path reconstruction."},
                {"id":"create-dijkstra-tests","path":"tests/test_dijkstra.py","before":"","after":TESTS,
                 "expected_occurrences":1,"summary":"Create nine medium algorithm edge-case tests."},
                {"id":"create-hello-world-text","path":"hello_world.txt","before":"","after":HELLO,
                 "expected_occurrences":1,"summary":"Create a UTF-8 text file containing Hello World."},
            ]
            manifest.write_text(json.dumps({"tasks":tasks}),encoding="utf-8")
            for task_id in ("create-dijkstra","create-dijkstra-tests","create-hello-world-text"):
                self.assertEqual(run_registered_task(root,manifest,task_id)["status"],"applied")
            result = subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p","test_dijkstra.py","-v"],
                cwd=root,capture_output=True,text=True,check=False)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn("Ran 9 tests",result.stderr)
            self.assertEqual((root/"hello_world.txt").read_text(encoding="utf-8"),"Hello World!\n")
            self.assertEqual({p.name for p in root.iterdir()} & {"dijkstra.py","hello_world.txt"},{"dijkstra.py","hello_world.txt"})


if __name__ == "__main__":
    unittest.main()
