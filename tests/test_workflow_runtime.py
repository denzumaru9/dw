import tempfile,unittest
from pathlib import Path
from dw_engine.workflow import preflight
class WorkflowRuntimeTests(unittest.TestCase):
    def test_preflight_reports_graph_and_memory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/"x.py").write_text("def f(): return 1\n")
            result=preflight(root,root/".dw"/"memory.sqlite")
            self.assertEqual(result["status"],"ready")
            self.assertGreaterEqual(result["graph_nodes"],2)
            self.assertEqual(result["memory_events"],1)
if __name__=="__main__": unittest.main()
