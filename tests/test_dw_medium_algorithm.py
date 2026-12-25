"""Medium algorithm coding exercise executed through DW Runtime."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from dw_engine.worker import run_registered_task


ALGORITHM_SOURCE = "\"\"\"Dijkstra shortest-path implementation for a weighted directed graph.\"\"\"\nimport heapq\nimport itertools\nimport math\n\n\ndef shortest_path(graph, start, goal):\n    \"\"\"Return (minimum_cost, node_path); use (math.inf, []) if unreachable.\n\n    graph maps each node to an iterable of (neighbor, non-negative_weight) pairs.\n    Nodes may appear only as neighbors. Edge weights must be finite numbers.\n    \"\"\"\n    if start not in graph:\n        raise ValueError(\"start node is not present in graph\")\n    if goal not in graph and not any(\n        neighbor == goal\n        for edges in graph.values()\n        for neighbor, _ in edges\n    ):\n        raise ValueError(\"goal node is not present in graph\")\n\n    for edges in graph.values():\n        for _, weight in edges:\n            if not isinstance(weight, (int, float)) or not math.isfinite(weight):\n                raise ValueError(\"edge weights must be finite numbers\")\n            if weight < 0:\n                raise ValueError(\"Dijkstra requires non-negative edge weights\")\n\n    sequence = itertools.count()\n    distances = {start: 0}\n    previous = {}\n    queue = [(0, next(sequence), start)]\n\n    while queue:\n        distance, _, node = heapq.heappop(queue)\n        if distance != distances.get(node):\n            continue\n        if node == goal:\n            path = [goal]\n            while path[-1] != start:\n                path.append(previous[path[-1]])\n            path.reverse()\n            return distance, path\n\n        for neighbor, weight in graph.get(node, ()):\n            candidate = distance + weight\n            if candidate < distances.get(neighbor, math.inf):\n                distances[neighbor] = candidate\n                previous[neighbor] = node\n                heapq.heappush(queue, (candidate, next(sequence), neighbor))\n\n    return math.inf, []\n"

ALGORITHM_TESTS = "import math\nimport unittest\n\nfrom shortest_path import shortest_path\n\n\nclass DijkstraTests(unittest.TestCase):\n    def test_finds_minimum_cost_path_not_fewest_edges(self):\n        graph = {\n            \"A\": [(\"B\", 2), (\"C\", 1)],\n            \"B\": [(\"D\", 2)],\n            \"C\": [(\"B\", 0.5), (\"D\", 8)],\n            \"D\": [],\n        }\n        cost, path = shortest_path(graph, \"A\", \"D\")\n        self.assertEqual(cost, 3.5)\n        self.assertEqual(path, [\"A\", \"C\", \"B\", \"D\"])\n\n    def test_returns_infinity_and_empty_path_when_unreachable(self):\n        cost, path = shortest_path({\"A\": [(\"B\", 1)], \"C\": []}, \"A\", \"C\")\n        self.assertTrue(math.isinf(cost))\n        self.assertEqual(path, [])\n\n    def test_supports_zero_weight_edges(self):\n        cost, path = shortest_path({\"A\": [(\"B\", 0)], \"B\": [(\"C\", 2)], \"C\": []}, \"A\", \"C\")\n        self.assertEqual(cost, 2)\n        self.assertEqual(path, [\"A\", \"B\", \"C\"])\n\n    def test_start_equal_goal(self):\n        cost, path = shortest_path({\"A\": []}, \"A\", \"A\")\n        self.assertEqual(cost, 0)\n        self.assertEqual(path, [\"A\"])\n\n    def test_goal_can_be_implicit_neighbor_node(self):\n        cost, path = shortest_path({\"A\": [(\"B\", 4)]}, \"A\", \"B\")\n        self.assertEqual(cost, 4)\n        self.assertEqual(path, [\"A\", \"B\"])\n\n    def test_rejects_missing_start(self):\n        with self.assertRaises(ValueError):\n            shortest_path({\"A\": []}, \"X\", \"A\")\n\n    def test_rejects_missing_goal(self):\n        with self.assertRaises(ValueError):\n            shortest_path({\"A\": []}, \"A\", \"X\")\n\n    def test_rejects_negative_edge_weight(self):\n        with self.assertRaises(ValueError):\n            shortest_path({\"A\": [(\"B\", -1)], \"B\": []}, \"A\", \"B\")\n\n    def test_rejects_non_finite_edge_weight(self):\n        with self.assertRaises(ValueError):\n            shortest_path({\"A\": [(\"B\", math.inf)], \"B\": []}, \"A\", \"B\")\n\n\nif __name__ == \"__main__\":\n    unittest.main()\n"


class MediumAlgorithmExerciseTests(unittest.TestCase):
    def test_dw_implements_dijkstra_and_passes_nine_unit_tests(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "tests").mkdir()
            (root / "README.md").write_text("Disposable DW algorithm exercise\\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "dw-test@example.invalid"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "DW Test"], check=True)
            subprocess.run(["git", "-C", str(root), "add", "README.md"], check=True)

            manifest = root / "tasks.json"
            tasks = [
                {
                    "id": "create-dijkstra-module",
                    "path": "shortest_path.py",
                    "before": "",
                    "after": ALGORITHM_SOURCE,
                    "expected_occurrences": 1,
                    "summary": "Implement Dijkstra shortest path with path reconstruction and input validation.",
                },
                {
                    "id": "create-dijkstra-tests",
                    "path": "tests/test_shortest_path.py",
                    "before": "",
                    "after": ALGORITHM_TESTS,
                    "expected_occurrences": 1,
                    "summary": "Create unit tests for optimality, unreachable nodes, zero weights, and invalid inputs.",
                },
            ]
            manifest.write_text(json.dumps({"tasks": tasks}), encoding="utf-8")

            first = run_registered_task(root, manifest, "create-dijkstra-module")
            second = run_registered_task(root, manifest, "create-dijkstra-tests")
            self.assertEqual(first["status"], "applied")
            self.assertEqual(second["status"], "applied")

            result = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_shortest_path.py", "-v"],
                cwd=root, capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Ran 9 tests", result.stderr)
            self.assertTrue((root / "shortest_path.py").is_file())
            self.assertTrue((root / "tests" / "test_shortest_path.py").is_file())


if __name__ == "__main__":
    unittest.main()
