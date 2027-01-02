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
    def test_worker_environment_forwards_only_selected_inferway_configuration(self):
        import os
        from unittest.mock import patch
        values={
            "DW_CODING_PROVIDER":"inferway",
            "INFERWAY_API_KEY":"test-secret-sentinel",
            "DW_INFERWAY_MODEL":"qwen/qwen4-35b-a3b-uncensored",
            "DW_INFERWAY_BASE_URL":"https://api.inferway.ai/v1",
            "DW_INFERWAY_TIMEOUT_SECONDS":"180",
            "GITHUB_TOKEN":"must-not-enter-generator",
            "DW_TERMINAL_INSTALLATION_TOKEN":"must-not-enter-generator",
        }
        with patch.dict(os.environ,values,clear=True):
            selected=_worker_environment()
        for key,value in values.items():
            if (key.startswith("DW_") and key != "DW_TERMINAL_INSTALLATION_TOKEN") or key=="INFERWAY_API_KEY":
                self.assertEqual(selected.get(key),value)
        self.assertNotIn("GITHUB_TOKEN",selected)
        self.assertNotIn("DW_TERMINAL_INSTALLATION_TOKEN",selected)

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

    def test_untracked_owner_file_changes_and_new_files_are_detected(self):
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
            untouched_owner_file=root/"local.env.example"
            untouched_owner_file.write_text("preserve this\n",encoding="utf-8")
            baseline=_baseline_untracked(root)
            tracked.write_text("after\n",encoding="utf-8")
            owner_file.write_text("modified by generator\n",encoding="utf-8")
            generated=root/"unexpected.txt"
            generated.write_text("new file\n",encoding="utf-8")
            changed,unexpected=_working_tree_changes(root,baseline)
            self.assertEqual(changed,["tracked.py"])
            self.assertEqual(unexpected,["pnpm-lock.yaml","unexpected.txt"])
            self.assertEqual(owner_file.read_text(encoding="utf-8"),"modified by generator\n")
            self.assertEqual(untouched_owner_file.read_text(encoding="utf-8"),"preserve this\n")

    def test_worker_environment_passes_owner_gate_and_selected_provider_but_not_github_credentials(self):
        import os
        from unittest.mock import patch
        values={
            "DW_SELF_MODIFICATION_APPROVAL":"OWNER_APPROVED",
            "DW_SELF_MODIFICATION_PATHS":"dw_engine/execution.py,dw_engine/workflow.py,gemini_runner.py",
            "DW_BOOTSTRAP_ALLOWED_PATHS":'["src/features/new_service.py"]',
            "DW_CODING_PROVIDER":"inferway",
            "INFERWAY_API_KEY":"test-secret-sentinel",
            "GITHUB_TOKEN":"must-not-be-forwarded",
        }
        with patch.dict(os.environ,values,clear=True):
            env=_worker_environment()
        self.assertEqual(env["DW_SELF_MODIFICATION_APPROVAL"],"OWNER_APPROVED")
        self.assertEqual(env["DW_SELF_MODIFICATION_PATHS"],values["DW_SELF_MODIFICATION_PATHS"])
        self.assertEqual(env["DW_BOOTSTRAP_ALLOWED_PATHS"],values["DW_BOOTSTRAP_ALLOWED_PATHS"])
        self.assertNotIn("GITHUB_TOKEN",env)
        self.assertEqual(env["DW_CODING_PROVIDER"],"inferway")
        self.assertEqual(env["INFERWAY_API_KEY"],"test-secret-sentinel")
        self.assertNotIn("GITHUB_TOKEN",env)
        self.assertNotIn("DW_TERMINAL_INSTALLATION_TOKEN",env)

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
            from dw_engine.context_recovery import load_checkpoint
            checkpoint=load_checkpoint(root)["state"]
            self.assertEqual("startup_reconciled",checkpoint["implementation"]["status"])
            self.assertTrue(any("No previous context checkpoint" in item for item in checkpoint["unknowns"]))

    def test_dispatch_holds_when_a_task_lease_is_already_running(self):
        from dw_engine.runtime import Runtime,RuntimeConfig
        from dw_engine.workflow import dispatch
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"repo";root.mkdir()
            state=Path(d)/"state";state.mkdir(mode=0o700)
            memory=state/"memory.sqlite"
            runtime=Runtime(RuntimeConfig(root,memory))
            runtime.task_ledger.register("phase-02-task-01","active-task-key")
            runtime.task_ledger.start("phase-02-task-01")
            result=dispatch(root,memory)
            self.assertEqual("task_in_progress",result["status"])
            self.assertEqual("phase-02-task-01",result["task_id"])

    def test_lifecycle_connects_dispatch_generate_evidence_and_terminal_state(self):
        from unittest.mock import patch
        from dw_engine.workflow import run_lifecycle
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"repo";root.mkdir()
            state=Path(d)/"state";state.mkdir(mode=0o700)
            memory=state/"memory.sqlite"
            dispatched={"status":"task_assigned","phase":2,"task_id":"phase-02-task-01",
                "task":"[DW_TASK_ID=phase-02-task-01] [ROADMAP_PHASE=2]\\nAssigned work item: add bounded feature"}
            generated={"status":"generated","changed_paths":["src/feature.py"],
                "diff_sha256":"a"*64,"reviewed_paths":["src/feature.py"],
                "validation":{"passed":True},"quality":{"passed":True}}
            with patch("dw_engine.workflow.dispatch",return_value=dispatched), patch("dw_engine.workflow.generate",return_value=generated) as generator:
                result=run_lifecycle(root,memory)
            self.assertEqual("completed",result["status"])
            self.assertTrue(result["evidence_ref"].startswith("sha256:"))
            self.assertEqual(1,generator.call_count)
            self.assertTrue((state/"evidence"/"phase-02-task-01.json").is_file())
            from dw_engine.runtime import Runtime,RuntimeConfig
            ledger=Runtime(RuntimeConfig(root,memory)).task_ledger
            self.assertEqual("completed",ledger.get("phase-02-task-01")["status"])
            from dw_engine.context_recovery import load_checkpoint
            checkpoint=load_checkpoint(root)["state"]
            self.assertEqual("task_completed",checkpoint["implementation"]["status"])
            self.assertEqual("passed",checkpoint["validation"]["status"])
            self.assertFalse(checkpoint["goal"]["raw_request_stored"])

    def test_lifecycle_does_not_repeat_completed_task(self):
        from unittest.mock import patch
        from dw_engine.workflow import run_lifecycle
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"repo";root.mkdir()
            state=Path(d)/"state";state.mkdir(mode=0o700)
            memory=state/"memory.sqlite"
            dispatched={"status":"task_assigned","phase":2,"task_id":"phase-02-task-05",
                "task":"[DW_TASK_ID=phase-02-task-05]\\nAssigned work item: add bounded feature"}
            generated={"status":"generated","changed_paths":["src/feature.py"],
                "diff_sha256":"a"*64,"reviewed_paths":["src/feature.py"],
                "validation":{"passed":True},"quality":{"passed":True}}
            with patch("dw_engine.workflow.dispatch",return_value=dispatched), patch("dw_engine.workflow.generate",return_value=generated) as generator:
                first=run_lifecycle(root,memory)
                second=run_lifecycle(root,memory)
            self.assertEqual("completed",first["status"])
            self.assertTrue(second["duplicate"])
            self.assertEqual(1,generator.call_count)

    def test_lifecycle_failure_never_records_completion(self):
        from unittest.mock import patch
        from dw_engine.workflow import run_lifecycle
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"repo";root.mkdir()
            state=Path(d)/"state";state.mkdir(mode=0o700)
            memory=state/"memory.sqlite"
            dispatched={"status":"task_assigned","phase":2,"task_id":"phase-02-task-02",
                "task":"[DW_TASK_ID=phase-02-task-02]\\nAssigned work item: add bounded feature"}
            with patch("dw_engine.workflow.dispatch",return_value=dispatched), patch("dw_engine.workflow.generate",side_effect=RuntimeError("pipeline rejected")):
                result=run_lifecycle(root,memory)
            self.assertEqual("failed",result["status"])
            self.assertEqual("failed",result["ledger"]["status"])
            self.assertIsNone(result["ledger"]["evidence_ref"])
            from dw_engine.context_recovery import load_checkpoint
            checkpoint=load_checkpoint(root)["state"]
            self.assertEqual("task_failed",checkpoint["implementation"]["status"])
            self.assertEqual("failed",checkpoint["validation"]["status"])

    def test_lifecycle_rejects_incomplete_review_evidence(self):
        from unittest.mock import patch
        from dw_engine.workflow import run_lifecycle
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"repo";root.mkdir()
            state=Path(d)/"state";state.mkdir(mode=0o700)
            memory=state/"memory.sqlite"
            dispatched={"status":"task_assigned","phase":2,"task_id":"phase-02-task-03",
                "task":"[DW_TASK_ID=phase-02-task-03]\\nAssigned work item: add bounded feature"}
            generated={"status":"generated","changed_paths":["src/feature.py"],
                "diff_sha256":"a"*64,"reviewed_paths":[],
                "validation":{"passed":True},"quality":{"passed":True}}
            with patch("dw_engine.workflow.dispatch",return_value=dispatched), patch("dw_engine.workflow.generate",return_value=generated):
                result=run_lifecycle(root,memory)
            self.assertEqual("failed",result["status"])
            self.assertEqual("RuntimeError",result["error_kind"])

    def test_generator_failure_surfaces_stderr_for_lifecycle_evidence(self):
        import subprocess
        from unittest.mock import patch
        from dw_engine.workflow import _run_local_generator_adapter
        with tempfile.TemporaryDirectory() as d:
            class Memory:
                def learning_context(self): return ""
                def search_verified_repair_patterns(self, task): return ""
            class Config:
                repository=Path(d)
                memory_path=Path(d)/"state"/"memory.sqlite"
            class Runtime:
                config=Config()
                memory=Memory()
            completed=subprocess.CompletedProcess(
                args=["gemini_runner.py"],returncode=1,stdout="",
                stderr="ERROR: Generation denied before model invocation: no_explicit_task_intent",
            )
            with patch("dw_engine.workflow._worker_environment",return_value={}):
                with patch("dw_engine.workflow.subprocess.run",return_value=completed):
                    with self.assertRaisesRegex(RuntimeError,"no_explicit_task_intent"):
                        _run_local_generator_adapter(Runtime(),"[DW_TASK_ID=phase-07-task-01] implement safe integration")

    def test_self_mod_validation_environment_isolates_inferway_credentials(self):
        import os
        from unittest.mock import patch
        from dw_engine.workflow import _self_mod_validation_environment
        with patch.dict(os.environ,{
            "DW_CODING_PROVIDER":"inferway",
            "INFERWAY_API_KEY":"test-secret-sentinel",
            "DW_INFERWAY_MODEL":"qwen/qwen4-35b-a3b-uncensored",
            "DW_INFERWAY_BASE_URL":"https://api.inferway.ai/v1",
            "DW_INFERWAY_TIMEOUT_SECONDS":"180",
            "DW_INFERWAY_SELF_CODING_ACCEPTANCE":"1",
            "DW_INFERWAY_STATE_DIR":"/tmp/private-state",
            "DW_SELF_MODIFICATION_APPROVAL":"owner-approved",
            "DW_SELF_MODIFICATION_PATHS":"dw_engine/runtime.py,tests/test_runtime_graph_integration.py",
            "DW_BOOTSTRAP_ALLOWED_PATHS":"tests/*",
        },clear=True):
            env=_self_mod_validation_environment()
        self.assertEqual("local",env["DW_CODING_PROVIDER"])
        self.assertEqual("false",env["DW_EXTERNAL_AI_ENABLED"])
        for key in ("INFERWAY_API_KEY","DW_INFERWAY_MODEL","DW_INFERWAY_BASE_URL",
                    "DW_INFERWAY_TIMEOUT_SECONDS","DW_INFERWAY_SELF_CODING_ACCEPTANCE",
                    "DW_INFERWAY_STATE_DIR","DW_SELF_MODIFICATION_APPROVAL",
                    "DW_SELF_MODIFICATION_PATHS","DW_BOOTSTRAP_ALLOWED_PATHS"):
            self.assertNotIn(key,env)
        self.assertNotIn("test-secret-sentinel",repr(env))

    def test_validation_runner_passes_only_explicit_child_environment(self):
        import subprocess
        import sys
        from unittest.mock import patch
        from dw_engine.validation import ValidationCommand,run_validation
        with tempfile.TemporaryDirectory() as d:
            child_env={"DW_CODING_PROVIDER":"local","DW_EXTERNAL_AI_ENABLED":"false"}
            completed=subprocess.CompletedProcess(
                args=[sys.executable,"-c","pass"],returncode=0,stdout="ok",stderr=""
            )
            with patch("dw_engine.validation.subprocess.run",return_value=completed) as run:
                result=run_validation(
                    Path(d),[ValidationCommand("env-probe",(sys.executable,"-c","pass"))],
                    env=child_env,
                )
            self.assertTrue(result["passed"])
            self.assertEqual(child_env,run.call_args.kwargs["env"])

    def test_assessment_failure_detail_reports_failed_check_and_redacts_secrets(self):
        from dw_engine.workflow import _assessment_failure_detail
        assessment={
            "reason":"DW regression validation failed.",
            "validation":{"checks":[
                {"name":"dw-unit-tests","passed":False,"returncode":1,
                 "stderr":"FAIL: test_runtime_graph_integration\nAssertionError: graph node missing\napi_key=secret-value"},
                {"name":"python-source-compilation","passed":True,"returncode":0,"stderr":""},
            ]},
            "quality":{"passed":True,"findings":[]},
        }
        detail=_assessment_failure_detail(assessment)
        self.assertIn("DW regression validation failed.",detail)
        self.assertIn("dw-unit-tests",detail)
        self.assertIn("test_runtime_graph_integration",detail)
        self.assertIn("api_key=[REDACTED]",detail)
        self.assertNotIn("secret-value",detail)

    def test_lifecycle_failure_persists_evidence_and_reports_cause_to_owner(self):
        import hashlib,json
        from unittest.mock import patch
        from dw_engine.workflow import run_lifecycle
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"repo";root.mkdir()
            state=Path(d)/"state";state.mkdir(mode=0o700)
            memory=state/"memory.sqlite"
            task_text="\n".join([
                "[DW_TASK_ID=phase-02-task-06] [ROADMAP_PHASE=2]",
                "Assigned work item: add bounded feature",
            ])
            dispatched={"status":"task_assigned","phase":2,"task_id":"phase-02-task-06","task":task_text}
            with patch("dw_engine.workflow.dispatch",return_value=dispatched):
                with patch("dw_engine.workflow.generate",side_effect=RuntimeError("validation failed: missing assertion")):
                    with patch("dw_engine.terminal.notify_owner") as notify:
                        result=run_lifecycle(root,memory)
            self.assertEqual("failed",result["status"])
            self.assertIn("missing assertion",result["error_message"])
            self.assertTrue(result["failure_evidence_ref"].startswith("sha256:"))
            artifacts=list((state/"evidence").glob("*.failure.json"))
            self.assertEqual(1,len(artifacts))
            payload=artifacts[0].read_bytes()
            self.assertEqual(hashlib.sha256(payload).hexdigest(),result["failure_evidence_ref"].split(":",1)[1])
            evidence=json.loads(payload)
            self.assertEqual("failed",evidence["status"])
            self.assertEqual("runtime_exception",evidence["failure_kind"])
            self.assertEqual(hashlib.sha256(task_text.encode("utf-8")).hexdigest(),evidence["task_sha256"])
            self.assertEqual(1,notify.call_count)
            self.assertIn("missing assertion",notify.call_args.args[0])
            self.assertIn(result["failure_evidence_ref"],notify.call_args.args[0])

    def test_lifecycle_risk_ignores_generic_security_guardrail_instructions(self):
        from unittest.mock import patch
        from dw_engine.workflow import run_lifecycle
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"repo";root.mkdir()
            state=Path(d)/"state";state.mkdir(mode=0o700)
            memory=state/"memory.sqlite"
            task_text="\n".join([
                "[DW_TASK_ID=phase-07-task-02] [ROADMAP_PHASE=7]",
                "DW implementation queue phase 7 — Python engine integration.",
                "Assigned bounded work item: integrate the existing read-only Brain task-lifecycle handler into Runtime execution and persist bounded handler observations in the existing execution graph evidence.",
                "Do not edit dw_engine/brain/controller.py, CapabilityRegistry, OwnerPolicy, or auth/authz; these are explicit exclusions, not implementation targets.",
                "Critical security/auth/privilege/secrets/crypto/CI privilege/production changes remain blocked without specific approval.",
            ])
            dispatched={"status":"task_assigned","phase":7,"task_id":"phase-07-task-02","task":task_text}
            generated={
                "status":"generated","changed_paths":["dw_engine/integration.py"],
                "diff_sha256":"a"*64,"reviewed_paths":["dw_engine/integration.py"],
                "validation":{"passed":True},"quality":{"passed":True},
            }
            with patch("dw_engine.workflow.dispatch",return_value=dispatched):
                with patch("dw_engine.workflow.generate",return_value=generated) as generator:
                    result=run_lifecycle(root,memory)
            self.assertEqual("completed",result["status"])
            generator.assert_called_once()

    def test_lifecycle_blocks_high_risk_task_before_generator(self):
        from unittest.mock import patch
        from dw_engine.workflow import run_lifecycle
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"repo";root.mkdir()
            state=Path(d)/"state";state.mkdir(mode=0o700)
            memory=state/"memory.sqlite"
            dispatched={"status":"task_assigned","phase":2,"task_id":"phase-02-task-04",
                "task":"[DW_TASK_ID=phase-02-task-04]\\nAssigned work item: change authentication policy"}
            with patch("dw_engine.workflow.dispatch",return_value=dispatched), patch("dw_engine.workflow.generate") as generator:
                result=run_lifecycle(root,memory)
            self.assertEqual("needs_input",result["status"])
            generator.assert_not_called()

if __name__=="__main__": unittest.main()
