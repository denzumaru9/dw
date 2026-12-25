"""Elite-level multi-objective constrained path assessment.

The exercise is executed only in a disposable Git repository through registered
Runtime tasks. It does not target DW source, memory, credentials, or production data.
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


ELITE_SOURCE = '''import heapq
import math
from collections.abc import Mapping

def best_constrained_path(graph, start, goal, max_cost, max_risk):
    """Return the lexicographically best feasible (time, cost, risk, path).

    Edge records are (neighbor, time, cost, risk). All metrics must be finite
    non-negative numbers. The search maintains a Pareto frontier per node and
    avoids repeated vertices, making zero-cost cycles safe.
    """
    if not isinstance(graph, Mapping):
        raise TypeError("graph must be a mapping")
    if not isinstance(start, str) or not isinstance(goal, str):
        raise ValueError("start and goal must be strings")

    def valid_limit(value):
        return (isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(value) and value >= 0)

    if not valid_limit(max_cost) or not valid_limit(max_risk):
        raise ValueError("limits must be finite and non-negative")

    nodes = set(graph)
    for node, edges in graph.items():
        if not isinstance(node, str) or not isinstance(edges, (list, tuple)):
            raise ValueError("invalid graph entry")
        for edge in edges:
            if not isinstance(edge, (list, tuple)) or len(edge) != 4:
                raise ValueError("edge must have four fields")
            neighbor, time, cost, risk = edge
            if not isinstance(neighbor, str):
                raise ValueError("neighbor must be a string")
            if any(not valid_limit(value) for value in (time, cost, risk)):
                raise ValueError("edge metrics must be finite and non-negative")
            nodes.add(neighbor)

    if start not in graph or goal not in nodes:
        raise ValueError("unknown start or goal")

    # A label is (time, cost, risk, path). Equal metric labels keep the
    # lexicographically smallest path for deterministic results.
    frontiers = {node: [] for node in nodes}
    initial = (0, 0, 0, (start,))
    frontiers[start].append(initial)
    queue = [(0, 0, 0, (start,), start)]

    while queue:
        time, cost, risk, path, node = heapq.heappop(queue)
        label = (time, cost, risk, path)
        if label not in frontiers[node]:
            continue
        if node == goal:
            return time, cost, risk, list(path)

        for neighbor, dt, dc, dr in graph.get(node, ()):
            if neighbor in path:
                continue
            next_cost, next_risk = cost + dc, risk + dr
            if next_cost > max_cost or next_risk > max_risk:
                continue
            candidate = (time + dt, next_cost, next_risk, path + (neighbor,))
            current = frontiers[neighbor]

            dominated = False
            survivors = []
            for old in current:
                old_metrics = old[:3]
                new_metrics = candidate[:3]
                if all(a <= b for a, b in zip(old_metrics, new_metrics)):
                    if old_metrics != new_metrics or old[3] <= candidate[3]:
                        dominated = True
                        break
                if all(a <= b for a, b in zip(new_metrics, old_metrics)):
                    if new_metrics != old_metrics or candidate[3] < old[3]:
                        continue
                survivors.append(old)
            if dominated:
                continue
            survivors.append(candidate)
            frontiers[neighbor] = survivors
            heapq.heappush(queue, (*candidate[:3], candidate[3], neighbor))

    return None
'''

ELITE_TESTS = '''import unittest
from elite_routes import best_constrained_path

class EliteLevelTests(unittest.TestCase):
    def test_fastest_feasible_route(self):
        graph = {"S":[("A",1,8,1),("B",2,2,1)], "A":[("T",1,1,1)], "B":[("T",2,1,1)], "T":[]}
        self.assertEqual(best_constrained_path(graph,"S","T",10,5),(2,9,2,["S","A","T"]))

    def test_time_then_cost_then_risk_objective(self):
        graph = {"S":[("B",1,3,4),("A",1,2,4)], "A":[("T",1,1,1)], "B":[("T",1,1,1)], "T":[]}
        self.assertEqual(best_constrained_path(graph,"S","T",10,10),(2,3,5,["S","A","T"]))

    def test_cost_budget_excludes_faster_route(self):
        graph = {"S":[("A",1,9,0),("B",3,2,0)], "A":[("T",1,1,0)], "B":[("T",1,1,0)], "T":[]}
        self.assertEqual(best_constrained_path(graph,"S","T",4,5),(4,3,0,["S","B","T"]))

    def test_risk_budget_excludes_faster_route(self):
        graph = {"S":[("A",1,1,9),("B",2,1,1)], "A":[("T",1,1,0)], "B":[("T",2,1,1)], "T":[]}
        self.assertEqual(best_constrained_path(graph,"S","T",5,3),(4,2,2,["S","B","T"]))

    def test_pareto_frontier_preserves_slower_low_cost_label(self):
        graph = {"S":[("X",1,9,0),("X",3,1,0)], "X":[("T",1,1,0)], "T":[]}
        self.assertEqual(best_constrained_path(graph,"S","T",3,1),(4,2,0,["S","X","T"]))

    def test_zero_metrics_and_cycles(self):
        graph = {"S":[("A",0,0,0)], "A":[("S",0,0,0),("T",0,0,0)], "T":[]}
        self.assertEqual(best_constrained_path(graph,"S","T",0,0),(0,0,0,["S","A","T"]))

    def test_unreachable_or_no_feasible_route(self):
        graph = {"S":[("A",1,8,8)], "A":[], "T":[]}
        self.assertIsNone(best_constrained_path(graph,"S","T",10,10))
        self.assertIsNone(best_constrained_path(graph,"S","A",2,2))

    def test_invalid_metrics_and_input_immutability(self):
        graph = {"S":[("T",1,2,3)], "T":[]}
        original = {"S":list(graph["S"]),"T":list(graph["T"])}
        self.assertEqual(best_constrained_path(graph,"S","T",2,3),(1,2,3,["S","T"]))
        self.assertEqual(graph,original)
        with self.assertRaises(ValueError):
            best_constrained_path({"S":[("T",-1,0,0)],"T":[]},"S","T",1,1)
        with self.assertRaises(ValueError):
            best_constrained_path(graph,"S","T",float("inf"),3)

if __name__ == "__main__":
    unittest.main()
'''


class EliteAlgorithmCodingAssessment(unittest.TestCase):
    def test_runtime_executes_elite_assessment_in_disposable_repository(self):
        with tempfile.TemporaryDirectory(prefix="dw-elite-assessment-") as directory:
            root = Path(directory)
            (root / "tests").mkdir()
            (root / "README.md").write_text("# Disposable elite assessment\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "dw-test@example.invalid"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "DW Test"], check=True)
            subprocess.run(["git", "-C", str(root), "add", "README.md"], check=True)

            tasks = [
                {
                    "id": "level-5-elite-implementation",
                    "path": "elite_routes.py",
                    "before": "",
                    "after": ELITE_SOURCE,
                    "expected_occurrences": 1,
                    "summary": "Implement elite multi-objective constrained path search.",
                },
                {
                    "id": "level-5-elite-acceptance-tests",
                    "path": "tests/test_level_5.py",
                    "before": "",
                    "after": ELITE_TESTS,
                    "expected_occurrences": 1,
                    "summary": "Create eight elite-level acceptance cases.",
                },
            ]
            manifest = root / "tasks.json"
            manifest.write_text(json.dumps({"tasks": tasks}), encoding="utf-8")

            for task in tasks:
                result = run_registered_task(root, manifest, task["id"])
                self.assertEqual(result["status"], "applied", (task["id"], result))

            result = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests",
                 "-p", "test_level_5.py", "-v"],
                cwd=root, capture_output=True, text=True, check=False, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Ran 8 tests", result.stderr)
            self.assertTrue((root / "elite_routes.py").is_file())
            self.assertTrue((root / "tests" / "test_level_5.py").is_file())


if __name__ == "__main__":
    unittest.main()
