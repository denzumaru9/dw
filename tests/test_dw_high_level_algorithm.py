"""Opt-in, model-backed high-level algorithm design and repair test for DW.

Run with DW_RUN_HIGH_LEVEL_ALGORITHM_TEST=1 and one explicitly selected,
configured provider. The fixture is synthetic and isolated from repository code.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dw_engine.clarification import write_request
import gemini_runner
GENERATOR = ROOT / "gemini_runner.py"
SOURCE_PATH = "src/min_cost_flow.py"
TEST_PATH = "tests/test_min_cost_flow.py"

ACCEPTANCE_TESTS = r'''import unittest

from min_cost_flow import min_cost_max_flow


class MinCostMaxFlowTests(unittest.TestCase):
    def test_finds_minimum_cost_flow(self):
        edges = [(0, 1, 2, 1), (0, 2, 1, 0), (2, 1, 1, 0),
                 (1, 3, 2, 1), (2, 3, 1, 5)]
        self.assertEqual(min_cost_max_flow(4, edges, 0, 3, 2), (2, 3))

    def test_residual_edges_reroute_an_earlier_greedy_choice(self):
        edges = [
            (0, 1, 1, 0), (0, 2, 1, 0),
            (1, 3, 1, 0), (1, 4, 1, 1),
            (2, 3, 1, 1), (2, 4, 1, 100),
            (3, 5, 1, 0), (4, 5, 1, 0),
        ]
        self.assertEqual(min_cost_max_flow(6, edges, 0, 5, 2), (2, 2))

    def test_supports_negative_edge_costs_without_negative_cycles(self):
        edges = [(0, 1, 2, -2), (1, 2, 2, 3), (0, 2, 1, 4)]
        self.assertEqual(min_cost_max_flow(3, edges, 0, 2, 2), (2, 2))

    def test_respects_capacity_and_requested_flow_limit(self):
        edges = [(0, 1, 5, 3)]
        self.assertEqual(min_cost_max_flow(2, edges, 0, 1, 2), (2, 6))

    def test_returns_maximum_available_flow_when_limit_is_omitted(self):
        edges = [(0, 1, 2, 4), (1, 2, 1, 2), (0, 2, 1, 9)]
        self.assertEqual(min_cost_max_flow(3, edges, 0, 2), (2, 15))

    def test_returns_zero_when_sink_is_unreachable(self):
        self.assertEqual(min_cost_max_flow(3, [(0, 1, 1, 2)], 0, 2), (0, 0))

    def test_ignores_zero_capacity_edges(self):
        self.assertEqual(min_cost_max_flow(2, [(0, 1, 0, 1)], 0, 1), (0, 0))

    def test_does_not_mutate_input_edges(self):
        edges = [(0, 1, 2, 3), (1, 2, 2, 4)]
        original = list(edges)
        min_cost_max_flow(3, edges, 0, 2, 1)
        self.assertEqual(edges, original)

    def test_rejects_invalid_vertices_and_negative_capacity(self):
        with self.assertRaises((ValueError, TypeError)):
            min_cost_max_flow(2, [(0, 1, -1, 0)], 0, 1)
        with self.assertRaises((ValueError, TypeError)):
            min_cost_max_flow(2, [], 0, 2)

    def test_scales_to_many_independent_augmenting_paths(self):
        count = 40
        edges = []
        for node in range(1, count + 1):
            edges.extend([(0, node, 1, 1), (node, count + 1, 1, 1)])
        self.assertEqual(
            min_cost_max_flow(count + 2, edges, 0, count + 1, count),
            (count, count * 2),
        )


if __name__ == "__main__":
    unittest.main()
'''


TASK = (
    "[DW_TASK_ID=high-level-min-cost-max-flow] Design and implement an efficient "
    "minimum-cost maximum-flow algorithm in the existing file src/min_cost_flow.py. "
    "The public API must be min_cost_max_flow(node_count, edges, source, sink, "
    "max_flow=None), where edges is an iterable of (u, v, capacity, cost), and "
    "the result is (flow_sent, total_cost). Build a residual network with reverse "
    "edges so later augmentations can undo earlier choices. Support non-negative "
    "integer capacities and integer edge costs, including negative edge costs "
    "when there is no reachable negative-cost cycle. Use a sound shortest "
    "augmenting path strategy suitable for negative costs (for example initial "
    "Bellman-Ford potentials followed by Dijkstra on reduced costs), not brute "
    "force or enumeration of all paths. Validate arguments, preserve input data, "
    "stop at max_flow when supplied, otherwise send as much flow as possible, "
    "and return partial maximum flow when the sink is unreachable. Do not modify "
    "tests/test_min_cost_flow.py. Only implement src/min_cost_flow.py. The "
    "acceptance suite includes residual rerouting, negative costs, capacity "
    "limits, unreachable sinks, validation, input immutability and scale. Use DW's algorithm design, graph, data-structure, correctness, and complexity references to guide the implementation and its proof obligations."
)



class RejectionContextTests(unittest.TestCase):
    def test_source_context_does_not_invent_patch_mismatch_reason(self):
        with tempfile.TemporaryDirectory(prefix="dw-rejection-context-") as directory:
            root = Path(directory)
            (root / "src").mkdir()
            current_source = "def calculate():\\n    return 1\\n"
            (root / "src" / "sample.py").write_text(current_source, encoding="utf-8")
            rejection = "candidate contains no changed production implementation file"
            enriched = gemini_runner.rejection_with_source_context(
                rejection,
                {"changes": [{"path": "src/sample.py", "content": current_source}]},
                root=root,
            )
            self.assertIn(rejection, enriched)
            self.assertIn("EXACT CURRENT SOURCE", enriched)
            self.assertIn(current_source, enriched)
            self.assertNotIn("previous patch did not match", enriched.lower())


class ConversationCodingGateTests(unittest.TestCase):
    def test_intent_patterns_are_compiled_regular_expressions(self):
        import re
        self.assertIsInstance(gemini_runner.classify_task_intent.__globals__["_CODE_ACTION"], re.Pattern)

    def test_conversation_and_review_intents_never_authorize_generation(self):
        self.assertEqual(gemini_runner.classify_task_intent("Jelaskan cara kerja fungsi ini")["intent"], "conversation")
        self.assertEqual(gemini_runner.classify_task_intent("Review kode ini dan cari bug")["intent"], "conversation")

    def test_explicit_code_request_is_routed_to_generator(self):
        self.assertEqual(gemini_runner.classify_task_intent("Buat fungsi Python untuk menghitung faktorial")["intent"], "code")

    def test_explain_how_to_implement_stays_conversation(self):
        self.assertEqual(gemini_runner.classify_task_intent("Jelaskan cara mengimplementasikan algoritma ini")["intent"], "conversation")
        self.assertEqual(gemini_runner.classify_task_intent("Explain how to implement this algorithm")["intent"], "conversation")

    def test_mixed_review_then_explicit_fix_is_coding(self):
        self.assertEqual(gemini_runner.classify_task_intent("Review kode ini lalu perbaiki bug-nya")["intent"], "code")
        self.assertEqual(gemini_runner.classify_task_intent("[DW_TASK_ID=capability-demo] Design and implement a parser")["intent"], "code")

    def test_ambiguous_target_is_not_write_authorization(self):
        self.assertEqual(gemini_runner.classify_task_intent("src/sample.py")["intent"], "ambiguous")

    def test_instruction_echo_is_rejected_as_invalid_python(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "src" / "sample.py"
            target.parent.mkdir()
            target.write_text("def calculate():\n    raise NotImplementedError\n", encoding="utf-8")
            reason = gemini_runner.validate_generated_source(
                [{"path": "src/sample.py", "content": "Requirements: implement calculate"}],
                "Implement calculate",
                root=root,
            )
            self.assertIn("not executable source", reason)

    def test_missing_function_self_import_and_placeholder_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "src" / "sample.py"
            target.parent.mkdir()
            target.write_text("def calculate():\n    raise NotImplementedError\n", encoding="utf-8")
            missing = gemini_runner.validate_generated_source(
                [{"path": "src/sample.py", "content": "import math\n"}], "Implement calculate", root=root
            )
            self.assertIn("removed existing public function calculate", missing)
            self_import = gemini_runner.validate_generated_source(
                [{"path": "src/sample.py", "content": "from sample import calculate\n"}],
                "Implement calculate", root=root,
            )
            self.assertIn("imports itself", self_import)
            placeholder = gemini_runner.validate_generated_source(
                [{"path": "src/sample.py", "content": "def calculate():\n    pass\n"}],
                "Implement calculate", root=root,
            )
            self.assertIn("remains a placeholder", placeholder)
            valid = gemini_runner.validate_generated_source(
                [{"path": "src/sample.py", "content": "def calculate():\n    return 42\n"}],
                "Implement calculate", root=root,
            )
            self.assertIsNone(valid)


@unittest.skipUnless(
    os.getenv("DW_RUN_HIGH_LEVEL_ALGORITHM_TEST") == "1",
    "opt-in real-model test; set DW_RUN_HIGH_LEVEL_ALGORITHM_TEST=1",
)
class HighLevelAlgorithmDesignTests(unittest.TestCase):
    def test_dw_designs_min_cost_max_flow_from_natural_language(self):
        self.assertTrue(GENERATOR.is_file(), "DW model-driven generator is missing")
        with tempfile.TemporaryDirectory(prefix="dw-high-level-algorithm-") as directory:
            root = Path(directory)
            (root / "src").mkdir()
            (root / "tests").mkdir()
            (root / "README.md").write_text(
                "Algorithm design exercise: implement minimum-cost maximum-flow "
                "with a residual network, shortest augmenting paths, and support "
                "for negative edge costs using potentials.\n",
                encoding="utf-8",
            )
            (root / SOURCE_PATH).write_text(
                '"""Minimum-cost maximum-flow algorithm; implementation pending."""\n\n'
                "def min_cost_max_flow(node_count, edges, source, sink, max_flow=None):\n"
                '    """Return (flow_sent, total_cost) for a capacitated directed graph."""\n'
                "    raise NotImplementedError\n",
                encoding="utf-8",
            )
            test_file = root / TEST_PATH
            test_file.write_text(ACCEPTANCE_TESTS, encoding="utf-8")
            protected_test_hash = hashlib.sha256(test_file.read_bytes()).hexdigest()

            def git(*args):
                subprocess.run(["git", *args], cwd=root, check=True,
                               capture_output=True, text=True)

            git("init", "-q")
            git("config", "user.email", "dw-high-level-test@example.invalid")
            git("config", "user.name", "DW High-Level Test")
            git("add", "README.md", SOURCE_PATH, TEST_PATH)
            git("commit", "-m", "test fixture: high-level algorithm design")

            env = os.environ.copy()
            clarification_path = root / ".dw" / "clarification-request.json"
            clarification_path.parent.mkdir(parents=True, exist_ok=True)
            clarification_path.unlink(missing_ok=True)
            env["DW_CLARIFICATION_OUTPUT"] = str(clarification_path)
            env["DW_CLARIFICATION_REQUEST_PATH"] = str(clarification_path)
            env["DW_CLARIFICATION_ANSWER_PATH"] = str(root / ".dw" / "clarification-answer.json")
            env["DW_CAPABILITY_ASSESSMENT"] = "1"
            env["DW_LOCAL_CONTEXT_CHARS"] = "6000"
            env["DW_LOCAL_MEMORY_CHARS"] = "1000"
            env.setdefault("DW_MAX_OUTPUT_TOKENS", "4000")
            env["USER_TASK"] = TASK
            env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
            result = subprocess.run(
                [sys.executable, str(GENERATOR)],
                cwd=root, env=env, capture_output=True, text=True,
                timeout=int(env.get("DW_HIGH_LEVEL_TEST_TIMEOUT", "120")),
                check=False,
            )
            print("DW_INITIAL_GENERATOR_STDOUT_BEGIN")
            print(result.stdout[-12000:])
            print("DW_INITIAL_GENERATOR_STDERR_BEGIN")
            print(result.stderr[-4000:])
            print("DW_INITIAL_GENERATOR_STDOUT_END")
            if result.returncode == 3 and clarification_path.is_file():
                question = json.loads(clarification_path.read_text(encoding="utf-8"))
                self.fail(
                    "DW coding acceptance blocked with NEEDS_INPUT; this is not a passing "
                    "coding result. Question: "
                    + question.get("question", "Please clarify the blocked requirement.")
                    + " | reason: " + question.get("reason", "")
                )
            self.assertEqual(
                result.returncode, 0,
                "DW could not design/apply the algorithm from the natural-language task.\\n"
                + result.stdout[-10000:] + "\\n" + result.stderr[-10000:],
            )
            self.assertEqual(
                hashlib.sha256(test_file.read_bytes()).hexdigest(),
                protected_test_hash,
                "DW changed the protected acceptance tests instead of implementing the algorithm.",
            )
            changed = subprocess.run(
                ["git", "diff", "--name-only", "HEAD"],
                cwd=root, capture_output=True, text=True, check=True,
            ).stdout.splitlines()
            self.assertEqual(changed, [SOURCE_PATH])

            # unittest discovery adds tests/ to sys.path, not src/.  The
            # implementation is intentionally a standalone module under src/;
            # expose that directory explicitly for the acceptance subprocess.
            suite_env = os.environ.copy()
            # Generated code is imported by the acceptance subprocess. Never expose
            # the provider credential to model-generated code while executing tests.
            suite_env.pop("DW_INFERWAY_API_KEY", None)
            suite_env["PYTHONPATH"] = str(root / "src") + os.pathsep + suite_env.get("PYTHONPATH", "")
            suite = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p",
                 "test_min_cost_flow.py", "-v"],
                cwd=root, env=suite_env, capture_output=True, text=True, check=False,
            )
            # Autonomous coding includes bounded test-feedback repair, not only a
            # one-shot generation. Keep the task and protected suite unchanged;
            # feed real failing assertions back to DW for up to two repair rounds.
            for repair_round in range(2):
                if suite.returncode == 0:
                    break
                failure_report = (suite.stdout + "\\n" + suite.stderr)[-1800:]
                repair_env = os.environ.copy()
                repair_task = (
                    "[DW_TASK_ID=high-level-min-cost-max-flow-repair] Fix only "
                    "src/min_cost_flow.py using the failing tests below. Keep API, "
                    "residual reverse edges, negative-cost correctness, validation, "
                    "input immutability; do not edit tests. Round " +
                    str(repair_round + 1) + ". Failures:\\n" + failure_report
                )
                # USER_TASK is capped at 3,000 chars by DW; leave ample headroom
                # for task metadata added by the model-driven workflow.
                repair_env["USER_TASK"] = repair_task[:2800]
                repair_env["PYTHONPATH"] = str(ROOT) + os.pathsep + repair_env.get("PYTHONPATH", "")
                repair = subprocess.run(
                    [sys.executable, str(GENERATOR)],
                    cwd=root, env=repair_env, capture_output=True, text=True,
                    timeout=int(repair_env.get("DW_HIGH_LEVEL_TEST_TIMEOUT", "120")),
                    check=False,
                )
                print("DW_REPAIR_ROUND_" + str(repair_round + 1) + "_STDOUT_BEGIN")
                print(repair.stdout[-10000:])
                print("DW_REPAIR_ROUND_" + str(repair_round + 1) + "_STDOUT_END")
                print("DW_REPAIR_ROUND_" + str(repair_round + 1) + "_STDERR")
                print(repair.stderr[-4000:])
                self.assertEqual(
                    repair.returncode, 0,
                    "DW autonomous repair round could not apply a focused fix.\\n" +
                    repair.stdout[-8000:] + "\\n" + repair.stderr[-8000:],
                )
                self.assertEqual(
                    hashlib.sha256(test_file.read_bytes()).hexdigest(),
                    protected_test_hash,
                    "DW changed the protected acceptance tests during repair.",
                )
                changed = subprocess.run(
                    ["git", "diff", "--name-only", "HEAD"],
                    cwd=root, capture_output=True, text=True, check=True,
                ).stdout.splitlines()
                self.assertEqual(changed, [SOURCE_PATH])
                suite = subprocess.run(
                    [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p",
                     "test_min_cost_flow.py", "-v"],
                    cwd=root, env=suite_env, capture_output=True, text=True, check=False,
                )
            generated_source = (root / SOURCE_PATH).read_text(encoding="utf-8")
            print("DW_GENERATED_SOURCE_BEGIN")
            print(generated_source[:16000])
            print("DW_GENERATED_SOURCE_END")
            print("DW_FINAL_ACCEPTANCE_OUTPUT")
            print((suite.stdout + "\\n" + suite.stderr)[-10000:])
            if suite.returncode != 0:
                failure_evidence = (suite.stdout + "\\n" + suite.stderr)[-1000:]
                request = write_request(
                    {
                        "question": "The algorithm still fails the acceptance cases after two repair rounds. Which additional requirement or design constraint should DW use to resolve the remaining ambiguity?",
                        "reason": "The local implementation could not satisfy the protected test suite. Failure evidence: " + failure_evidence,
                        "missing_information": ["Any intended algorithmic constraint or edge-case priority not captured by the current task description."],
                    },
                    task=TASK,
                    output_path=clarification_path,
                )
                self.fail(
                    "DW coding acceptance failed after two repair rounds; "
                    "NEEDS_INPUT is not an acceptance pass. "
                    + request["question"]
                    + " | reason: " + request.get("reason", "")
                )
            self.assertEqual(suite.returncode, 0, suite.stdout + suite.stderr)
            self.assertIn("Ran 10 tests", suite.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
