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
                "def calculate(value):\\n    return value + 1\\n", encoding="utf-8"
            )
            (package / "__init__.py").write_text(
                "from .provider import calculate\\n", encoding="utf-8"
            )
            report = audit_complete_repository(root)
            self.assertIn(
                {"from": "sample", "to": "sample.provider",
                 "basis": "package initializer re-export; runtime call not implied"},
                report["python_internal_import_reference_edges"],
            )
            self.assertFalse(any(
                item["path"] == "sample/__init__.py"
                for item in report["python_unreferenced_internal_imports"]
            ))

    def test_resolves_imported_symbol_references_calls_and_dead_code_candidates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "sample"
            package.mkdir()
            (package / "__init__.py").write_text("", encoding="utf-8")
            (package / "provider.py").write_text(
                "def calculate(value):\\n    return value + 1\\n"
                "def unused(value):\\n    return value - 1\\n"
                "def duplicate(value):\\n    return value * 2\\n",
                encoding="utf-8",
            )
            (package / "duplicate.py").write_text(
                "def duplicate(value):\\n    return value * 2\\n", encoding="utf-8"
            )
            (package / "consumer.py").write_text(
                "from .provider import calculate as run_calculation\\n"
                "def execute():\\n    return run_calculation(4)\\n",
                encoding="utf-8",
            )
            (package / "unused.py").write_text(
                "from .provider import calculate\\nVALUE = 1\\n", encoding="utf-8"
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
            self.assertTrue(any(
                item["module"] == "sample.provider" and item["name"] == "unused"
                for item in report["python_unreferenced_definition_candidates"]
            ))
            duplicate_group = next(
                item for item in report["python_exact_duplicate_definition_groups"]
                if item["name"] == "duplicate"
            )
            self.assertEqual(
                {"sample.provider", "sample.duplicate"},
                {item["module"] for item in duplicate_group["definitions"]},
            )


if __name__ == "__main__":
    unittest.main()
