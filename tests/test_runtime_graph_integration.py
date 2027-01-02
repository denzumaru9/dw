import tempfile
import unittest
from pathlib import Path

from dw_engine.patches import FilePatch, PatchError, apply_patches, sha256_text
from dw_engine.runtime import Runtime, RuntimeConfig


MODULE_CONTENT = "def work(): return 1\n"


class RuntimeGraphIntegrationTests(unittest.TestCase):
    def test_discovery_returns_and_journals_graph(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "module.py").write_text(MODULE_CONTENT, encoding="utf-8")
            runtime = Runtime(RuntimeConfig(root, root / ".dw" / "memory.sqlite"))

            result = runtime.discover()

            self.assertIn("graph", result)
            self.assertTrue(any(node["kind"] == "symbol" for node in result["graph"]["nodes"]))
            events = runtime.memory.events(10)
            event = next(item for item in events if item["kind"] == "repository_inventory")
            self.assertGreaterEqual(event["payload"]["graph_nodes"], 2)

    def test_file_patch_applies_only_with_matching_sha256_precondition(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "module.py"
            target.write_text(MODULE_CONTENT, encoding="utf-8")
            replacement = "def helper(): return 42\n"

            changed = apply_patches(
                root,
                [FilePatch(
                    path="module.py",
                    expected_sha256=sha256_text(MODULE_CONTENT),
                    content=replacement,
                )],
            )

            self.assertEqual(changed, ["module.py"])
            self.assertEqual(target.read_text(encoding="utf-8"), replacement)

    def test_execute_request_composes_execution_quality_and_journal_evidence(self):
        import subprocess
        from dw_engine.contracts import Task

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / "module.py").write_text(MODULE_CONTENT, encoding="utf-8")
            tests_dir = root / "tests"
            tests_dir.mkdir()
            baseline_test = "def test_work():\n    assert True\n"
            (tests_dir / "test_module.py").write_text(baseline_test, encoding="utf-8")
            runtime = Runtime(RuntimeConfig(root, root / ".dw" / "memory.sqlite"))
            replacement = "def work(): return 2\n"
            replacement_test = (
                "from module import work\n\n"
                "def test_work():\n"
                "    assert work() == 2\n"
            )
            task = Task(
                id="task-1",
                title="Update module and regression test",
                allowed_paths=("module.py", "tests/test_module.py"),
            )

            result = runtime.execute_request(
                "Update work and its regression test",
                [task],
                {
                    task.id: [
                        FilePatch(
                            path="module.py",
                            expected_sha256=sha256_text(MODULE_CONTENT),
                            content=replacement,
                        ),
                        FilePatch(
                            path="tests/test_module.py",
                            expected_sha256=sha256_text(baseline_test),
                            content=replacement_test,
                        ),
                    ]
                },
            )

            self.assertEqual(result["planned_task_ids"], ["task-1"])
            self.assertEqual(result["execution_nodes"][0]["status"], "executed")
            self.assertEqual(
                result["execution_nodes"][0]["changed_paths"],
                ["module.py", "tests/test_module.py"],
            )
            self.assertTrue(result["quality"]["passed"])
            self.assertEqual(
                result["evidence"],
                {
                    "total_changed_paths": 2,
                    "brain_invocations": 1,
                    "brain_successful_observations": 1,
                    "quality_passed": True,
                    "completed_tasks": 1,
                    "failed_tasks": 0,
                    "deferred_tasks": 0,
                },
            )
            self.assertEqual(
                result["brain_observations"],
                [{
                    "task_id": "task-1",
                    "handler_success": True,
                    "observed_ledger_status": "completed",
                    "authoritative_ledger_status": "completed",
                    "matches_authoritative_ledger": True,
                }],
            )
            event = next(
                item for item in runtime.memory.events(100)
                if item["kind"] == "execution_graph"
            )
            self.assertEqual(event["payload"]["evidence"], result["evidence"])
            self.assertEqual(
                event["payload"]["brain_observations"],
                result["brain_observations"],
            )

            ledger_record = runtime.task_ledger.get("task-1")
            self.assertEqual(ledger_record["status"], "completed")
            self.assertEqual(ledger_record["attempts"], 1)
            self.assertEqual(
                ledger_record["evidence_ref"],
                result["execution_nodes"][0]["evidence_ref"],
            )

            # UnifiedBrain must observe the same authoritative TaskLedger record.
            brain_record = runtime.brain.invoke(
                "task_lifecycle", "get_task", task_id="task-1"
            )
            self.assertTrue(brain_record.success, brain_record.reason)
            self.assertEqual(brain_record.output["status"], "completed")
            history_check = runtime.brain.invoke(
                "engineering_memory", "verify_history"
            )
            self.assertTrue(history_check.success, history_check.reason)
            self.assertGreater(history_check.output, 0)

            # A duplicate request must reuse the terminal ledger result, not replay patches.
            repeated = runtime.execute_request(
                "Update work and its regression test",
                [task],
                {
                    task.id: [
                        FilePatch(
                            path="module.py",
                            expected_sha256=sha256_text(MODULE_CONTENT),
                            content=replacement,
                        ),
                        FilePatch(
                            path="tests/test_module.py",
                            expected_sha256=sha256_text(baseline_test),
                            content=replacement_test,
                        ),
                    ]
                },
            )
            self.assertEqual(repeated["execution_nodes"][0]["status"], "already_completed")
            self.assertEqual(runtime.task_ledger.get("task-1")["attempts"], 1)

    def test_execute_request_records_explicit_no_change_result(self):
        from dw_engine.contracts import Task

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = Runtime(RuntimeConfig(root, root / ".dw" / "memory.sqlite"))
            task = Task(id="task-noop", title="No-op task")

            result = runtime.execute_request(
                "Inspect without changing files",
                [task],
                {},
            )

            self.assertEqual(result["execution_nodes"][0]["status"], "skipped")
            self.assertEqual(result["quality"]["status"], "no_changes")
            self.assertEqual(
                result["evidence"],
                {
                    "total_changed_paths": 0,
                    "brain_invocations": 1,
                    "brain_successful_observations": 1,
                    "quality_passed": True,
                    "completed_tasks": 0,
                    "failed_tasks": 0,
                    "deferred_tasks": 0,
                },
            )
            self.assertEqual(
                result["brain_observations"][0]["observed_ledger_status"],
                "cancelled",
            )
            self.assertEqual(runtime.task_ledger.get("task-noop")["status"], "cancelled")


    def test_execute_request_blocks_failed_patch_in_task_ledger(self):
        import subprocess
        from dw_engine.contracts import Task

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / "module.py").write_text(MODULE_CONTENT, encoding="utf-8")
            runtime = Runtime(RuntimeConfig(root, root / ".dw" / "memory.sqlite"))
            task = Task(
                id="task-stale",
                title="Reject stale patch",
                allowed_paths=("module.py",),
            )

            result = runtime.execute_request(
                "Reject stale patch",
                [task],
                {
                    task.id: [
                        FilePatch(
                            path="module.py",
                            expected_sha256="0" * 64,
                            content="def work(): return 2\\n",
                        )
                    ]
                },
            )

            self.assertEqual(result["execution_nodes"][0]["status"], "failed")
            record = runtime.task_ledger.get(task.id)
            self.assertEqual(record["status"], "blocked")
            self.assertEqual(record["attempts"], 1)
            self.assertEqual(record["last_error_kind"], "execution_error")
            self.assertTrue(
                any(event["kind"] == "recovery_decision" for event in runtime.memory.events(100))
            )
            self.assertEqual((root / "module.py").read_text(encoding="utf-8"), MODULE_CONTENT)

    def test_execute_request_cannot_bypass_brain_self_modification_policy(self):
        import os
        import subprocess
        from unittest.mock import patch
        from dw_engine.contracts import Task

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / "module.py").write_text(MODULE_CONTENT, encoding="utf-8")
            runtime = Runtime(RuntimeConfig(root, root / ".dw" / "memory.sqlite"))
            task = Task(
                id="task-policy",
                title="Owner policy must authorize self-edit",
                allowed_paths=("dw_engine/*",),
            )
            patch_payload = FilePatch(
                path="dw_engine/runtime.py",
                expected_sha256="0" * 64,
                content="updated\\n",
            )

            with patch.dict(os.environ, {
                "DW_SELF_MODIFICATION_APPROVAL": "",
                "DW_SELF_MODIFICATION_PATHS": "dw_engine/*",
            }):
                with patch("dw_engine.runtime.is_dw_repository", return_value=True), patch(
                    "dw_engine.runtime.dw_self_modification_paths",
                    return_value=frozenset({"dw_engine/*"}),
                ), patch.object(runtime, "execute") as execute:
                    result = runtime.execute_request(
                        "Owner policy must authorize self-edit",
                        [task],
                        {task.id: [patch_payload]},
                        self_modification_authorized=True,
                    )

            execute.assert_not_called()
            self.assertEqual(result["execution_nodes"][0]["status"], "failed")
            self.assertEqual(runtime.task_ledger.get(task.id)["status"], "blocked")
            self.assertEqual(
                result["execution_nodes"][0]["error_kind"],
                "PermissionError",
            )

    def test_file_patch_rejects_stale_sha256_without_mutating_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "module.py"
            target.write_text(MODULE_CONTENT, encoding="utf-8")

            with self.assertRaisesRegex(PatchError, "Stale patch precondition"):
                apply_patches(
                    root,
                    [FilePatch(
                        path="module.py",
                        expected_sha256="0" * 64,
                        content="def helper(): return 42\n",
                    )],
                )

            self.assertEqual(target.read_text(encoding="utf-8"), MODULE_CONTENT)


if __name__ == "__main__":
    unittest.main()
