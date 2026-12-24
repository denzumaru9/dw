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
            memory=Path(d).parent/(Path(d).name+"-memory.sqlite")
            result=dispatch(root,memory)
            self.assertEqual(result["status"],"roadmap_uninitialized")
            from dw_engine.memory import EngineeringMemory
            events=EngineeringMemory(memory).events(10)
            self.assertTrue(any(event["kind"]=="workflow_task_dispatch" for event in events))
            self.assertTrue(any(event["kind"]=="dw_development_milestone" for event in events))
if __name__=="__main__": unittest.main()


class WorkerEnvironmentProviderTests(unittest.TestCase):
    def test_inferway_key_is_forwarded_only_when_provider_is_explicit(self):
        import os
        from unittest.mock import patch
        from dw_engine.workflow import _worker_environment
        source = {
            "DW_CODING_PROVIDER": "local",
            "DW_INFERWAY_API_KEY": "sentinel-secret",
            "DW_INFERWAY_MODEL": "coder-model",
        }
        with patch.dict(os.environ, source, clear=True):
            local = _worker_environment()
        self.assertNotIn("DW_INFERWAY_API_KEY", local)
        self.assertIn("DW_INFERWAY_MODEL", local)
        source["DW_CODING_PROVIDER"] = "inferway"
        with patch.dict(os.environ, source, clear=True):
            remote = _worker_environment()
        self.assertEqual(remote.get("DW_INFERWAY_API_KEY"), "sentinel-secret")
        self.assertEqual(remote.get("DW_CODING_PROVIDER"), "inferway")

    def test_unapproved_environment_variables_are_not_forwarded(self):
        import os
        from unittest.mock import patch
        from dw_engine.workflow import _worker_environment
        with patch.dict(os.environ, {
            "DW_CODING_PROVIDER": "inferway",
            "DW_INFERWAY_API_KEY": "sentinel-secret",
            "GH_TOKEN": "github-secret",
            "AWS_SECRET_ACCESS_KEY": "cloud-secret",
        }, clear=True):
            worker = _worker_environment()
        self.assertNotIn("GH_TOKEN", worker)
        self.assertNotIn("AWS_SECRET_ACCESS_KEY", worker)

