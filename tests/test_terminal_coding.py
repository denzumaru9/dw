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

    def test_prepare_requires_authenticated_terminal_session(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaises(PermissionError):
                prepare_terminal_coding_request(root, {
                    "id": 7, "text": "/code --paths dw_engine/sample.py -- add feature",
                })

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
