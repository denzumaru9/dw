"""Tests for source-resolved Python module consumers in the repository audit."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dw_engine.repository_audit import audit_complete_repository


class RepositoryAuditCallerTests(unittest.TestCase):

    def test_resolves_relative_imports_from_package_initializer(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "sample"
            package.mkdir()
            (package / "provider.py").write_text(
                "def calculate(value):\n    return value + 1\n", encoding="utf-8"
            )
            (package / "__init__.py").write_text(
                "from .provider import calculate\n", encoding="utf-8"
            )
            report = audit_complete_repository(root)
            self.assertIn(
                {"from": "sample", "to": "sample.provider",
                 "basis": "resolved imported alias has AST load references; runtime execution not proven"},
                report["python_internal_import_reference_edges"],
            )
            self.assertFalse(any(
                item["path"] == "sample/__init__.py"
                for item in report["python_unreferenced_internal_imports"]
            ))

    def test_resolves_imported_symbol_references_and_calls(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "sample"
            package.mkdir()
            (package / "__init__.py").write_text("", encoding="utf-8")
            (package / "provider.py").write_text(
                "def calculate(value):\n    return value + 1\n", encoding="utf-8"
            )
            (package / "consumer.py").write_text(
                "from .provider import calculate as run_calculation\n"
                "def execute():\n    return run_calculation(4)\n",
                encoding="utf-8",
            )
            (package / "unused.py").write_text(
                "from .provider import calculate\nVALUE = 1\n", encoding="utf-8"
            )

            report = audit_complete_repository(root)

            self.assertIn(
                {"from": "sample.consumer", "to": "sample.provider",
                 "basis": "resolved imported alias appears in an AST call expression; runtime execution not proven"},
                report["python_internal_import_call_edges"],
            )
            self.assertIn(
                {"from": "sample.consumer", "to": "sample.provider",
                 "basis": "resolved imported alias has AST load references; runtime execution not proven"},
                report["python_internal_import_reference_edges"],
            )
            self.assertTrue(any(
                item["path"] == "sample/unused.py" and item["local_name"] == "calculate"
                for item in report["python_unreferenced_internal_imports"]
            ))


if __name__ == "__main__":
    unittest.main()
