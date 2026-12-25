"""Acceptance tests for DW self-model introspection and bounded native coding."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dw_engine.native_engine import SynthesisError, synthesize_python_function
from dw_engine.runtime import Runtime, RuntimeConfig


class DWSelfModelAcceptanceTests(unittest.TestCase):
    def test_self_model_distinguishes_dw_from_encep_and_reports_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            state = Path(directory) / "state"
            state.mkdir(mode=0o700)
            runtime = Runtime(RuntimeConfig(root, state / "memory.sqlite3"))
            report = runtime.describe_self()

        self.assertEqual(report["identity"]["id"], "dw")
        self.assertEqual(report["identity"]["full_name"], "Deterministic Worker")
        self.assertEqual(report["identity"]["parent_system"], "ENCEP")
        self.assertIn("DW", report["identity"]["relationship"]["boundary"])
        self.assertIn("encep", report["identity"]["relationship"])
        self.assertIn("self_awareness", {item["name"] for item in runtime.brain.capabilities})
        self.assertTrue(report["capabilities"]["dw_native"])
        self.assertTrue(report["capabilities"]["model_assisted"])
        self.assertTrue(any("not evidence" in item for item in report["known_limits"]))
        self.assertIn("not a claim", report["awareness_statement"].lower())

    def test_brain_exposes_self_description_as_read_only_introspection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            state = Path(directory) / "state"
            state.mkdir(mode=0o700)
            runtime = Runtime(RuntimeConfig(root, state / "memory.sqlite3"))
            result = runtime.brain.invoke("self_awareness", "describe_self")

        self.assertTrue(result.success, result.reason)
        self.assertEqual(result.output["identity"]["id"], "dw")


class DWNativeCodingAcceptanceTests(unittest.TestCase):
    def execute_function(self, ir, name):
        source = synthesize_python_function(ir)
        namespace = {}
        exec(compile(source, "<dw-native-coding-test>", "exec"), {"__builtins__": {"sum": sum, "len": len}}, namespace)
        return source, namespace[name]

    def test_generates_and_executes_arithmetic_function_from_typed_ir(self):
        ir = {
            "name": "add_numbers",
            "args": ["left", "right"],
            "body": [{"return": {"binop": {
                "op": "add",
                "left": {"name": "left"},
                "right": {"name": "right"},
            }}}],
        }
        source, function = self.execute_function(ir, "add_numbers")
        self.assertIn("def add_numbers", source)
        self.assertEqual(function(17, 25), 42)

    def test_generates_and_executes_collection_function_from_typed_ir(self):
        ir = {
            "name": "total_values",
            "args": ["values"],
            "body": [{"return": {"call": {
                "function": "sum",
                "args": [{"name": "values"}],
            }}}],
        }
        source, function = self.execute_function(ir, "total_values")
        self.assertIn("sum(values)", source)
        self.assertEqual(function([2, 3, 5]), 10)

    def test_generates_conditional_function_and_validates_behavior(self):
        ir = {
            "name": "absolute_value",
            "args": ["value"],
            "body": [{"if": {
                "test": {"compare": {
                    "op": "lt", "left": {"name": "value"}, "right": {"const": 0}
                }},
                "body": [{"return": {"binop": {
                    "op": "sub", "left": {"const": 0}, "right": {"name": "value"}
                }}}],
                "else": [{"return": {"name": "value"}}],
            }}],
        }
        source, function = self.execute_function(ir, "absolute_value")
        self.assertIn("if value < 0", source)
        self.assertEqual(function(-9), 9)
        self.assertEqual(function(6), 6)

    def test_rejects_unapproved_calls_and_invalid_identifiers(self):
        with self.assertRaises(SynthesisError):
            synthesize_python_function({
                "name": "unsafe", "args": [],
                "body": [{"return": {"call": {
                    "function": "__import__", "args": [{"const": "os"}]
                }}}],
            })
        with self.assertRaises(SynthesisError):
            synthesize_python_function({
                "name": "bad_name", "args": ["__class__"],
                "body": [{"return": {"name": "__class__"}}],
            })


if __name__ == "__main__":
    unittest.main()
