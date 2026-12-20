import tempfile
import unittest
from pathlib import Path

import gemini_runner


class LocalInferenceBudgetTests(unittest.TestCase):
    def test_bounded_env_int_uses_default_and_clamps_values(self):
        from unittest.mock import patch

        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(gemini_runner.bounded_env_int("ENCEP_TEST_BUDGET", 6000, 1000, 12000), 6000)
        with patch.dict("os.environ", {"ENCEP_TEST_BUDGET": "not-a-number"}, clear=True):
            self.assertEqual(gemini_runner.bounded_env_int("ENCEP_TEST_BUDGET", 6000, 1000, 12000), 6000)
        with patch.dict("os.environ", {"ENCEP_TEST_BUDGET": "999999"}, clear=True):
            self.assertEqual(gemini_runner.bounded_env_int("ENCEP_TEST_BUDGET", 6000, 1000, 12000), 12000)
        with patch.dict("os.environ", {"ENCEP_TEST_BUDGET": "10"}, clear=True):
            self.assertEqual(gemini_runner.bounded_env_int("ENCEP_TEST_BUDGET", 6000, 1000, 12000), 1000)


class LocalRuntimeWorkflowContractTests(unittest.TestCase):
    def test_cpu_runner_uses_small_local_models_and_structured_patch_gate(self):
        from pathlib import Path

        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "autonomous-dev.yml").read_text(encoding="utf-8")
        self.assertIn('ENCEP_EXTERNAL_AI_ENABLED: "false"', workflow)
        self.assertIn('coder_model="qwen2.5-coder:1.5b"', workflow)
        self.assertIn('reviewer_model="qwen2.5:1.5b"', workflow)
        self.assertIn("Local structured patch qualification: PASS", workflow)
        self.assertIn('ENCEP_LOCAL_CONTEXT_CHARS=12000', workflow)
        self.assertNotIn('coder_model="qwen2.5-coder:3b"', workflow)

    def test_hosted_provider_fallback_remains_disabled(self):
        from pathlib import Path

        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "autonomous-dev.yml").read_text(encoding="utf-8")
        self.assertIn('ENCEP_EXTERNAL_AI_ENABLED: "false"', workflow)
        self.assertIn("no cloud fallback is allowed", workflow.lower())


class StructuredPatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "apps" / "sample.py"
        self.source.parent.mkdir(parents=True)
        self.source.write_text("def status():\n    return 'old'\n", encoding="utf-8")
        self.tracked = ["apps/sample.py"]

    def tearDown(self):
        self.temp.cleanup()

    def test_exact_edit_is_normalized_to_complete_file(self):
        result = gemini_runner.apply_edit_operations(
            [{"path": "apps/sample.py", "old": "return 'old'", "new": "return 'ready'"}],
            self.tracked,
            root=self.root,
        )
        self.assertEqual(len(result), 1)
        self.assertIn("return 'ready'", result[0]["content"])
        self.assertTrue(gemini_runner.has_real_changes(result, self.tracked, root=self.root))

    def test_phase_three_identity_task_uses_existing_auth_source_anchors(self):
        tracked = [
            "apps/orchestrator/src/auth/owner-identity-store.ts",
            "apps/orchestrator/src/auth/owner-lifecycle-authorizer.ts",
            "apps/orchestrator/src/auth/owner-identity-store.integration.test.ts",
            "apps/orchestrator/src/ecep/engineering-lifecycle.ts",
        ]
        task = "[DW_TASK_ID=phase-03-task-01] Define Creator identity and account lifecycle"
        self.assertEqual(tracked[:3], gemini_runner.task_target_hints(task, tracked))

    def test_phase_three_oauth_task_uses_owner_auth_handler_and_regression_test_anchors(self):
        tracked = [
            "apps/orchestrator/src/auth/owner-auth-http.ts",
            "apps/orchestrator/src/auth/owner-auth-http.test.ts",
            "apps/android/app/src/main/java/com/encep/app/CoreIntelligenceAnalyzer.java",
        ]
        task = "[DW_TASK_ID=phase-03-task-02] [ROADMAP_PHASE=3] Implementasikan GitHub OAuth dengan PKCE dan validasi callback/state."
        self.assertEqual(tracked[:2], gemini_runner.task_target_hints(task, tracked))

    def test_hinted_task_sources_precede_higher_scoring_unrelated_files(self):
        unrelated = ((0, -99, "apps/android/CoreIntelligenceAnalyzer.java"), "apps/android/CoreIntelligenceAnalyzer.java", "android source")
        oauth_source = ((2, -4, "apps/orchestrator/src/auth/owner-auth-http.ts"), "apps/orchestrator/src/auth/owner-auth-http.ts", "OAuth handler")
        oauth_test = ((2, -2, "apps/orchestrator/src/auth/owner-auth-http.test.ts"), "apps/orchestrator/src/auth/owner-auth-http.test.ts", "OAuth tests")
        ordered = gemini_runner.prioritize_hinted_context(
            [unrelated, oauth_source, oauth_test],
            ["apps/orchestrator/src/auth/owner-auth-http.ts", "apps/orchestrator/src/auth/owner-auth-http.test.ts"],
        )
        self.assertEqual([oauth_source, oauth_test, unrelated], ordered)

    def test_phase_three_oauth_task_fails_fast_without_real_handler_and_test(self):
        tracked = [
            "apps/orchestrator/src/auth/owner-identity-store.ts",
            "apps/orchestrator/src/auth/owner-identity-store.integration.test.ts",
        ]
        task = "[DW_TASK_ID=phase-03-task-02] [ROADMAP_PHASE=3] Implement GitHub OAuth PKCE callback/state"
        blocker = gemini_runner.task_target_blocker(task, tracked)
        self.assertIn("TASK_TARGET_BLOCKED", blocker)
        self.assertIn("GitHub OAuth/PKCE production handler", blocker)
        self.assertIn("OAuth callback/state regression test", blocker)

    def test_phase_three_oauth_task_accepts_only_existing_handler_and_test_targets(self):
        tracked = [
            "apps/orchestrator/src/auth/github-oauth.ts",
            "apps/orchestrator/src/auth/github-oauth.test.ts",
        ]
        task = "[DW_TASK_ID=phase-03-task-02] Implement GitHub OAuth PKCE callback/state"
        self.assertIsNone(gemini_runner.task_target_blocker(task, tracked))

    def test_phase_three_oauth_task_accepts_consolidated_owner_auth_http_targets(self):
        tracked = [
            "apps/orchestrator/src/auth/owner-auth-http.ts",
            "apps/orchestrator/src/auth/owner-auth-http.test.ts",
        ]
        task = "[DW_TASK_ID=phase-03-task-02] Implement GitHub OAuth PKCE callback/state"
        self.assertIsNone(gemini_runner.task_target_blocker(task, tracked))

    def test_unknown_task_has_no_forced_target_anchors(self):
        self.assertEqual([], gemini_runner.task_target_hints(
            "[DW_TASK_ID=phase-03-task-99] unrelated task", self.tracked
        ))

    def test_rejected_patch_retry_includes_exact_current_source(self):
        candidate = {
            "edits": [{"path": "apps/sample.py", "old": "missing snippet", "new": "replacement"}]
        }
        feedback = gemini_runner.rejection_with_source_context(
            "edit 1 old snippet occurs 0 times in apps/sample.py", candidate, root=self.root
        )
        self.assertIn("EXACT CURRENT SOURCE AFTER PATCH REJECTION", feedback)
        self.assertIn("def status():", feedback)
        self.assertIn("return 'old'", feedback)
        self.assertIn("re-check every proposed old snippet", feedback)

    def test_rejects_non_unique_old_snippet(self):
        self.source.write_text("same\nsame\n", encoding="utf-8")
        result = gemini_runner.apply_edit_operations(
            [{"path": "apps/sample.py", "old": "same", "new": "changed"}],
            self.tracked,
            root=self.root,
        )
        self.assertIsNone(result)

    def test_rejects_untracked_and_out_of_scope_paths(self):
        for path in ("apps/other.py", "docs/notes.py", "../outside.py"):
            result = gemini_runner.apply_edit_operations(
                [{"path": path, "old": "old", "new": "new"}],
                self.tracked,
                root=self.root,
            )
            self.assertIsNone(result)

    def test_multiple_edits_apply_sequentially_to_one_file(self):
        result = gemini_runner.apply_edit_operations(
            [
                {"path": "apps/sample.py", "old": "def status():", "new": "def current_status():"},
                {"path": "apps/sample.py", "old": "return 'old'", "new": "return 'ready'"},
            ],
            self.tracked,
            root=self.root,
        )
        self.assertEqual(len(result), 1)
        self.assertIn("def current_status():", result[0]["content"])
        self.assertIn("return 'ready'", result[0]["content"])

    def test_legacy_full_file_response_remains_supported(self):
        candidate = {"changes": [{"path": "apps/sample.py", "content": "def status():\n    return 'new'\n"}]}
        result = gemini_runner.normalize_candidate(candidate, self.tracked, root=self.root)
        self.assertEqual(result, candidate["changes"])

    def test_test_only_changes_do_not_satisfy_production_change_gate(self):
        test_path = self.root / "apps" / "sample_test.py"
        test_path.write_text("assert True\n", encoding="utf-8")
        changes = [{"path": "apps/sample_test.py", "content": "assert False\n"}]
        self.assertFalse(gemini_runner.has_real_changes(changes, self.tracked + ["apps/sample_test.py"], root=self.root))


    def test_rejects_symlink_target(self):
        outside = self.root / "outside.py"
        outside.write_text("return 'old'\n", encoding="utf-8")
        link = self.root / "apps" / "linked.py"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are unavailable on this platform")
        result = gemini_runner.apply_edit_operations(
            [{"path": "apps/linked.py", "old": "old", "new": "new"}],
            self.tracked + ["apps/linked.py"],
            root=self.root,
        )
        self.assertIsNone(result)

    def test_rejects_symlinked_parent_directory_outside_repository(self):
        import shutil

        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside)
        external_file = outside / "sample.py"
        external_file.write_text("return 'old'\n", encoding="utf-8")
        linked_dir = self.root / "apps" / "linked_dir"
        linked_dir.symlink_to(outside, target_is_directory=True)

        result = gemini_runner.apply_edit_operations(
            [{"path": "apps/linked_dir/sample.py", "old": "old", "new": "new"}],
            self.tracked + ["apps/linked_dir/sample.py"],
            root=self.root,
        )
        self.assertIsNone(result)

    def test_main_retries_with_validator_feedback_and_different_strategy(self):
        import json
        import os
        from contextlib import ExitStack
        from unittest.mock import patch

        class Memory:
            def to_prompt(self, max_chars=12000):
                return "No prior memory."

        newline = chr(10)
        self.source.write_text("def status():" + newline + "    return 1" + newline, encoding="utf-8")
        self.tracked += ["ROADMAP.txt", "roadmap_execution.json"]
        (self.root / "ROADMAP.txt").write_text("Roadmap context", encoding="utf-8")
        (self.root / "roadmap_execution.json").write_text("{}", encoding="utf-8")
        rejected = {
            "summary": "A valid-length summary for a rejected no-op patch.",
            "edits": [{"path": "apps/sample.py", "old": "return 1", "new": "return 1"}],
        }
        accepted = {
            "summary": "Updates the status behavior to return the ready state.",
            "edits": [{"path": "apps/sample.py", "old": "return 1", "new": "return 2"}],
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
            stack.enter_context(patch.dict(os.environ, {"USER_TASK": "Implement status behavior"}, clear=True))
            gemini_runner.main()
        self.assertEqual(generate.call_count, 2)
        retry_prompt = generate.call_args_list[1].args[0]
        self.assertIn("PREVIOUS VALIDATOR REJECTION", retry_prompt)
        self.assertIn("GENERATION ROUND 2/3", retry_prompt)
        self.assertIn("UNIFIED DIFF", retry_prompt)
        self.assertIn("return 2", self.source.read_text(encoding="utf-8"))
        record.assert_called_once()

    def test_invalid_summary_is_rejected_before_any_file_is_written(self):
        import json
        import os
        from contextlib import ExitStack
        from unittest.mock import patch

        class Memory:
            def to_prompt(self, max_chars=12000):
                return "No prior memory."

        newline = chr(10)
        original = "def status():" + newline + "    return 1" + newline
        self.source.write_text(original, encoding="utf-8")
        self.tracked += ["ROADMAP.txt", "roadmap_execution.json"]
        (self.root / "ROADMAP.txt").write_text("Roadmap context", encoding="utf-8")
        (self.root / "roadmap_execution.json").write_text("{}", encoding="utf-8")
        candidate = {
            "summary": "too short",
            "edits": [{"path": "apps/sample.py", "old": "return 1", "new": "return 2"}],
        }
        with ExitStack() as stack:
            stack.enter_context(patch.object(gemini_runner, "ROOT", self.root))
            stack.enter_context(patch.object(gemini_runner, "git", return_value=chr(0).join(self.tracked)))
            stack.enter_context(patch.object(gemini_runner, "load_memory", return_value=Memory()))
            stack.enter_context(patch.object(gemini_runner, "generate_text", return_value=(json.dumps(candidate), "local", "coder-a")))
            stack.enter_context(patch.dict(os.environ, {"USER_TASK": "Implement status behavior"}, clear=True))
            with self.assertRaises(SystemExit):
                gemini_runner.main()
        self.assertEqual(self.source.read_text(encoding="utf-8"), original)

    def test_inspect_candidate_reports_exact_match_count(self):
        self.source.write_text("same\nsame\n", encoding="utf-8")
        candidate = {
            "summary": "Changes the sample status behavior to a new result.",
            "edits": [{"path": "apps/sample.py", "old": "same", "new": "changed"}],
        }
        changes, reason = gemini_runner.inspect_candidate(candidate, self.tracked, root=self.root)
        self.assertIsNone(changes)
        self.assertIn("occurs 2 times", reason)

    def test_inspect_candidate_fills_missing_summary_for_valid_patch(self):
        candidate = {
            "summary": "",
            "edits": [{"path": "apps/sample.py", "old": "return 'old'", "new": "return 'new'"}],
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
        source = root / "apps" / "sample.py"
        source.parent.mkdir()
        source.write_text("def status():\n    return 'old'\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "tests@example.invalid"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
        subprocess.run(["git", "add", "apps/sample.py"], cwd=root, check=True)
        subprocess.run(["git", "commit", "-qm", "baseline"], cwd=root, check=True)
        patch = (
            "diff --git a/apps/sample.py b/apps/sample.py\n"
            "index 1234567..89abcde 100644\n"
            "--- a/apps/sample.py\n"
            "+++ b/apps/sample.py\n"
            "@@ -1,2 +1,2 @@\n"
            " def status():\n"
            "-    return 'old'\n"
            "+    return 'new'\n"
        )
        result, error = gemini_runner.normalize_unified_diff(
            {"file": "apps/sample.py", "patch": patch},
            ["apps/sample.py"],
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
            "changes": [{"path": "apps/sample.py", "content": "def status():\n    return 'ready'\n"}]
        }
        changes, error = gemini_runner.inspect_candidate(
            candidate, self.tracked, root=self.root, task="Implement status behavior",
            allowed_targets={"apps/sample.py"},
        )
        self.assertIsNone(error)
        self.assertTrue(candidate["summary"])
        rejected, reason = gemini_runner.inspect_candidate(
            {"summary": "Changes status behavior in a focused source implementation.",
             "changes": [{"path": "apps/sample.py", "content": "def status():\n    return 'ready'\n"}]},
            self.tracked, root=self.root, task="Implement status behavior",
            allowed_targets={"apps/another.py"},
        )
        self.assertIsNone(rejected)
        self.assertIn("not relevant", reason)


if __name__ == "__main__":
    unittest.main()
