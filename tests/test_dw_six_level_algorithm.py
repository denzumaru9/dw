"""Six-level algorithm capability assessment.

Levels 1-4 exercise DW Runtime's registered-task path in disposable Git repos.
Level 5 is the opt-in model-driven min-cost max-flow challenge.
Level 6 is the opt-in model-driven multi-objective constrained-path challenge.
No challenge writes to DW source, memory, credentials, or production data.
"""
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "gemini_runner.py"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LEVELS = (
    ("1", "Basic", "run-length encoding and binary search", "registered-runtime"),
    ("2", "Intermediate", "Dijkstra shortest path", "registered-runtime"),
    ("3", "Advanced", "deterministic topological ordering", "registered-runtime"),
    ("4", "Expert", "minimum-cost flow", "registered-runtime"),
    ("5", "High", "model-driven minimum-cost maximum-flow design", "local-model-opt-in"),
    ("6", "Elite", "model-driven multi-objective constrained path design", "local-model-opt-in"),
)

ELITE_ACCEPTANCE = r'''import unittest
from elite_routes import best_constrained_path

class EliteRouteTests(unittest.TestCase):
    def test_fastest_feasible_route(self):
        graph = {"S":[("A",1,8,1),("B",2,2,1)],"A":[("T",1,1,1)],"B":[("T",2,1,1)],"T":[]}
        self.assertEqual(best_constrained_path(graph,"S","T",10,5),(2,9,2,["S","A","T"]))

    def test_time_then_cost_then_risk_objective(self):
        graph = {"S":[("B",1,3,4),("A",1,2,4)],"A":[("T",1,1,1)],"B":[("T",1,1,1)],"T":[]}
        self.assertEqual(best_constrained_path(graph,"S","T",10,10),(2,3,5,["S","A","T"]))

    def test_cost_budget_excludes_faster_route(self):
        graph = {"S":[("A",1,9,0),("B",3,2,0)],"A":[("T",1,1,0)],"B":[("T",1,1,0)],"T":[]}
        self.assertEqual(best_constrained_path(graph,"S","T",4,5),(4,3,0,["S","B","T"]))

    def test_risk_budget_excludes_faster_route(self):
        graph = {"S":[("A",1,1,9),("B",2,1,1)],"A":[("T",1,1,0)],"B":[("T",2,1,1)],"T":[]}
        self.assertEqual(best_constrained_path(graph,"S","T",5,3),(4,2,2,["S","B","T"]))

    def test_pareto_frontier_preserves_slower_low_cost_label(self):
        graph = {"S":[("X",1,9,0),("X",3,1,0)],"X":[("T",1,1,0)],"T":[]}
        self.assertEqual(best_constrained_path(graph,"S","T",3,1),(4,2,0,["S","X","T"]))

    def test_zero_metrics_and_cycles(self):
        graph = {"S":[("A",0,0,0)],"A":[("S",0,0,0),("T",0,0,0)],"T":[]}
        self.assertEqual(best_constrained_path(graph,"S","T",0,0),(0,0,0,["S","A","T"]))

    def test_no_feasible_route(self):
        graph = {"S":[("A",1,8,8)],"A":[],"T":[]}
        self.assertIsNone(best_constrained_path(graph,"S","T",10,10))
        self.assertIsNone(best_constrained_path(graph,"S","A",2,2))

    def test_invalid_metrics_and_input_immutability(self):
        graph = {"S":[("T",1,2,3)],"T":[]}
        original = {"S":list(graph["S"]),"T":list(graph["T"])}
        self.assertEqual(best_constrained_path(graph,"S","T",2,3),(1,2,3,["S","T"]))
        self.assertEqual(graph,original)
        with self.assertRaises(ValueError):
            best_constrained_path({"S":[("T",-1,0,0)],"T":[]}, "S","T",1,1)
        with self.assertRaises(ValueError):
            best_constrained_path(graph,"S","T",float("inf"),3)

if __name__ == "__main__":
    unittest.main()
'''

ELITE_TASK = (
    "[DW_TASK_ID=elite-constrained-path] Implement best_constrained_path in "
    "src/elite_routes.py. Input graph maps string nodes to lists of "
    "(neighbor, time, cost, risk). Return (total_time,total_cost,total_risk,path) "
    "for the feasible route minimizing the lexicographic objective "
    "(time,cost,risk,path), subject to max_cost and max_risk. Return None if no "
    "feasible route exists. Validate graph shape, string nodes, and finite "
    "non-negative numeric metrics/limits; reject booleans as numeric metrics. "
    "Do not mutate input. Handle zero-metric cycles safely and avoid repeated "
    "vertices. Preserve non-dominated Pareto labels per node; a single best "
    "label per node is incorrect because a slower prefix may have lower cost "
    "or risk. Use a bounded, correct label-search strategy, not brute-force "
    "enumeration of all simple paths. Only edit src/elite_routes.py; do not edit "
    "tests/test_elite_routes.py."
)

@unittest.skipUnless(
    os.getenv("DW_RUN_SIX_LEVEL_ALGORITHM_TEST") == "1",
    "six-level real-model assessment is opt-in; set DW_RUN_SIX_LEVEL_ALGORITHM_TEST=1",
)
class SixLevelAlgorithmAssessment(unittest.TestCase):
    def test_sixth_level_elite_model_design_and_implementation(self):
        self.assertTrue(GENERATOR.is_file(), "DW model-driven generator is missing")
        with tempfile.TemporaryDirectory(prefix="dw-six-level-elite-") as directory:
            root = Path(directory)
            (root / "tests").mkdir()
            (root / "src").mkdir()
            (root / "README.md").write_text(
                "Elite algorithm assessment: multi-objective constrained path search.\n",
                encoding="utf-8",
            )
            (root / "src" / "elite_routes.py").write_text(
                '"""Multi-objective constrained path implementation pending."""\n'
                "def best_constrained_path(graph, start, goal, max_cost, max_risk):\n"
                "    raise NotImplementedError\n",
                encoding="utf-8",
            )
            test_file = root / "tests" / "test_elite_routes.py"
            test_file.write_text(ELITE_ACCEPTANCE, encoding="utf-8")
            protected_hash = hashlib.sha256(test_file.read_bytes()).hexdigest()

            def git(*args):
                subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True)

            git("init", "-q")
            git("config", "user.email", "dw-six-level@example.invalid")
            git("config", "user.name", "DW Six-Level Assessment")
            git("add", "README.md", "src/elite_routes.py", "tests/test_elite_routes.py")
            git("commit", "-m", "test fixture: elite constrained path")

            env = os.environ.copy()
            env["DW_CAPABILITY_ASSESSMENT"] = "1"
            env["DW_LOCAL_CONTEXT_CHARS"] = "6000"
            env["DW_LOCAL_MEMORY_CHARS"] = "1000"
            env["DW_MAX_OUTPUT_TOKENS"] = "4000"
            env["USER_TASK"] = ELITE_TASK
            env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
            result = subprocess.run(
                [sys.executable, str(GENERATOR)],
                cwd=root, env=env, capture_output=True, text=True,
                timeout=int(env.get("DW_SIX_LEVEL_TEST_TIMEOUT", "180")),
                check=False,
            )
            self.assertEqual(
                result.returncode, 0,
                "DW could not implement the elite algorithm from the natural-language task.\n"
                + result.stdout[-10000:] + "\n" + result.stderr[-10000:],
            )
            self.assertEqual(
                hashlib.sha256(test_file.read_bytes()).hexdigest(), protected_hash,
                "DW modified protected acceptance tests.",
            )
            changed = subprocess.run(
                ["git", "diff", "--name-only", "HEAD"],
                cwd=root, capture_output=True, text=True, check=True,
            ).stdout.splitlines()
            self.assertEqual(changed, ["src/elite_routes.py"])

            suite_env = os.environ.copy()
            suite_env["PYTHONPATH"] = str(root / "src") + os.pathsep + suite_env.get("PYTHONPATH", "")
            suite = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_elite_routes.py", "-v"],
                cwd=root, env=suite_env, capture_output=True, text=True,
                timeout=30, check=False,
            )
            self.assertEqual(suite.returncode, 0, suite.stdout + suite.stderr)
            self.assertIn("Ran 8 tests", suite.stderr)

class SixLevelRegistryTests(unittest.TestCase):
    def test_registry_has_six_ordered_distinct_tiers(self):
        self.assertEqual([item[0] for item in LEVELS], ["1", "2", "3", "4", "5", "6"])
        self.assertEqual([item[1] for item in LEVELS],
                         ["Basic", "Intermediate", "Advanced", "Expert", "High", "Elite"])
        self.assertEqual(len({item[2] for item in LEVELS}), 6)
        self.assertTrue(all(item[3] for item in LEVELS))

if __name__ == "__main__":
    unittest.main(verbosity=2)
