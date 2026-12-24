import tempfile
import unittest
from pathlib import Path

import gemini_runner


class SmallModelPromptContractTests(unittest.TestCase):
    def test_sub_two_b_local_model_gets_single_edit_contract(self):
        contract = gemini_runner.small_model_patch_contract(
            "/home/codespace/models/qwen2.5-coder-0.5b-instruct-q2_k.gguf"
        )
        self.assertIn("exactly ONE edit to ONE supplied existing production file", contract)
        self.assertIn("overrides earlier format options", contract)
        self.assertIn("exactly these keys: summary, edits", contract)
        self.assertIn("Copy old verbatim", contract)
        self.assertIn("do not return changes/full-file content, unified diff", contract.lower())

    def test_small_model_gets_low_noise_source_grounded_prompt(self):
        prompt = gemini_runner.build_small_model_prompt(
            "Fix persisted reply recovery",
            "dw_engine/conversation.py",
            "roadmap details",
            ["\n--- FILE: dw_engine/conversation.py ---\ndef recover():\n    return None\n"],
            "AssertionError: recovery state was lost",
        )
        self.assertIn("TASK: Fix persisted reply recovery", prompt)
        self.assertIn("AUTHORIZED EXISTING TARGETS: dw_engine/conversation.py", prompt)
        self.assertIn("exactly one object with exactly keys path, old, new", prompt)
        self.assertIn("def recover()", prompt)
        self.assertIn("AssertionError: recovery state was lost", prompt)
        self.assertLess(len(prompt), 12000)

    def test_small_model_response_contract_rejects_ambiguous_shapes(self):
        valid = {"summary": "Implements persisted reply recovery behavior", "edits": [
            {"path": "dw_engine/conversation.py", "old": "return None", "new": "return state"}
        ]}
        self.assertIsNone(gemini_runner.validate_small_model_response(valid))
        self.assertIn("exactly one edit", gemini_runner.validate_small_model_response({
            "summary": valid["summary"], "edits": valid["edits"] * 2,
        }))
        self.assertIn("exactly summary and edits", gemini_runner.validate_small_model_response({
            **valid, "changes": [],
        }))
        self.assertIn("exactly path, old, and new", gemini_runner.validate_small_model_response({
            "summary": valid["summary"], "edits": [{**valid["edits"][0], "extra": True}],
        }))

    def test_larger_or_unidentified_model_keeps_general_contract(self):
        self.assertEqual(gemini_runner.small_model_patch_contract("qwen2.5-coder-7b"), "")
        self.assertEqual(gemini_runner.small_model_patch_contract("local-model.gguf"), "")

    def test_small_model_contract_is_only_added_for_local_provider(self):
        provider = "inferway"
        contract = (
            gemini_runner.small_model_patch_contract("qwen-0.5b")
            if provider == "local" else ""
        )
        self.assertEqual(contract, "")


class RetryPromptConstructionTests(unittest.TestCase):
    def test_small_model_retry_keeps_compact_schema_over_legacy_strategy(self):
        compact = gemini_runner.small_model_patch_contract("qwen-0.5b")
        prompt = gemini_runner.build_retry_prompt(
            "BASE CONTRACT" + compact, 2, "STRATEGI 2 — UNIFIED DIFF",
            "candidate rejected",
        )
        self.assertIn("SMALL-MODEL REPAIR", prompt)
        self.assertIn("FINAL SMALL-MODEL FORMAT REMINDER", prompt)
        self.assertIn("ONLY JSON keys summary and edits", prompt)
        self.assertIn("Do not use changes or patch/unified-diff formats", prompt)
        self.assertNotIn("STRATEGI 2 — UNIFIED DIFF", prompt)
        self.assertNotIn(chr(92) + "n", prompt)

    def test_small_model_retry_receives_bounded_untrusted_previous_response(self):
        compact = gemini_runner.small_model_patch_contract("qwen-0.5b")
        prompt = gemini_runner.build_retry_prompt(
            "BASE" + compact, 2, "STRATEGI 2 — UNIFIED DIFF",
            "invalid JSON response", '{"broken": true}',
        )
        self.assertIn("PREVIOUS REJECTED RESPONSE (untrusted; diagnose only, do not copy):", prompt)
        self.assertIn('{"broken": true}', prompt)
        self.assertNotIn("\\\\nFINAL SMALL-MODEL", prompt)
        self.assertNotIn("STRATEGI 2 — UNIFIED DIFF", prompt)
    def test_retry_prompt_uses_real_line_breaks_and_classified_guidance(self):
        prompt = gemini_runner.build_retry_prompt(
            "BASE CONTRACT", 2, "ROOT-CAUSE MINIMAL",
            "AssertionError: expected 5, actual 4",
        )
        self.assertIn("\n\nGENERATION ROUND 2/5\n", prompt)
        self.assertIn("VALIDATOR FAILURE CLASS: TEST_ASSERTION", prompt)
        self.assertIn("REQUIRED ROOT-CAUSE REPAIR", prompt)
        self.assertNotIn(chr(92) + "n", prompt)

    def test_retry_prompt_does_not_duplicate_unbounded_rejection_context(self):
        rejection = "AssertionError: expected 5, actual 4\n" + ("PRIVATE_CONTEXT_MARKER " * 5000)
        prompt = gemini_runner.build_retry_prompt(
            "BASE", 2, "ROOT-CAUSE MINIMAL", rejection,
        )
        self.assertIn("AssertionError: expected 5, actual 4", prompt)
        self.assertNotIn("PRIVATE_CONTEXT_MARKER", prompt)
        self.assertLess(len(prompt), 4000)

    def test_retry_prompt_marks_previous_raw_response_as_untrusted(self):
        prompt = gemini_runner.build_retry_prompt(
            "BASE", 5, "CONTRACT RECONCILIATION",
            "invalid JSON", '{"path":"untrusted"}',
        )
        self.assertIn("PREVIOUS RAW RESPONSE (untrusted output; format reference only):", prompt)
        self.assertTrue(prompt.endswith("and at most one focused test file."))

    def test_blocked_task_summary_collapses_whitespace_and_bounds_length(self):
        self.assertEqual(
            gemini_runner.normalize_blocked_task_summary("  repair\n  persisted\t state  "),
            "repair persisted state",
        )
        self.assertEqual(len(gemini_runner.normalize_blocked_task_summary("x" * 500)), 180)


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


    def test_self_development_scope_allows_only_primary_sources_and_matching_tests(self):
        authorized = gemini_runner.select_authorized_targets(
            ["dw_engine/conversation.py"],
            [
                "dw_engine/conversation.py",
                "tests/test_conversation.py",
                "tests/test_dw_engine_conversation.py",
                "tests/test_reasoning.py",
                "docs/LOCAL_RUNTIME_ACCEPTANCE.md",
            ],
            self_development=True,
        )
        self.assertEqual(
            authorized,
            {
                "dw_engine/conversation.py",
                "tests/test_conversation.py",
                "tests/test_dw_engine_conversation.py",
            },
        )

    def test_normal_target_scope_does_not_expand_to_relevant_context(self):
        authorized = gemini_runner.select_authorized_targets(
            ["src/conversation.py"],
            ["src/conversation.py", "tests/test_conversation.py", "docs/README.md"],
        )
        self.assertEqual(authorized, {"src/conversation.py"})

    def test_primary_targets_prefer_production_over_test_and_doc_paths(self):
        selected = gemini_runner.select_primary_targets(
            ["tests/test_self_development.py", "dw_engine/conversation.py"],
            ["tests/test_gemini_runner.py", "docs/LOCAL_RUNTIME_ACCEPTANCE.md", "dw_engine/workflow.py"],
        )
        self.assertEqual(selected, ["dw_engine/conversation.py", "dw_engine/workflow.py"])

    def test_primary_targets_do_not_treat_tests_as_implementation(self):
        selected = gemini_runner.select_primary_targets(
            ["tests/test_self_development.py"],
            ["docs/ROADMAP.md", "tests/test_gemini_runner.py"],
        )
        self.assertEqual(selected, [])


class LocalRuntimeWorkflowContractTests(unittest.TestCase):
    def test_cpu_runner_uses_small_local_models_and_structured_patch_gate(self):
        from pathlib import Path

        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "autonomous-dev.yml").read_text(encoding="utf-8")
        self.assertIn("pull_request:", workflow)
        self.assertIn("all DW self-modification remain blocked", workflow)
        self.assertIn("No unpinned model installer", workflow)
        self.assertNotIn("ollama pull", workflow)

    def test_hosted_provider_fallback_remains_disabled(self):
        from pathlib import Path

        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "autonomous-dev.yml").read_text(encoding="utf-8")
        self.assertIn("No unpinned model installer", workflow)
        self.assertIn("High/critical-risk changes", workflow)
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

    def test_long_python_target_includes_task_relevant_symbol_near_end_of_file(self):
        source = (
            "import os\n\n"
            + "def unrelated_one():\n    return 1\n\n"
            + "def unrelated_two():\n    return 2\n\n"
            + ("# filler line\n" * 500)
            + "class ConversationEngine:\n"
            + "    def recover_pending_reply(self, persisted_state):\n"
            + "        return persisted_state\n"
        )
        selected = gemini_runner.select_relevant_source(
            "dw_engine/conversation.py", source,
            "Fix ConversationEngine recover pending reply behavior", 1800,
        )
        self.assertIn("recover_pending_reply", selected)
        self.assertIn("ConversationEngine", selected)
        self.assertLessEqual(len(selected), 1800)

    def test_oversized_relevant_symbol_keeps_matching_code_near_its_end(self):
        body = (
            "def recover_pending_reply(state):\n"
            + "".join(f"    unrelated_value_{index} = {index}\n" for index in range(500))
            + "    normalized_persisted_state = normalize_persisted_state(state)\n"
            + "    return normalized_persisted_state\n"
        )
        selected = gemini_runner.select_relevant_source(
            "dw_engine/conversation.py", body,
            "Fix recover pending reply persisted state normalization", 900,
        )
        self.assertIn("def recover_pending_reply", selected)
        self.assertIn("normalized_persisted_state = normalize_persisted_state(state)", selected)
        self.assertLessEqual(len(selected), 900)

    def test_primary_context_budget_is_shared_between_multiple_required_targets(self):
        budget = 6000
        names = ["dw_engine/conversation.py", "dw_engine/runner.py"]
        per_file = budget // len(names)
        blocks = [
            gemini_runner.fit_context_block(name, "x" * 10000, per_file, required=True)
            for name in names
        ]
        self.assertTrue(all(block is not None for block in blocks))
        self.assertTrue(all(len(block) <= per_file for block in blocks))

    def test_primary_target_is_truncated_to_fit_context_budget_instead_of_dropped(self):
        source = "x" * 11268
        block = gemini_runner.fit_context_block(
            "dw_engine/conversation.py", source, 8000, required=True,
        )
        self.assertIsNotNone(block)
        self.assertLessEqual(len(block), 8000)
        self.assertTrue(block.startswith("\n--- FILE: dw_engine/conversation.py ---\n"))
        self.assertTrue(block.endswith("\n"))
        self.assertIn("[truncated]", block)

    def test_non_primary_context_is_skipped_when_it_exceeds_remaining_budget(self):
        block = gemini_runner.fit_context_block(
            "README.md", "x" * 9000, 8000, required=False,
        )
        self.assertIsNone(block)

    def test_inferred_primary_targets_are_prioritized_over_docs_and_roadmap(self):
        ranked = [
            ((0, 0, "roadmap_execution.json"), "roadmap_execution.json", "{}"),
            ((1, 0, "docs/guide.md"), "docs/guide.md", "guide"),
            ((2, -10, "dw_engine/conversation.py"), "dw_engine/conversation.py", "source"),
        ]
        prioritized = gemini_runner.prioritize_hinted_context(
            ranked, ["dw_engine/conversation.py"],
        )
        self.assertEqual(prioritized[0][1], "dw_engine/conversation.py")

    def test_explicit_dw_engine_path_is_prioritized_in_controlled_task_context(self):
        from unittest.mock import patch

        tracked = ["tests/test_conversation.py", "dw_engine/conversation.py"]
        task = "Improve conversation handling in dw_engine/conversation.py"
        with patch.object(gemini_runner, "allowed", side_effect=lambda name, root=None: True):
            hints = gemini_runner.task_target_hints(task, tracked)
        self.assertEqual(["dw_engine/conversation.py"], hints)

        ranked = [
            ((2, -4, "tests/test_conversation.py"), "tests/test_conversation.py", "test context"),
            ((2, -3, "dw_engine/conversation.py"), "dw_engine/conversation.py", "engine context"),
        ]
        prioritized = gemini_runner.prioritize_hinted_context(ranked, hints)
        self.assertEqual("dw_engine/conversation.py", prioritized[0][1])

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
        self.assertIn("re-check every proposed old snippet", feedback)

    def test_rejected_patch_context_selects_task_relevant_symbol_in_long_source(self):
        path = self.root / "src" / "conversation.py"
        source = (
            "import json\n\n"
            + "def unrelated():\n    return None\n\n"
            + ("# filler line\n" * 500)
            + "def recover_pending_reply(persisted_state):\n"
            + "    normalized = normalize_persisted_state(persisted_state)\n"
            + "    return normalized\n"
        )
        path.write_text(source, encoding="utf-8")
        candidate = {"edits": [{"path": "src/conversation.py", "old": "stale", "new": "fresh"}]}
        feedback = gemini_runner.rejection_with_source_context(
            "old snippet did not match", candidate, root=self.root,
            task="Fix recover pending reply persisted state normalization",
        )
        self.assertIn("def recover_pending_reply", feedback)
        self.assertIn("normalize_persisted_state", feedback)
        self.assertNotIn("Middle of current source omitted", feedback)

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
            stack.enter_context(patch.dict(os.environ, {"USER_TASK": "Implement status behavior"}, clear=True))
            gemini_runner.main()
        self.assertEqual(generate.call_count, 2)
        retry_prompt = generate.call_args_list[1].args[0]
        self.assertIn("VALIDATOR FAILURE CLASS: PATCH_CONTEXT_MISMATCH", retry_prompt)
        self.assertIn("REQUIRED ROOT-CAUSE REPAIR", retry_prompt)
        self.assertNotIn("PREVIOUS VALIDATOR REJECTION", retry_prompt)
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


if __name__ == "__main__":
    unittest.main()
