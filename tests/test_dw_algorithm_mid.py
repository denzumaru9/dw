"""Focused Mid Level algorithm test for DW (local model only)."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "gemini_runner.py"
GENERATION_TIMEOUT = 100
ACCEPTANCE_TIMEOUT = 10

TASK = (
    "Implement src/solution.py with dijkstra(graph, source), where graph maps "
    "each node to iterable (neighbor, nonnegative_weight) pairs. Return distances "
    "for reachable nodes only. If source is absent return {}. Reject negative "
    "weights with ValueError. Do not mutate graph."
)
ACCEPTANCE = """from solution import dijkstra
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
"""


class MidLevelAssessment(unittest.TestCase):
    def test_dijkstra_contract(self):
        self.assertTrue(GENERATOR.is_file(), "DW generator is missing")
        with tempfile.TemporaryDirectory(prefix="dw-mid-") as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "tests").mkdir()
            (root / "README.md").write_text("Isolated Mid Level assessment.\\n", encoding="utf-8")
            (root / "src" / "solution.py").write_text("# implementation target\\n", encoding="utf-8")
            test_path = root / "tests" / "acceptance.py"
            test_path.write_text(ACCEPTANCE, encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "dw-test@example.invalid"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "DW Test"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "-m", "protected Mid Level fixture"], cwd=root, check=True, capture_output=True)

            env = os.environ.copy()
            env.update({
                "USER_TASK": "[DW_TASK_ID=capability-mid] " + TASK + " Only edit src/solution.py.",
                "DW_CAPABILITY_ASSESSMENT": "1",
                "DW_EXTERNAL_AI_ENABLED": "false",
                "DW_PROVIDER_ORDER": "local",
                "DW_LOCAL_CONTEXT_CHARS": "6000",
                "DW_LOCAL_MEMORY_CHARS": "1000",
                "DW_MAX_OUTPUT_TOKENS": "2500",
                "PYTHONPATH": str(ROOT),
            })
            test_env = os.environ.copy()
            test_env["PYTHONPATH"] = str(root / "src")

            try:
                generated = subprocess.run(
                    [sys.executable, str(GENERATOR)], cwd=root, env=env,
                    capture_output=True, text=True, timeout=GENERATION_TIMEOUT,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                self.fail("Mid Level generation exceeded 100 seconds.")

            self.assertEqual(
                generated.returncode, 0,
                "DW generator failed: " + (generated.stderr or generated.stdout)[-2500:],
            )
            changed = subprocess.run(
                ["git", "diff", "--name-only", "HEAD"], cwd=root,
                capture_output=True, text=True, check=True,
            ).stdout.splitlines()
            self.assertEqual(changed, ["src/solution.py"], "Unexpected modified paths.")

            tested = subprocess.run(
                [sys.executable, str(test_path)], cwd=root, env=test_env,
                capture_output=True, text=True, timeout=ACCEPTANCE_TIMEOUT, check=False,
            )
            self.assertEqual(
                tested.returncode, 0,
                "Mid Level acceptance failed: " + (tested.stderr or tested.stdout)[-2500:],
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
