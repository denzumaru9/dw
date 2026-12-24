import tempfile,unittest
from pathlib import Path
from dw_engine.workflow import preflight,dispatch
class WorkflowRuntimeTests(unittest.TestCase):
    def test_preflight_reports_graph_and_memory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/"x.py").write_text("def f(): return 1\n")
            memory=Path(d).parent/(Path(d).name+"-memory.sqlite")
            result=preflight(root,memory)
            self.assertEqual(result["status"],"ready")
            self.assertEqual(result["identity_id"],"dw")
            self.assertGreaterEqual(result["graph_nodes"],2)
            self.assertEqual(result["memory_events"],4)
            self.assertEqual(result["brain_status"],"ready")
            self.assertIn("unresolved_tasks",result["brain_state"])
    def test_dispatch_records_intentionally_empty_roadmap(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"ROADMAP.txt").write_text("")
            (root/"roadmap_execution.json").write_text('{"schema":1,"roadmap_status":"reset_empty"}')
            (root/"engineering-memory.json").write_text('{"schema":1,"records":[],"accepted_phases":[],"blocked_task_ids":[]}')
            (root/"roadmap_evidence.json").write_text('{"schema":1,"verified_existing_tasks":[]}')
            state=Path(d).parent/(Path(d).name+"-state")
            state.mkdir(mode=0o700)
            memory=state/"memory.sqlite"
            result=dispatch(root,memory)
            self.assertEqual([], result["recovered_interrupted_tasks"])
            self.assertEqual(result["status"],"roadmap_uninitialized")
            from dw_engine.memory import EngineeringMemory
            events=EngineeringMemory(memory).events(10)
            self.assertTrue(any(event["kind"]=="workflow_task_dispatch" for event in events))
            self.assertTrue(any(event["kind"]=="dw_development_milestone" for event in events))
if __name__=="__main__": unittest.main()
