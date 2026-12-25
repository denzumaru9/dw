import tempfile, unittest
from pathlib import Path
from dw_engine.architecture_analysis import analyze_python_architecture
class ArchitectureAnalysisTests(unittest.TestCase):
    def test_import_graph_and_topological_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"app").mkdir(); (root/"app"/"__init__.py").write_text("")
            (root/"app"/"domain.py").write_text("VALUE=1")
            (root/"app"/"service.py").write_text("from .domain import VALUE")
            result=analyze_python_architecture(root)
            self.assertEqual(result["module_count"],3); self.assertGreaterEqual(result["edge_count"],1)
            self.assertTrue(result["acyclic"]); self.assertIn("app.service",result["topological_order"])
            self.assertLess(result["topological_order"].index("app.domain"), result["topological_order"].index("app.service"))
    def test_detects_cycles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"a.py").write_text("import b"); (root/"b.py").write_text("import a")
            result=analyze_python_architecture(root)
            self.assertFalse(result["acyclic"]); self.assertEqual(result["cycles"],[["a","b"]])
    def test_detects_layer_violations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"domain.py").write_text("VALUE=1"); (root/"api.py").write_text("import domain")
            result=analyze_python_architecture(root,layers={"api":"delivery","domain":"domain"},allowed_dependencies={"delivery":{"application"}})
            self.assertEqual(len(result["layer_violations"]),1)
    def test_relative_import_from_package_initializer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"pkg").mkdir()
            (root/"pkg"/"__init__.py").write_text("from . import helper")
            (root/"pkg"/"helper.py").write_text("VALUE=1")
            result=analyze_python_architecture(root)
            self.assertIn("pkg.helper", result["fan_in"])
            self.assertGreaterEqual(result["fan_in"]["pkg.helper"], 1)

    def test_parse_errors_are_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"bad.py").write_text("def broken(:")
            self.assertEqual(len(analyze_python_architecture(root)["parse_errors"]),1)
if __name__ == "__main__": unittest.main()
