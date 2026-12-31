"""Focused tests for the explicit Owner Terminal coding route."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from dw_engine.terminal_coding import (
    _parse_command,
    execute_terminal_coding_request,
    is_terminal_coding_command,
    prepare_terminal_coding_request,
)


class TerminalCodingCommandTests(unittest.TestCase):
    def test_explicit_command_requires_exact_paths(self):
        paths, instruction = _parse_command(
            "/code --paths dw_engine/sample.py,tests/test_sample.py -- add a bounded feature"
        )
        self.assertEqual(("dw_engine/sample.py", "tests/test_sample.py"), paths)
        self.assertEqual("add a bounded feature", instruction)

    def test_free_text_and_unsafe_paths_are_not_coding_commands(self):
        self.assertFalse(is_terminal_coding_command("tolong perbaiki file"))
        with self.assertRaises(ValueError):
            _parse_command("/code --paths ../outside.py -- do something")
        with self.assertRaises(ValueError):
            _parse_command("/code --paths dw_engine/runtime.py -- change runtime")
        with self.assertRaises(ValueError):
            _parse_command("/code --paths dw_engine/*.py -- change files")

    def test_owner_allowlist_accepts_exact_files_within_granted_dirs(self):
        from dw_engine.execution import dw_self_modification_paths
        with patch.dict("os.environ", {
            "DW_SELF_MODIFICATION_APPROVAL": "OWNER_APPROVED",
            "DW_SELF_MODIFICATION_PATHS": "dw_engine/terminal_coding.py,tests/test_terminal_coding.py",
        }):
            self.assertEqual(
                frozenset({"dw_engine/terminal_coding.py", "tests/test_terminal_coding.py"}),
                dw_self_modification_paths(),
            )

    def test_owner_allowlist_rejects_exact_protected_or_pattern_paths(self):
        from dw_engine.execution import dw_self_modification_paths
        denied = (
            "dw_engine/execution.py",
            "dw_engine/brain/governance.py",
            ".github/workflows/autonomous-dev.yml",
            "dw_engine/*.py",
            "../outside.py",
            "dw_engine/secrets/token.txt",
        )
        for path in denied:
            with self.subTest(path=path), patch.dict("os.environ", {
                "DW_SELF_MODIFICATION_APPROVAL": "OWNER_APPROVED",
                "DW_SELF_MODIFICATION_PATHS": path,
            }):
                self.assertEqual(frozenset(), dw_self_modification_paths())

    def test_prepare_requires_authenticated_terminal_session(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaises(PermissionError):
                prepare_terminal_coding_request(root, {
                    "id": 7, "text": "/code --paths dw_engine/sample.py -- add feature",
                })


    def test_owner_command_runs_runtime_and_persists_only_validated_pr(self):
        from types import SimpleNamespace
        runtime = Mock()
        runtime.brain.policy.repository_id = "denzumaru9/dw"
        runtime.brain.policy.authorize_owner_task.return_value = (True, "allowed")
        proposal = {
            "summary": "Add bounded feature",
            "changes": [{"path": "dw_engine/sample.py", "content": "VALUE = 2\\n"}],
            "source_sha256": {"dw_engine/sample.py": "a" * 64},
        }
        runtime.brain.invoke.side_effect = [
            SimpleNamespace(success=True, output={"eligible": True}, reason=""),
            SimpleNamespace(success=True, output={"status": "proposal_ready", "proposal": proposal}, reason=""),
        ]
        runtime.execute_request.return_value = {
            "quality": {"passed": True, "changed_paths": ["dw_engine/sample.py"]},
            "evidence": {"completed_tasks": 1},
        }
        runtime.memory.append.return_value = "evidence-hash"
        request = SimpleNamespace(
            target_paths=("dw_engine/sample.py",),
            message_id=72,
            task_text="[DW_TASK_ID=phase-07-task-01] [ROADMAP_PHASE=7] Add bounded feature",
            instruction="Add bounded feature",
        )
        with patch("dw_engine.terminal_coding._persist_changes_as_pr",
                   return_value={"number": 12, "url": "https://github.com/denzumaru9/dw/pull/12", "branch": "dw/terminal/phase7-72", "head_sha": "b" * 40}) as persist:
            result = execute_terminal_coding_request(runtime, Path("."), request, github_token="x" * 40)
        self.assertIn("https://github.com/denzumaru9/dw/pull/12", result)
        runtime.brain.policy.authorize_owner_task.assert_called_once()
        runtime.execute_request.assert_called_once()
        task = runtime.execute_request.call_args.args[1][0]
        self.assertEqual("terminal-72", task.id)
        self.assertEqual(("dw_engine/sample.py",), task.allowed_paths)
        persist.assert_called_once()

    def test_runtime_validation_failure_never_creates_pr(self):
        from types import SimpleNamespace
        runtime = Mock()
        runtime.brain.policy.repository_id = "denzumaru9/dw"
        runtime.brain.policy.authorize_owner_task.return_value = (True, "allowed")
        proposal = {
            "summary": "Add bounded feature",
            "changes": [{"path": "dw_engine/sample.py", "content": "VALUE = 2\\n"}],
            "source_sha256": {"dw_engine/sample.py": "a" * 64},
        }
        runtime.brain.invoke.side_effect = [
            SimpleNamespace(success=True, output={"eligible": True}, reason=""),
            SimpleNamespace(success=True, output={"status": "proposal_ready", "proposal": proposal}, reason=""),
        ]
        runtime.execute_request.return_value = {
            "quality": {"passed": False, "changed_paths": ["dw_engine/sample.py"]},
            "evidence": {"completed_tasks": 0},
        }
        request = SimpleNamespace(
            target_paths=("dw_engine/sample.py",),
            message_id=73,
            task_text="[DW_TASK_ID=phase-07-task-01] [ROADMAP_PHASE=7] Add bounded feature",
            instruction="Add bounded feature",
        )
        with patch("dw_engine.terminal_coding._persist_changes_as_pr") as persist:
            result = execute_terminal_coding_request(runtime, Path("."), request, github_token="x" * 40)
        self.assertIn("tidak dipublikasikan", result)
        persist.assert_not_called()

    def test_owner_policy_denial_stops_before_generation(self):
        runtime = Mock()
        runtime.brain.policy.authorize_owner_task.return_value = (False, "denied")
        request = Mock()
        request.target_paths = ("dw_engine/sample.py",)
        request.message_id = 71
        result = execute_terminal_coding_request(runtime, Path("."), request, github_token="x" * 40)
        self.assertIn("OwnerPolicy", result)
        runtime.brain.invoke.assert_not_called()
        runtime.execute_request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
