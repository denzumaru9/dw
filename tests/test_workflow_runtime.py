import tempfile,unittest,subprocess
from pathlib import Path
from dw_engine.workflow import preflight,dispatch,_authorize_generation_target,_working_tree_changes,_baseline_untracked,_worker_environment

class RecordingPolicy:
    repository_id = 'denzumaru9/dw'
    def __init__(self): self.call = None
    def authorize(self, operation, **kwargs):
        self.call = (operation, kwargs)
        return True, 'allowed'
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
            self.assertIn("inference",result)
            self.assertFalse(result["inference"]["endpoint_disclosed"])
            self.assertFalse(result["inference"]["external_fallback"])
    def test_dw_self_edit_uses_owner_scoped_operation_and_exact_allowlist(self):
        policy = RecordingPolicy()
        allowed, _ = _authorize_generation_target(policy, Path('/workspace/dw'), True,
            {'gemini_runner.py', 'dw_engine/workflow.py'})
        self.assertTrue(allowed)
        operation, kwargs = policy.call
        self.assertEqual(operation, 'write_worker_repository')
        self.assertEqual(kwargs['target_repository'], 'denzumaru9/dw')
        self.assertEqual(kwargs['target_paths'], ('dw_engine/workflow.py', 'gemini_runner.py'))

    def test_external_target_keeps_regular_task_authorization(self):
        policy = RecordingPolicy()
        root = Path('/workspace/external-project')
        allowed, _ = _authorize_generation_target(policy, root, False, frozenset())
        self.assertTrue(allowed)
        operation, kwargs = policy.call
        self.assertEqual(operation, 'run_task')
        self.assertEqual(kwargs['target_repository'], str(root))

    def test_existing_untracked_owner_files_are_preserved_and_new_files_are_detected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            subprocess.run(["git","init","-q"],cwd=root,check=True)
            subprocess.run(["git","config","user.email","test@example.invalid"],cwd=root,check=True)
            subprocess.run(["git","config","user.name","Test"],cwd=root,check=True)
            tracked=root/"tracked.py"
            tracked.write_text("before\n",encoding="utf-8")
            subprocess.run(["git","add","tracked.py"],cwd=root,check=True)
            subprocess.run(["git","commit","-qm","baseline"],cwd=root,check=True)
            owner_file=root/"pnpm-lock.yaml"
            owner_file.write_text("owner data\n",encoding="utf-8")
            baseline=_baseline_untracked(root)
            tracked.write_text("after\n",encoding="utf-8")
            generated=root/"unexpected.txt"
            generated.write_text("new file\n",encoding="utf-8")
            changed,new_files=_working_tree_changes(root,baseline)
            self.assertEqual(changed,["tracked.py"])
            self.assertEqual(new_files,["unexpected.txt"])
            self.assertEqual(owner_file.read_text(encoding="utf-8"),"owner data\n")

    def test_worker_environment_passes_owner_gate_but_not_github_credentials(self):
        import os
        from unittest.mock import patch
        values={
            "DW_SELF_MODIFICATION_APPROVAL":"OWNER_APPROVED",
            "DW_SELF_MODIFICATION_PATHS":"dw_engine/execution.py,dw_engine/workflow.py,gemini_runner.py",
            "GITHUB_TOKEN":"must-not-be-forwarded",
        }
        with patch.dict(os.environ,values,clear=True):
            env=_worker_environment()
        self.assertEqual(env["DW_SELF_MODIFICATION_APPROVAL"],"OWNER_APPROVED")
        self.assertEqual(env["DW_SELF_MODIFICATION_PATHS"],values["DW_SELF_MODIFICATION_PATHS"])
        self.assertNotIn("GITHUB_TOKEN",env)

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
