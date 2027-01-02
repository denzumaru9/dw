import tempfile
import unittest
from pathlib import Path

import gemini_runner


class LocalInferenceBudgetTests(unittest.TestCase):
    def test_bounded_env_int_uses_default_and_clamps_values(self):
        from unittest.mock import patch

        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(gemini_runner.bounded_env_int("DW_TEST_BUDGET", 6000, 1000, 12000), 6000)
        with patch.dict("os.environ", {"DW_TEST_BUDGET": "not-a-number"}, clear=True):
            self.assertEqual(gemini_runner.bounded_env_int("DW_TEST_BUDGET", 6000, 1000, 12000), 6000)
        with patch.dict("os.environ", {"DW_TEST_BUDGET": "999999"}, clear=True):
            self.assertEqual(gemini_runner.bounded_env_int("DW_TEST_BUDGET", 6000, 1000, 12000), 12000)
        with patch.dict("os.environ", {"DW_TEST_BUDGET": "10"}, clear=True):
            self.assertEqual(gemini_runner.bounded_env_int("DW_TEST_BUDGET", 6000, 1000, 12000), 1000)


class LocalRuntimeWorkflowContractTests(unittest.TestCase):
    def test_cpu_runner_uses_small_local_models_and_structured_patch_gate(self):
        from pathlib import Path

        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "autonomous-dev.yml").read_text(encoding="utf-8")
        self.assertIn("pull_request:", workflow)
        self.assertIn("DW Engine Validation", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("no schedule or hosted autonomous-generation job", workflow)
        self.assertIn("Codespaces loopback model", workflow)
        self.assertNotIn("schedule:", workflow)
        self.assertNotIn("ollama pull", workflow)

    def test_hosted_provider_fallback_remains_disabled(self):
        from pathlib import Path

        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "autonomous-dev.yml").read_text(encoding="utf-8")
        self.assertIn("permissions:", workflow)
        self.assertIn("contents: read", workflow)
        self.assertIn("no schedule or hosted autonomous-generation job", workflow)
        self.assertNotIn("autonomous:", workflow)
        self.assertNotIn("GEMINI_API_KEY", workflow)

class StructuredPatchTests(unittest.TestCase):
    def test_rejects_symlinked_parent_inside_repository(self):
        private = self.root / "private"
        private.mkdir()
        (private / "secret.py").write_text("return 'old'\n", encoding="utf-8")
        linked = self.root / "src" / "linked_internal"
        try:
            linked.symlink_to(private, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are unavailable on this platform")
        result = gemini_runner.apply_edit_operations(
            [{"path": "src/linked_internal/secret.py", "old": "old", "new": "new"}],
            self.tracked + ["src/linked_internal/secret.py"], root=self.root,
        )
        self.assertIsNone(result)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "src" / "sample.py"
        self.source.parent.mkdir(parents=True)
        self.source.write_text("def status():\n    return 'old'\n", encoding="utf-8")
        self.tracked = ["src/sample.py"]

    def tearDown(self):
        self.temp.cleanup()

    def test_exact_edit_is_normalized_to_complete_file(self):
        result = gemini_runner.apply_edit_operations(
            [{"path": "src/sample.py", "old": "return 'old'", "new": "return 'ready'"}],
            self.tracked,
            root=self.root,
        )
        self.assertEqual(len(result), 1)
        self.assertIn("return 'ready'", result[0]["content"])
        self.assertTrue(gemini_runner.has_real_changes(result, self.tracked, root=self.root))

    def test_no_application_specific_task_target_blockers_remain(self):
        task = "[DW_TASK_ID=phase-03-task-02] A generic DW task"
        self.assertIsNone(gemini_runner.task_target_blocker(task, self.tracked))

    def test_unknown_task_has_no_forced_target_anchors(self):
        self.assertEqual([], gemini_runner.task_target_hints(
            "[DW_TASK_ID=phase-03-task-99] unrelated task", self.tracked
        ))

    def test_rejected_patch_retry_includes_exact_current_source(self):
        candidate = {
            "edits": [{"path": "src/sample.py", "old": "missing snippet", "new": "replacement"}]
        }
        feedback = gemini_runner.rejection_with_source_context(
            "edit 1 old snippet occurs 0 times in src/sample.py", candidate, root=self.root
        )
        self.assertIn("EXACT CURRENT SOURCE AFTER PATCH REJECTION", feedback)
        self.assertIn("def status():", feedback)
        self.assertIn("return 'old'", feedback)
        self.assertIn("Exact current source for the rejected candidate is included below as reference for diagnosis", feedback)
        self.assertIn("The source context does not change the validator rejection above", feedback)

    def test_rejects_non_unique_old_snippet(self):
        self.source.write_text("same\nsame\n", encoding="utf-8")
        result = gemini_runner.apply_edit_operations(
            [{"path": "src/sample.py", "old": "same", "new": "changed"}],
            self.tracked,
            root=self.root,
        )
        self.assertIsNone(result)

    def test_rejects_untracked_and_out_of_scope_paths(self):
        for path in ("src/other.py", "docs/notes.py", "../outside.py"):
            result = gemini_runner.apply_edit_operations(
                [{"path": path, "old": "old", "new": "new"}],
                self.tracked,
                root=self.root,
            )
            self.assertIsNone(result)

    def test_multiple_edits_apply_sequentially_to_one_file(self):
        result = gemini_runner.apply_edit_operations(
            [
                {"path": "src/sample.py", "old": "def status():", "new": "def current_status():"},
                {"path": "src/sample.py", "old": "return 'old'", "new": "return 'ready'"},
            ],
            self.tracked,
            root=self.root,
        )
        self.assertEqual(len(result), 1)
        self.assertIn("def current_status():", result[0]["content"])
        self.assertIn("return 'ready'", result[0]["content"])

    def test_legacy_full_file_response_remains_supported(self):
        candidate = {"changes": [{"path": "src/sample.py", "content": "def status():\n    return 'new'\n"}]}
        result = gemini_runner.normalize_candidate(candidate, self.tracked, root=self.root)
        self.assertEqual(result, candidate["changes"])

    def test_test_only_changes_do_not_satisfy_production_change_gate(self):
        test_path = self.root / "src" / "sample_test.py"
        test_path.write_text("assert True\n", encoding="utf-8")
        changes = [{"path": "src/sample_test.py", "content": "assert False\n"}]
        self.assertFalse(gemini_runner.has_real_changes(changes, self.tracked + ["src/sample_test.py"], root=self.root))


    def test_rejects_symlink_target(self):
        outside = self.root / "outside.py"
        outside.write_text("return 'old'\n", encoding="utf-8")
        link = self.root / "src" / "linked.py"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are unavailable on this platform")
        result = gemini_runner.apply_edit_operations(
            [{"path": "src/linked.py", "old": "old", "new": "new"}],
            self.tracked + ["src/linked.py"],
            root=self.root,
        )
        self.assertIsNone(result)

    def test_rejects_symlinked_parent_directory_outside_repository(self):
        import shutil

        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside)
        external_file = outside / "sample.py"
        external_file.write_text("return 'old'\n", encoding="utf-8")
        linked_dir = self.root / "src" / "linked_dir"
        linked_dir.symlink_to(outside, target_is_directory=True)

        result = gemini_runner.apply_edit_operations(
            [{"path": "src/linked_dir/sample.py", "old": "old", "new": "new"}],
            self.tracked + ["src/linked_dir/sample.py"],
            root=self.root,
        )
        self.assertIsNone(result)

    def test_main_retries_with_validator_feedback_and_different_strategy(self):
        import json
        import os
        import subprocess
        from contextlib import ExitStack
        from unittest.mock import patch

        class Memory:
            def to_prompt(self, max_chars=12000):
                return "No prior memory."

        newline = chr(10)
        self.source.write_text("def status():" + newline + "    return 1" + newline, encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.email", "test@example.invalid"], check=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.name", "Test"], check=True)
        subprocess.run(["git", "-C", str(self.root), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-qm", "fixture"], check=True)
        self.tracked += ["ROADMAP.txt", "roadmap_execution.json"]
        (self.root / "ROADMAP.txt").write_text("Roadmap context", encoding="utf-8")
        (self.root / "roadmap_execution.json").write_text("{}", encoding="utf-8")
        rejected = {
            "summary": "A valid-length summary for a rejected no-op patch.",
            "edits": [{"path": "src/sample.py", "old": "return 1", "new": "return 1"}],
        }
        accepted = {
            "summary": "Updates the status behavior to return the ready state.",
            "edits": [{"path": "src/sample.py", "old": "return 1", "new": "return 2"}],
        }
        with ExitStack() as stack:
            stack.enter_context(patch.object(gemini_runner, "ROOT", self.root))
            stack.enter_context(patch.object(gemini_runner, "git", return_value=chr(0).join(self.tracked)))
            stack.enter_context(patch.object(gemini_runner, "load_memory", return_value=Memory()))
            record = stack.enter_context(patch.object(gemini_runner, "record_run"))
            generate = stack.enter_context(patch.object(gemini_runner, "generate_text", side_effect=[
                (json.dumps(rejected), "local", "coder-a"),
                (json.dumps(accepted), "local", "coder-a"),
            ]))
            knowledge = stack.enter_context(patch.object(
                gemini_runner, "retrieve_technical_knowledge", return_value="DEBUGGING_CONTEXT_MARKER"
            ))
            stack.enter_context(patch.dict(os.environ, {"USER_TASK": "Implement status behavior"}, clear=True))
            gemini_runner.main()
        self.assertEqual(generate.call_count, 2)
        self.assertEqual(knowledge.call_count, 2)
        self.assertIn("debugging", knowledge.call_args_list[1].args[0].lower())
        retry_prompt = generate.call_args_list[1].args[0]
        self.assertIn("DEBUGGING_CONTEXT_MARKER", retry_prompt)
        self.assertIn("PREVIOUS VALIDATOR REJECTION", retry_prompt)
        self.assertIn("GENERATION ROUND 2/5", retry_prompt)
        self.assertIn("UNIFIED DIFF", retry_prompt)
        self.assertIn("return 2", self.source.read_text(encoding="utf-8"))
        record.assert_called_once()

    def test_short_summary_is_normalized_before_patch_acceptance(self):
        candidate = {
            "summary": "too short",
            "edits": [{"path": "src/sample.py", "old": "return 'old'", "new": "return 'new'"}],
        }
        changes, reason = gemini_runner.inspect_candidate(
            candidate, self.tracked, root=self.root, task="Implement status behavior"
        )
        self.assertIsNone(reason)
        self.assertIsNotNone(changes)
        self.assertGreaterEqual(len(candidate["summary"]), 20)
        self.assertLessEqual(len(candidate["summary"]), 300)
        self.assertIn("return 'new'", changes[0]["content"])

    def test_inspect_candidate_reports_exact_match_count(self):
        self.source.write_text("same\nsame\n", encoding="utf-8")
        candidate = {
            "summary": "Changes the sample status behavior to a new result.",
            "edits": [{"path": "src/sample.py", "old": "same", "new": "changed"}],
        }
        changes, reason = gemini_runner.inspect_candidate(candidate, self.tracked, root=self.root)
        self.assertIsNone(changes)
        self.assertIn("occurs 2 times", reason)

    def test_inspect_candidate_fills_missing_summary_for_valid_patch(self):
        candidate = {
            "summary": "",
            "edits": [{"path": "src/sample.py", "old": "return 'old'", "new": "return 'new'"}],
        }
        changes, reason = gemini_runner.inspect_candidate(candidate, self.tracked, root=self.root)
        self.assertIsNone(reason)
        self.assertIsNotNone(changes)
        self.assertGreaterEqual(len(candidate["summary"]), 20)
        self.assertLessEqual(len(candidate["summary"]), 300)

    def test_raw_response_preview_masks_common_credentials_and_is_bounded(self):
        preview = gemini_runner.safe_response_preview(
            '{"api_key":"sk-abcdefghijklmnopqrstuvwxyz123456","ok":true}', limit=120
        )
        self.assertNotIn("sk-abcdefghijklmnopqrstuvwxyz123456", preview)
        self.assertTrue("[REDACTED]" in preview or "[REDACTED_CREDENTIAL]" in preview)
        self.assertLessEqual(len(preview), 120)



    def test_unified_diff_is_normalized_in_isolated_index_without_touching_worktree(self):
        import subprocess

        root = Path(self.temp.name) / "git-repo"
        root.mkdir()
        source = root / "src" / "sample.py"
        source.parent.mkdir()
        source.write_text("def status():\n    return 'old'\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "tests@example.invalid"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
        subprocess.run(["git", "add", "src/sample.py"], cwd=root, check=True)
        subprocess.run(["git", "commit", "-qm", "baseline"], cwd=root, check=True)
        patch = (
            "diff --git a/src/sample.py b/src/sample.py\n"
            "index 1234567..89abcde 100644\n"
            "--- a/src/sample.py\n"
            "+++ b/src/sample.py\n"
            "@@ -1,2 +1,2 @@\n"
            " def status():\n"
            "-    return 'old'\n"
            "+    return 'new'\n"
        )
        result, error = gemini_runner.normalize_unified_diff(
            {"file": "src/sample.py", "patch": patch},
            ["src/sample.py"],
            root=root,
        )
        self.assertIsNone(error)
        self.assertIn("return 'new'", result[0]["content"])
        self.assertIn("return 'old'", source.read_text(encoding="utf-8"))

    def test_unified_diff_rejects_out_of_scope_path(self):
        patch = (
            "diff --git a/../outside.py b/../outside.py\n"
            "--- a/../outside.py\n"
            "+++ b/../outside.py\n"
            "@@ -1 +1 @@\n-old\n+new\n"
        )
        result, error = gemini_runner.normalize_unified_diff(
            {"patch": patch}, self.tracked, root=self.root
        )
        self.assertIsNone(result)
        self.assertIn("in-scope", error)

    def test_missing_summary_is_filled_and_task_target_is_enforced(self):
        candidate = {
            "changes": [{"path": "src/sample.py", "content": "def status():\n    return 'ready'\n"}]
        }
        changes, error = gemini_runner.inspect_candidate(
            candidate, self.tracked, root=self.root, task="Implement status behavior",
            allowed_targets={"src/sample.py"},
        )
        self.assertIsNone(error)
        self.assertTrue(candidate["summary"])
        rejected, reason = gemini_runner.inspect_candidate(
            {"summary": "Changes status behavior in a focused source implementation.",
             "changes": [{"path": "src/sample.py", "content": "def status():\n    return 'ready'\n"}]},
            self.tracked, root=self.root, task="Implement status behavior",
            allowed_targets={"src/another.py"},
        )
        self.assertIsNone(rejected)
        self.assertIn("not relevant", reason)



class ConversationCodingSeparationTests(unittest.TestCase):
    def test_explanation_request_is_conversation_not_coding(self):
        self.assertEqual(
            gemini_runner.classify_task_intent("Jelaskan cara kerja fungsi ini"),
            {"intent": "conversation", "reason": "explanation_or_review_without_write_request"},
        )

    def test_review_request_does_not_authorize_file_writes(self):
        result = gemini_runner.classify_task_intent("Review kode ini dan cari bug")
        self.assertEqual(result["intent"], "conversation")

    def test_explicit_implementation_request_is_coding(self):
        self.assertEqual(
            gemini_runner.classify_task_intent("Buat fungsi Python untuk menghitung faktorial")["intent"],
            "code",
        )

    def test_target_without_write_instruction_is_ambiguous(self):
        self.assertEqual(
            gemini_runner.classify_task_intent("src/sample.py")["intent"],
            "ambiguous",
        )

    def test_rejects_instruction_text_masquerading_as_python(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "src" / "sample.py"
            source.parent.mkdir()
            source.write_text("def calculate():\n    raise NotImplementedError\n", encoding="utf-8")
            result = gemini_runner.validate_generated_source(
                [{"path": "src/sample.py", "content": "Requirements: implement calculate now"}],
                "Implement calculate",
                root=root,
            )
            self.assertIn("not executable source", result)

    def test_rejects_missing_required_function_and_self_import(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "src" / "sample.py"
            source.parent.mkdir()
            source.write_text("def calculate():\n    raise NotImplementedError\n", encoding="utf-8")
            missing = gemini_runner.validate_generated_source(
                [{"path": "src/sample.py", "content": "import math\n"}],
                "Implement calculate",
                root=root,
            )
            self.assertIn("removed existing public function calculate", missing)
            self_import = gemini_runner.validate_generated_source(
                [{"path": "src/sample.py", "content": "from sample import calculate\n"}],
                "Implement calculate",
                root=root,
            )
            self.assertIn("imports itself", self_import)

    def test_rejects_placeholder_and_accepts_real_function_body(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "src" / "sample.py"
            source.parent.mkdir()
            source.write_text("def calculate():\n    raise NotImplementedError\n", encoding="utf-8")
            placeholder = gemini_runner.validate_generated_source(
                [{"path": "src/sample.py", "content": "def calculate():\n    pass\n"}],
                "Implement calculate",
                root=root,
            )
            self.assertIn("remains a placeholder", placeholder)
            valid = gemini_runner.validate_generated_source(
                [{"path": "src/sample.py", "content": "def calculate():\n    return 42\n"}],
                "Implement calculate",
                root=root,
            )
            self.assertIsNone(valid)


    def test_bounded_source_excerpt_preserves_head_and_tail(self):
        source="\n".join(f"line-{index:04d}" for index in range(400))
        excerpt=gemini_runner.bounded_source_excerpt(source,1200)
        self.assertIn("line-0000",excerpt)
        self.assertIn("Middle of current source omitted",excerpt)
        self.assertIn("line-0399",excerpt)
        self.assertLess(len(excerpt),1300)

    def test_execution_risk_ignores_negative_guardrails_but_preserves_sensitive_scope(self):
        safe_task = "\n".join([
            "[DW_TASK_ID=phase-07-task-01] [ROADMAP_PHASE=7]",
            "Implement code changes for this bounded roadmap work item.",
            "Assigned bounded work item: integrate the runtime request-response graph.",
            "Do not edit authentication, security, authorization, privilege, secrets, cryptography, CI, deployment, or production files.",
        ])
        self.assertEqual(
            "normal",
            gemini_runner.classify_execution_risk(
                safe_task, ["dw_engine/runtime.py"], self_modification_mode=True
            ),
        )
        high_task = safe_task.replace(
            "integrate the runtime request-response graph",
            "change authentication policy",
        )
        self.assertEqual(
            "high",
            gemini_runner.classify_execution_risk(
                high_task, ["dw_engine/runtime.py"], self_modification_mode=True
            ),
        )
        critical_task = safe_task.replace(
            "integrate the runtime request-response graph",
            "rotate API credentials",
        )
        self.assertEqual(
            "critical",
            gemini_runner.classify_execution_risk(
                critical_task, ["dw_engine/runtime.py"], self_modification_mode=True
            ),
        )
        self.assertEqual(
            "high",
            gemini_runner.classify_execution_risk(
                safe_task, ["dw_engine/security_policy.py"], self_modification_mode=True
            ),
        )

    def test_phase_seven_support_context_is_read_only_and_separate_from_patch_targets(self):
        from unittest.mock import patch
        tracked={
            "dw_engine/runtime.py",
            "tests/test_runtime_graph_integration.py",
            "dw_engine/contracts.py",
            "dw_engine/planning.py",
            "dw_engine/execution.py",
            "dw_engine/quality.py",
        }
        with patch("gemini_runner.allowed",side_effect=lambda name: name in tracked):
            targets=gemini_runner.task_target_hints("[DW_TASK_ID=phase-07-task-01] implement runtime graph",tracked)
            context=gemini_runner.task_context_hints("[DW_TASK_ID=phase-07-task-01] implement runtime graph",tracked)
        self.assertEqual(["dw_engine/runtime.py","tests/test_runtime_graph_integration.py"],targets)
        self.assertEqual([
            "dw_engine/contracts.py","dw_engine/planning.py",
            "dw_engine/execution.py","dw_engine/quality.py",
        ],context)
        self.assertFalse(set(targets)&set(context))

    def test_phase_seven_task_hints_limit_primary_targets_to_official_runtime_scope(self):
        from unittest.mock import patch
        tracked={
            "dw_engine/runtime.py",
            "dw_engine/integration.py",
            "dw_engine/health.py",
            "tests/test_runtime_graph_integration.py",
            "dw_engine/domain_knowledge.py",
            "docs/OPERATIONS_RUNBOOK.md",
        }
        expected=[
            "dw_engine/runtime.py",
            "tests/test_runtime_graph_integration.py",
        ]
        with patch("gemini_runner.allowed",side_effect=lambda name: name in tracked):
            self.assertEqual(
                expected,
                gemini_runner.task_target_hints("[DW_TASK_ID=phase-07-task-01] implement runtime integration",tracked),
            )

    def test_phase_seven_task_02_targets_runtime_graph_and_read_only_contracts(self):
        from unittest.mock import patch
        tracked={
            "dw_engine/runtime.py",
            "tests/test_runtime_graph_integration.py",
            "dw_engine/contracts.py",
            "dw_engine/planning.py",
            "dw_engine/execution.py",
            "dw_engine/quality.py",
            "dw_engine/brain/controller.py",
            "dw_engine/domain_knowledge.py",
        }
        expected_targets=["dw_engine/runtime.py","tests/test_runtime_graph_integration.py"]
        expected_context=[
            "dw_engine/contracts.py","dw_engine/planning.py",
            "dw_engine/execution.py","dw_engine/quality.py",
        ]
        with patch("gemini_runner.allowed",side_effect=lambda name: name in tracked):
            task="[DW_TASK_ID=phase-07-task-02] [ROADMAP_PHASE=7] integrate Runtime and Brain; do not edit auth/authz"
            self.assertEqual(expected_targets,gemini_runner.task_target_hints(task,tracked))
            self.assertEqual(expected_context,gemini_runner.task_context_hints(task,tracked))
        self.assertFalse(set(expected_targets)&set(expected_context))
        self.assertEqual(
            "normal",
            gemini_runner.classify_execution_risk(
                task+"\\nAssigned bounded work item: one Runtime execution graph with real Brain handler evidence.",
                expected_targets,
                self_modification_mode=True,
            ),
        )


class PhaseSevenSourceExcerptTests(unittest.TestCase):
    def test_phase7_exact_source_excerpt_stays_within_budget_and_keeps_live_runtime_methods(self):
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        runtime_source = (root / "dw_engine" / "runtime.py").read_text(encoding="utf-8")
        tests_source = (root / "tests" / "test_runtime_graph_integration.py").read_text(encoding="utf-8")
        runtime_excerpt = gemini_runner.phase7_exact_source_excerpt(
            "dw_engine/runtime.py", runtime_source
        )
        tests_excerpt = gemini_runner.phase7_exact_source_excerpt(
            "tests/test_runtime_graph_integration.py", tests_source
        )

        self.assertIn("def execute_request(", runtime_excerpt)
        self.assertIn("def task_ledger(", runtime_excerpt)
        self.assertIn("def recover(", runtime_excerpt)
        self.assertNotIn("def health_report(", runtime_excerpt)
        self.assertIn(
            "def test_execute_request_composes_execution_quality_and_journal_evidence(",
            tests_excerpt,
        )
        self.assertIn(
            "def test_execute_request_cannot_bypass_brain_self_modification_policy(",
            tests_excerpt,
        )
        total = (
            len("\n--- EXACT CURRENT TASK SOURCE EXCERPT: dw_engine/runtime.py ---\n")
            + len(runtime_excerpt)
            + len("\n--- EXACT CURRENT TASK SOURCE EXCERPT: tests/test_runtime_graph_integration.py ---\n")
            + len(tests_excerpt)
            + 2
        )
        self.assertLessEqual(total, 24000)

    def test_phase7_exact_source_excerpt_rejects_missing_runtime_composition_methods(self):
        source = "class Runtime:\n    def plan(self):\n        return []\n"
        with self.assertRaisesRegex(ValueError, "missing required methods"):
            gemini_runner.phase7_exact_source_excerpt("dw_engine/runtime.py", source)

if __name__ == "__main__":
    unittest.main()
