import tempfile
import unittest
from pathlib import Path
from dw_engine.contracts import Task
from dw_engine.patches import FilePatch
from dw_engine.runtime import Runtime,RuntimeConfig

MODULE_CONTENT = "def work(): return 1\\n"
MODULE_SHA256 = "3c67a1560703eef02f241bbef6a8d67fed2795cd8ec928d68c481840f7932006"

class RuntimeGraphIntegrationTests(unittest.TestCase):
    def test_discovery_returns_and_journals_graph(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); (root/"module.py").write_text(MODULE_CONTENT)
            runtime=Runtime(RuntimeConfig(root,root/".dw"/"memory.sqlite"))
            result=runtime.discover()
            self.assertIn("graph",result)
            self.assertTrue(any(node["kind"]=="symbol" for node in result["graph"]["nodes"]))
            events=runtime.memory.events(10)
            event=next(item for item in events if item["kind"]=="repository_inventory")
            self.assertGreaterEqual(event["payload"]["graph_nodes"],2)

    def test_execute_request_produces_full_execution_graph(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); (root/"module.py").write_text(MODULE_CONTENT)
            runtime=Runtime(RuntimeConfig(root,root/".dw"/"memory.sqlite"))
            task=Task(id="t1",title="Add helper",allowed_paths=("module.py",))
            patches=[FilePatch(path="module.py",expected_sha256=MODULE_SHA256,content="def helper(): return 42\\n")]
            result=runtime.execute_request("add helper function",[task],{"t1":patches})
            self.assertEqual(result["request"],"add helper function")
            self.assertEqual(result["planned_task_ids"],["t1"])
            self.assertEqual(len(result["execution_nodes"]),1)
            self.assertEqual(result["execution_nodes"][0]["task_id"],"t1")
            self.assertIn("module.py",result["execution_nodes"][0]["changed_paths"])
            self.assertIn("quality",result)
            self.assertTrue(result["quality"]["passed"])
            self.assertTrue(result["evidence"]["quality_passed"])
            events=runtime.memory.events(20)
            graph_event=next(item for item in events if item["kind"]=="execution_graph")
            self.assertEqual(graph_event["payload"]["request"],"add helper function")

    def test_execute_request_handles_task_without_patches(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); (root/"module.py").write_text(MODULE_CONTENT)
            runtime=Runtime(RuntimeConfig(root,root/".dw"/"memory.sqlite"))
            task=Task(id="t1",title="Plan only",allowed_paths=("module.py",))
            result=runtime.execute_request("plan only",[task],{})
            self.assertEqual(result["request"],"plan only")
            self.assertEqual(result["planned_task_ids"],["t1"])
            self.assertEqual(len(result["execution_nodes"]),1)
            self.assertEqual(result["execution_nodes"][0]["task_id"],"t1")
            self.assertEqual(result["execution_nodes"][0]["status"],"skipped")
            self.assertEqual(result["execution_nodes"][0]["changed_paths"],[])
            self.assertTrue(result["quality"]["passed"])
            self.assertTrue(result["evidence"]["quality_passed"])

    def test_execute_request_distinguishes_executed_vs_skipped(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); (root/"module.py").write_text(MODULE_CONTENT)
            runtime=Runtime(RuntimeConfig(root,root/".dw"/"memory.sqlite"))
            task_with=Task(id="t1",title="With patches",allowed_paths=("module.py",))
            task_without=Task(id="t2",title="No patches",allowed_paths=("module.py",))
            patches=[FilePatch(path="module.py",expected_sha256=MODULE_SHA256,content="def helper(): return 42\\n")]
            result=runtime.execute_request("mixed",[task_with,task_without],{"t1":patches})
            nodes={n["task_id"]:n for n in result["execution_nodes"]}
            self.assertEqual(nodes["t1"]["status"],"executed")
            self.assertEqual(nodes["t2"]["status"],"skipped")
            self.assertIn("module.py",nodes["t1"]["changed_paths"])
            self.assertEqual(nodes["t2"]["changed_paths"],[])

if __name__=="__main__": unittest.main()
