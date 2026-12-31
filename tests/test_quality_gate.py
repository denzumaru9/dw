import tempfile
import unittest
from pathlib import Path

from dw_engine.quality import run_quality_gate


class DuplicateDefinitionQualityTests(unittest.TestCase):
    def test_duplicate_class_methods_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/"runtime.py").write_text(
                "class Runtime:\n"
                "    def plan(self): return []\n"
                "    def plan(self): return []\n",
                encoding="utf-8",
            )
            result=run_quality_gate(root,["runtime.py"],require_tests_for_source=False)
        self.assertFalse(result["passed"])
        finding=next(item for item in result["findings"] if item["rule"]=="duplicate-definition")
        self.assertIn("Runtime.plan",finding["detail"])

    def test_unique_methods_pass_duplicate_definition_check(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/"runtime.py").write_text(
                "class Runtime:\n"
                "    def plan(self): return []\n"
                "    def execute(self): return []\n",
                encoding="utf-8",
            )
            result=run_quality_gate(root,["runtime.py"],require_tests_for_source=False)
        self.assertFalse(any(item["rule"]=="duplicate-definition" for item in result["findings"]))


if __name__=="__main__":
    unittest.main()
