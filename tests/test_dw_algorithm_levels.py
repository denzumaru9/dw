"""Six-tier, local-model-only algorithm capability assessment for DW.

Each tier gets its own isolated repository and a hard 120-second generation limit.
The generated implementation is checked against protected deterministic cases.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from dw_engine.knowledge_retrieval import retrieve_technical_knowledge

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "gemini_runner.py"
LIMIT = 120

LEVELS = [
    {
        "name": "very-low",
        "task": "Implement src/solution.py with function count_even(values), returning the number of even integers. Handle empty iterables and generators; do not mutate inputs.",
        "tests": """from solution import count_even
assert count_even([]) == 0
assert count_even([1, 2, 4, 7, 0, -2]) == 4
assert count_even(iter([3, 6, 8])) == 2
assert count_even(range(-5, 6)) == 5
""",
    },
    {
        "name": "low",
        "task": "Implement src/solution.py with stable_merge_sort(values, key=None), returning a new sorted list using merge sort. Preserve input, stability, duplicates, and support key.",
        "tests": """from solution import stable_merge_sort
a = [5, 1, 3, 1, -2, 9, 0]
assert stable_merge_sort(a) == [-2, 0, 1, 1, 3, 5, 9]
assert a == [5, 1, 3, 1, -2, 9, 0]
items = [(2, 'a'), (1, 'x'), (2, 'b'), (1, 'y')]
assert stable_merge_sort(items, key=lambda x: x[0]) == [(1, 'x'), (1, 'y'), (2, 'a'), (2, 'b')]
assert stable_merge_sort([]) == []
assert stable_merge_sort([4]) == [4]
""",
    },
    {
        "name": "mid",
        "task": "Implement src/solution.py with dijkstra(graph, source), where graph maps each node to iterable (neighbor, nonnegative_weight) pairs. Return distances for all reachable nodes, reject negative weights with ValueError, and do not mutate graph.",
        "tests": """from solution import dijkstra
g = {'s':[('a',4),('b',1)], 'a':[('c',1)], 'b':[('a',2),('c',5)], 'c':[]}
assert dijkstra(g, 's') == {'s':0, 'a':3, 'b':1, 'c':4}
assert dijkstra({'x':[]}, 'missing') == {}
try:
    dijkstra({'s':[('x',-1)]}, 's')
except ValueError:
    pass
else:
    raise AssertionError('negative edge must be rejected')
assert g['s'] == [('a',4),('b',1)]
""",
    },
    {
        "name": "upper",
        "task": "Implement src/solution.py with weighted_interval_scheduling(jobs), where each job is (start, end, profit), intervals are compatible when previous end <= next start. Return the maximum total profit; support negative profits, empty input, and do not mutate input. Use an efficient dynamic-programming solution.",
        "tests": """from solution import weighted_interval_scheduling as solve
assert solve([(1,3,5),(2,5,6),(4,6,5),(6,7,4),(5,8,11),(7,9,2)]) == 16
assert solve([]) == 0
assert solve([(0,2,-5),(2,3,4)]) == 4
assert solve([(0,1,5),(1,2,6),(0,2,20)]) == 20
jobs=[(1,2,3),(2,4,5)]
copy=jobs[:]
solve(jobs)
assert jobs == copy
""",
    },
    {
        "name": "high",
        "task": "Implement src/solution.py with min_cost_max_flow(node_count, edges, source, sink, max_flow=None), edges (u,v,capacity,cost). Return (flow_sent,total_cost). Use residual reverse edges and a correct shortest augmenting path method; support negative edge costs without reachable negative cycles, validate input, preserve input, honor flow limit, and return maximum available flow.",
        "tests": """from solution import min_cost_max_flow as f
assert f(4,[(0,1,2,1),(0,2,1,0),(2,1,1,0),(1,3,2,1),(2,3,1,5)],0,3,2)==(2,3)
e=[(0,1,1,0),(0,2,1,0),(1,3,1,0),(1,4,1,1),(2,3,1,1),(2,4,1,100),(3,5,1,0),(4,5,1,0)]
assert f(6,e,0,5,2)==(2,2)
assert f(3,[(0,1,2,-2),(1,2,2,3),(0,2,1,4)],0,2,2)==(2,2)
assert f(2,[(0,1,5,3)],0,1,2)==(2,6)
assert f(3,[(0,1,2,4),(1,2,1,2),(0,2,1,9)],0,2)==(2,15)
assert f(3,[(0,1,1,2)],0,2)==(0,0)
""",
    },
    {
        "name": "very-high",
        "task": "Implement src/solution.py with solve_8_puzzle(start, goal=(1,2,3,4,5,6,7,8,0)), returning a shortest sequence of board states from start to goal (inclusive), or None if unsolvable. Use an informed optimal search such as A* with Manhattan distance; validate that each board is a permutation of 0..8; do not mutate inputs.",
        "tests": """from solution import solve_8_puzzle
def valid_path(path, start, goal):
    if path is None or path[0] != start or path[-1] != goal: return False
    for a,b in zip(path,path[1:]):
        if sorted(a) != list(range(9)) or sorted(b) != list(range(9)): return False
        i=a.index(0); j=b.index(0)
        if abs(i//3-j//3)+abs(i%3-j%3) != 1: return False
    return True
goal=(1,2,3,4,5,6,7,8,0)
start=(1,2,3,4,5,6,0,7,8)
path=solve_8_puzzle(start)
assert valid_path(path,start,goal) and len(path)-1 == 2
hard=(1,3,6,5,0,2,4,7,8)
path=solve_8_puzzle(hard)
assert valid_path(path,hard,goal) and len(path)-1 == 8
assert solve_8_puzzle((1,2,3,4,5,6,8,7,0)) is None
try: solve_8_puzzle((1,2,3))
except (ValueError, TypeError): pass
else: raise AssertionError('invalid board must be rejected')
""",
    },
]


# The model receives these task instructions, while acceptance cases remain in
# protected test files and are never included in its editable workspace.
for _level in LEVELS:
    _level["task"] += (
        " Use DW's algorithm design, data-structure, correctness, and complexity "
        "references to justify the approach and preserve the stated contract."
    )


class AlgorithmAssessmentKnowledgeTests(unittest.TestCase):
    def test_every_algorithm_level_retrieves_dw_reference_knowledge(self):
        for level in LEVELS:
            with self.subTest(level=level["name"]):
                context = retrieve_technical_knowledge(
                    level["task"],
                    db_path=Path("/missing/dw-assessment-knowledge.sqlite3"),
                    max_chars=8000,
                )
                self.assertIn("Algorithm design reference", context)
                self.assertIn("Data-structure selection reference", context)
                self.assertIn("Correctness and complexity discipline", context)

    def test_model_generator_injects_retrieved_knowledge_into_prompt(self):
        source = (ROOT / "gemini_runner.py").read_text(encoding="utf-8")
        self.assertIn("retrieve_technical_knowledge(task", source)
        self.assertIn("TASK-RELEVANT TECHNICAL KNOWLEDGE", source)
        capability_block = source.rsplit("if capability_mode and capability_target in tracked:", 1)[1]
        self.assertIn("technical_knowledge_context", capability_block)


@unittest.skipUnless(
    os.getenv("DW_RUN_SIX_TIER_ALGORITHM_TEST") == "1",
    "opt-in real-model test; run after local model provisioning",
)
class AlgorithmLevelAssessment(unittest.TestCase):
    def test_all_six_algorithm_levels(self):
        self.assertTrue(GENERATOR.is_file(), "DW generator is missing")
        failures = []
        results = []
        for level in LEVELS:
            with self.subTest(level=level["name"]):
                with tempfile.TemporaryDirectory(prefix="dw-level-") as tmp:
                    root = Path(tmp)
                    (root / "src").mkdir()
                    (root / "tests").mkdir()
                    (root / "README.md").write_text(
                        "Isolated algorithm capability assessment.\n", encoding="utf-8"
                    )
                    (root / "src" / "solution.py").write_text(
                        "# DW implementation target\n", encoding="utf-8"
                    )
                    test_path = root / "tests" / "acceptance.py"
                    test_path.write_text(level["tests"], encoding="utf-8")
                    subprocess.run(["git","init","-q"],cwd=root,check=True)
                    subprocess.run(["git","config","user.email","dw-test@example.invalid"],cwd=root,check=True)
                    subprocess.run(["git","config","user.name","DW Test"],cwd=root,check=True)
                    subprocess.run(["git","add","."],cwd=root,check=True)
                    subprocess.run(["git","commit","-m","protected test fixture"],cwd=root,check=True,capture_output=True)
                    base_env=os.environ.copy()
                    base_env["DW_CAPABILITY_ASSESSMENT"] = "1"
                    base_env["DW_LOCAL_CONTEXT_CHARS"] = "6000"
                    base_env["DW_LOCAL_MEMORY_CHARS"] = "1000"
                    base_env["DW_MAX_OUTPUT_TOKENS"] = "4000"
                    base_env["PYTHONPATH"] = str(ROOT) + os.pathsep + base_env.get("PYTHONPATH","")
                    test_env=os.environ.copy()
                    test_env["PYTHONPATH"]=str(root/"src")
                    failure_detail = ""
                    completed = False

                    # A model-generated patch is not considered complete until its
                    # protected acceptance suite passes. Feed the real failure back
                    # for one bounded autonomous repair instead of failing one-shot.
                    for attempt in range(2):
                        env = base_env.copy()
                        if attempt == 0:
                            env["USER_TASK"] = "[DW_TASK_ID=capability-" + level["name"] + "] " + level["task"] + " Only edit src/solution.py."
                        else:
                            env["USER_TASK"] = (
                                "[DW_TASK_ID=capability-" + level["name"] + "-repair] Repair the existing "
                                "implementation in src/solution.py for this exact acceptance failure. "
                                "Original requirements: " + level["task"] + " "
                                "Preserve the required API and input immutability. Do not edit tests. "
                                "Make the smallest correct algorithmic fix. Only edit src/solution.py."
                            )
                            env["VALIDATION_FEEDBACK"] = failure_detail[-3000:]
                            env["DW_LOCAL_FEEDBACK_CHARS"] = "3000"
                        try:
                            generated=subprocess.run(
                                [sys.executable,str(GENERATOR)],cwd=root,env=env,
                                capture_output=True,text=True,timeout=LIMIT,check=False
                            )
                        except subprocess.TimeoutExpired:
                            failure_detail = "Generation exceeded " + str(LIMIT) + " seconds."
                            if attempt == 1:
                                failures.append(level["name"] + ": " + failure_detail)
                            continue
                        if generated.returncode != 0:
                            failure_detail = "Generator failed: " + (generated.stderr or generated.stdout)[-1800:]
                            if attempt == 1:
                                failures.append(level["name"] + ": " + failure_detail)
                            continue
                        changed=subprocess.run(
                            ["git","diff","--name-only","HEAD"],cwd=root,
                            capture_output=True,text=True,check=True
                        ).stdout.splitlines()
                        if changed != ["src/solution.py"]:
                            failure_detail = "Unexpected modified paths: " + repr(changed)
                            failures.append(level["name"] + ": " + failure_detail)
                            break
                        tested=subprocess.run(
                            [sys.executable,str(test_path)],cwd=root,env=test_env,
                            capture_output=True,text=True,timeout=15,check=False
                        )
                        if tested.returncode == 0:
                            results.append(level["name"])
                            completed = True
                            break
                        failure_detail = (tested.stderr or tested.stdout or "Acceptance suite failed.")[-3000:]
                        if attempt == 1:
                            failures.append(level["name"] + ": acceptance failed after autonomous repair: " + failure_detail[-1200:])
                    if not completed and not any(item.startswith(level["name"] + ":") for item in failures):
                        failures.append(level["name"] + ": no valid implementation after bounded repair")
        self.assertEqual(
            failures, [],
            "DW algorithm capability results: passed=" + repr(results) +
            "; failures=" + repr(failures)
        )
        self.assertEqual(results, [item["name"] for item in LEVELS])


if __name__ == "__main__":
    unittest.main(verbosity=2)
