"""Tests for deterministic DW-native task, plan, synthesis and benchmark contracts."""
import os
import unittest
from unittest.mock import patch
from dw_engine.native_engine import (
    BenchmarkSuite, EngineeringPlan, PlanStep, NativeModeError,
    enforce_native_mode, parse_task_spec, score_results, score_run_bundle,
    compare_paired, synthesize_python_function, SynthesisError,
    retrieve_knowledge_context, open_debugging_case, DebuggingCase, DebugHypothesis,
)

class TaskContractTests(unittest.TestCase):
    def test_bilingual_code_request_and_path(self):
        spec = parse_task_spec("Tolong buatkan fungsi Python di src/solver.py untuk mengurutkan data.")
        self.assertEqual((spec.intent, spec.language, spec.target_paths), ("code", "python", ("src/solver.py",)))
        self.assertTrue(spec.write_permission)

    def test_review_and_ambiguous_requests_never_write(self):
        for request in ("Tinjau src/solver.py dan jelaskan bug-nya", "Periksa src/solver.py", "Jangan buatkan kode; jelaskan konsepnya"):
            self.assertFalse(parse_task_spec(request).write_permission)

    def test_hard_constraints_survive_explicit_code_request(self):
        spec = parse_task_spec("Implement Python di src/a.py; jangan ubah test; offline only; no new dependencies")
        self.assertTrue(spec.write_permission)
        self.assertTrue({"no_test_edits", "offline_only", "no_new_dependencies"}.issubset(spec.hard_constraints))
        self.assertFalse(spec.network_allowed)

    def test_unsafe_target_rejected(self):
        spec = parse_task_spec("Fix ../secrets/config.py")
        self.assertFalse(spec.write_permission)
        self.assertEqual(spec.target_paths, ())
        self.assertIn("unsafe_target_rejected", spec.hard_constraints)

    def test_absolute_and_windows_targets_rejected(self):
        for request in ("Fix /etc/private.py", "Fix C:\\secrets\\private.py"):
            self.assertFalse(parse_task_spec(request).write_permission)

    def test_invalid_request_rejected(self):
        with self.assertRaises(ValueError):
            parse_task_spec(" ")
        with self.assertRaises(TypeError):
            parse_task_spec(None)

class NativeGuardTests(unittest.TestCase):
    def test_model_and_network_denied(self):
        self.assertEqual(enforce_native_mode(), {"model_calls_allowed": False, "network_allowed": False})
        with self.assertRaises(NativeModeError):
            enforce_native_mode(model_call=True)
        with self.assertRaises(NativeModeError):
            enforce_native_mode(network_access=True)

    def test_unsafe_environment_override_denied(self):
        with patch.dict(os.environ, {"DW_NATIVE_ALLOW_MODEL": "true"}):
            with self.assertRaises(NativeModeError):
                enforce_native_mode()

class PlanningTests(unittest.TestCase):
    def test_dependency_order_and_cycle_detection(self):
        plan = EngineeringPlan("Implement feature", (
            PlanStep("verify", "Run tests", ("code",), expected_result="pass"),
            PlanStep("inspect", "Inspect", expected_result="map"),
            PlanStep("code", "Patch", ("inspect",), expected_result="patch"),
        ), acceptance_criteria=("tests pass",))
        self.assertEqual(plan.validate(), ["inspect", "code", "verify"])
        cycle = EngineeringPlan("x", (
            PlanStep("a", "A", ("b",), expected_result="a"),
            PlanStep("b", "B", ("a",), expected_result="b"),
        ), acceptance_criteria=("done",))
        with self.assertRaises(ValueError):
            cycle.validate()

class SynthesisTests(unittest.TestCase):
    def test_ast_synthesis_passes_functional_oracle(self):
        ir = {
            "name": "count_even", "args": ["values"],
            "body": [{"return": {"call": {"function": "sum", "args": [{
                "generator": {
                    "elt": {"const": 1}, "target": "value", "iter": {"name": "values"},
                    "ifs": [{"compare": {"op": "eq",
                        "left": {"binop": {"op": "mod", "left": {"name": "value"}, "right": {"const": 2}}},
                        "right": {"const": 0}}}],
                }
            }]}}}],
        }
        source = synthesize_python_function(ir)
        namespace = {}
        exec(compile(source, "<generated>", "exec"), {"__builtins__": {"sum": sum}}, namespace)
        self.assertEqual(namespace["count_even"]([1, 2, 4, 7, 0, -2]), 4)

    def test_unapproved_builtin_and_dunder_rejected(self):
        with self.assertRaises(SynthesisError):
            synthesize_python_function({"name": "f", "args": ["x"], "body": [
                {"return": {"call": {"function": "eval", "args": [{"name": "x"}]}}}
            ]})
        with self.assertRaises(SynthesisError):
            synthesize_python_function({"name": "f", "args": ["__globals__"], "body": [
                {"return": {"name": "__globals__"}}
            ]})

class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.suite = BenchmarkSuite.from_dict({"suite_id": "suite-v1", "tasks": [
            {"id": "i", "category": "intent"}, {"id": "a", "category": "algorithm"},
            {"id": "d", "category": "debug"},
        ]})

    def test_exact_suite_scoring_and_categories(self):
        result = score_results(self.suite, "dw_native", [
            {"task_id": "i", "passed": True}, {"task_id": "a", "passed": False},
            {"task_id": "d", "passed": True},
        ])
        self.assertEqual((result["attempted"], result["passed"], result["failed"]), (3, 2, 1))
        self.assertEqual(result["by_category"]["algorithm"]["pass_rate"], 0.0)

    def test_missing_duplicate_unknown_and_malformed_results_rejected(self):
        cases = (
            [],
            [{"task_id": "i", "passed": True}] * 2,
            [{"task_id": "x", "passed": True}],
            [{"task_id": "i", "passed": 1}],
        )
        for rows in cases:
            with self.assertRaises(ValueError):
                score_results(self.suite, "dw_native", rows)

    def test_cancelled_and_unproven_native_runs_not_scored(self):
        bundle = {
            "suite_id": "suite-v1", "suite_sha256": self.suite.suite_sha256, "track": "dw_native", "status": "completed",
            "commit_sha": "a" * 40, "config": {}, "environment": {},
            "model_calls": False, "network_access": False,
            "results": [{"task_id": key, "passed": True, "evidence": "artifact://" + key} for key in ("i", "a", "d")],
        }
        self.assertEqual(score_run_bundle(self.suite, bundle)["passed"], 3)
        for change in ({"status": "cancelled"}, {"network_access": True}, {"model_calls": True}, {"commit_sha": "bad"}, {"suite_sha256": "0" * 64}):
            invalid = dict(bundle)
            invalid.update(change)
            with self.assertRaises(ValueError):
                score_run_bundle(self.suite, invalid)


    def test_qwen_track_requires_explicit_model_provenance(self):
        bundle = {
            "suite_id": self.suite.suite_id, "suite_sha256": self.suite.suite_sha256,
            "track": "qwen_only", "status": "completed", "commit_sha": "b" * 40,
            "config": {"model_id": "Qwen2.5-Coder-1.5B"}, "environment": {},
            "model_calls": True, "network_access": False,
            "results": [{"task_id": key, "passed": True, "evidence": "artifact://" + key} for key in ("i", "a", "d")],
        }
        self.assertEqual(score_run_bundle(self.suite, bundle)["track"], "qwen_only")
        invalid = dict(bundle)
        invalid["config"] = {}
        with self.assertRaises(ValueError):
            score_run_bundle(self.suite, invalid)

    def test_completed_qwen_run_with_task_misses_remains_scorable(self):
        bundle = {
            "suite_id": self.suite.suite_id, "suite_sha256": self.suite.suite_sha256,
            "track": "qwen_only", "status": "completed", "commit_sha": "c" * 40,
            "config": {"model_id": "Qwen-local"}, "environment": {},
            "model_calls": True, "network_access": True,
            "results": [
                {"task_id": "i", "passed": True, "evidence": "artifact://i"},
                {"task_id": "a", "passed": False, "evidence": "artifact://a"},
                {"task_id": "d", "passed": False, "evidence": "artifact://d"},
            ],
        }
        score = score_run_bundle(self.suite, bundle)
        self.assertEqual((score["attempted"], score["passed"], score["failed"]), (3, 1, 2))

    def test_paired_score_reports_wins_ties_losses(self):
        left = [{"task_id": "i", "passed": True}, {"task_id": "a", "passed": False}, {"task_id": "d", "passed": True}]
        right = [{"task_id": "i", "passed": False}, {"task_id": "a", "passed": True}, {"task_id": "d", "passed": True}]
        result = compare_paired(self.suite, left, right)
        self.assertEqual((result["left_wins"], result["ties"], result["right_wins"]), (1, 1, 1))


class KnowledgeAndDebuggingTests(unittest.TestCase):
    def test_knowledge_bridge_discloses_aggregate_provenance(self):
        from pathlib import Path
        context = retrieve_knowledge_context(
            "Design PostgreSQL schema migrations and query indexes",
            db_path=Path("/missing/dw-knowledge.sqlite3"),
        )
        self.assertGreater(context.character_count, 0)
        self.assertEqual(context.provenance_status, "aggregate_only")
        self.assertEqual(context.source_ids, ())
        self.assertIn("per-record IDs", context.limitation)

    def test_debugging_case_does_not_claim_unverified_root_cause(self):
        case = open_debugging_case("AssertionError: expected 5, actual 4")
        case.validate()
        self.assertEqual(case.failure_code, "TEST_ASSERTION")
        self.assertFalse(case.root_cause_confirmed)

    def test_confirmed_root_cause_requires_evidence_and_experiment(self):
        invalid = DebuggingCase("TEST_ASSERTION", "assertion failed", "inspect", (), True)
        with self.assertRaises(ValueError):
            invalid.validate()
        valid = DebuggingCase(
            "TEST_ASSERTION", "assertion failed", "inspect",
            (DebugHypothesis("h1", "boundary condition is wrong", ("test-case-7",),
                             "run boundary fixture", "confirmed"),),
            True,
        )
        valid.validate()

if __name__ == "__main__":
    unittest.main(verbosity=2)


class ComposedNativePipelineTests(unittest.TestCase):
    def setUp(self):
        from dw_engine.native_engine import EngineeringPlan, PlanStep
        self.plan = EngineeringPlan(
            "Create a Python increment helper",
            (PlanStep("synthesize", "Build function", target_paths=("src/solver.py",),
                      expected_result="A compilable Python function"),),
            acceptance_criteria=("Function returns input plus one",),
        )
        self.ir = {
            "name": "increment", "args": ["value"],
            "body": [{"return": {"binop": {
                "op": "add", "left": {"name": "value"}, "right": {"const": 1},
            }}}],
        }

    def test_composed_pipeline_returns_review_only_source(self):
        from dw_engine.native_engine import prepare_native_engineering_draft
        result = prepare_native_engineering_draft(
            "Implement a Python function in src/solver.py that increments a value",
            plan=self.plan, ir=self.ir,
        )
        self.assertEqual(result.status, "ready_for_review")
        self.assertEqual(result.target_path, "src/solver.py")
        self.assertEqual(result.plan_order, ("synthesize",))
        self.assertIn("def increment", result.generated_source)
        self.assertIn("review-only", result.reason)
        namespace = {}
        exec(compile(result.generated_source, "<dw-native-review-test>", "exec"), {}, namespace)
        self.assertEqual(namespace["increment"](41), 42)

    def test_review_request_is_blocked_without_write_permission(self):
        from dw_engine.native_engine import prepare_native_engineering_draft
        result = prepare_native_engineering_draft(
            "Review src/solver.py and explain the bug",
            plan=self.plan, ir=self.ir,
        )
        self.assertEqual(result.status, "blocked")
        self.assertIsNone(result.generated_source)

    def test_unsupported_language_is_not_silently_generated(self):
        from dw_engine.native_engine import prepare_native_engineering_draft
        result = prepare_native_engineering_draft(
            "Implement a JavaScript function in src/solver.js",
            plan=self.plan, ir=self.ir,
        )
        self.assertEqual(result.status, "unsupported")
        self.assertIsNone(result.generated_source)

    def test_plan_cannot_expand_explicit_target_scope(self):
        from dw_engine.native_engine import prepare_native_engineering_draft, EngineeringPlan, PlanStep
        plan = EngineeringPlan(
            "Create helper",
            (PlanStep("synthesize", "Build function",
                      target_paths=("src/other.py",), expected_result="A function"),),
            acceptance_criteria=("Function works",),
        )
        result = prepare_native_engineering_draft(
            "Implement a Python function in src/solver.py",
            plan=plan, ir=self.ir,
        )
        self.assertEqual(result.status, "blocked")
        self.assertIsNone(result.generated_source)
        self.assertIn("outside", result.reason)

    def test_native_pipeline_fails_closed_on_model_override(self):
        from dw_engine.native_engine import prepare_native_engineering_draft, NativeModeError
        with patch.dict(os.environ, {"DW_NATIVE_ALLOW_MODEL": "true"}):
            with self.assertRaises(NativeModeError):
                prepare_native_engineering_draft(
                    "Implement a Python function in src/solver.py",
                    plan=self.plan, ir=self.ir,
                )



class NaturalLanguageToIRTests(unittest.TestCase):
    def test_supported_english_and_indonesian_requests_map_to_typed_ir(self):
        from dw_engine.native_engine import infer_python_ir, synthesize_python_function
        cases = (
            ("add two numbers", "add_numbers", (3, 4), 7),
            ("jumlahkan dua angka", "add_numbers", (5, 8), 13),
            ("check whether an integer is even", "is_even", (12,), True),
            ("buat fungsi untuk menaikkan nilai", "increment", (9,), 10),
            ("calculate the square of a value", "square", (6,), 36),
        )
        for request, expected_name, args, expected in cases:
            with self.subTest(request=request):
                ir = infer_python_ir(request)
                self.assertIsNotNone(ir)
                source = synthesize_python_function(ir)
                namespace = {}
                exec(compile(source, "<dw-native-nl-ir-test>", "exec"), {}, namespace)
                self.assertEqual(ir["name"], expected_name)
                self.assertEqual(namespace[expected_name](*args), expected)

    def test_unsupported_wording_is_rejected_not_guessed(self):
        from dw_engine.native_engine import infer_python_ir
        self.assertIsNone(infer_python_ir("Build a distributed consensus engine with fault tolerance"))

    def test_composed_pipeline_can_derive_ir_without_external_model(self):
        from dw_engine.native_engine import prepare_native_engineering_draft
        plan = EngineeringPlan(
            "Increment a value",
            (PlanStep("synthesize", "Build increment function",
                      target_paths=("src/solver.py",), expected_result="A Python function"),),
            acceptance_criteria=("Input is increased by one",),
        )
        result = prepare_native_engineering_draft(
            "Implement a Python function in src/solver.py that increments a value",
            plan=plan,
        )
        self.assertEqual(result.status, "ready_for_review")
        self.assertIn("def increment", result.generated_source)


    def test_composed_pipeline_builds_bounded_default_plan(self):
        from dw_engine.native_engine import prepare_native_engineering_draft
        result = prepare_native_engineering_draft(
            "Implement a Python function in src/solver.py that increments a value"
        )
        self.assertEqual(result.status, "ready_for_review")
        self.assertEqual(result.plan_order, ("knowledge", "synthesis", "review"))
        self.assertIn("def increment", result.generated_source)


    def test_explicit_function_name_is_preserved_by_ir_inference(self):
        from dw_engine.native_engine import infer_python_ir
        ir = infer_python_ir(
            "Implement a Python function named combine that adds two numbers"
        )
        self.assertEqual(ir["name"], "combine")
