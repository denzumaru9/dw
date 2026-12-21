import tempfile
import unittest
from pathlib import Path
from dw_engine.runtime import Runtime,RuntimeConfig

class RuntimeGraphIntegrationTests(unittest.TestCase):
    def test_discovery_returns_and_journals_graph(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); (root/"module.py").write_text("def work(): return 1\n")
            runtime=Runtime(RuntimeConfig(root,root/".dw"/"memory.sqlite"))
            result=runtime.discover()
            self.assertIn("graph",result)
            self.assertTrue(any(node["kind"]=="symbol" for node in result["graph"]["nodes"]))
            events=runtime.memory.events(10)
            event=next(item for item in events if item["kind"]=="repository_inventory")
            self.assertGreaterEqual(event["payload"]["graph_nodes"],2)

if __name__=="__main__": unittest.main()
