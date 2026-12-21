import tempfile,unittest
from pathlib import Path
from dw_engine.contracts import Task
from dw_engine.planning import plan_tasks,PlanningError
from dw_engine.paths import confined_path,UnsafePath
from dw_engine.repository import inspect_repository
from dw_engine.patches import FilePatch,apply_patches,sha256_text,PatchError
from dw_engine.execution import execute_task_patches,ExecutionDenied
from dw_engine.review import verify_review_coverage
from dw_engine.memory import EngineeringMemory,migrate_legacy_json
from dw_engine.recovery import classify_recovery
from dw_engine.autonomy import GateEvidence,next_state
from dw_engine.validation import ValidationCommand,run_validation
from dw_engine.github import build_pull_request_plan,idempotency_key
from dw_engine.toolchains import detect_toolchains
from dw_engine.quality import run_quality_gate
from dw_engine.pipeline import EngineeringPipeline
from dw_engine.contracts import ReviewResult

class FoundationTests(unittest.TestCase):
 def setUp(self):
  import subprocess
  self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name); (self.root/"src").mkdir(); (self.root/"src/a.py").write_text("old\n")
  subprocess.run(["git","init","-q",str(self.root)],check=True)
  subprocess.run(["git","-C",str(self.root),"config","user.email","test@example.invalid"],check=True)
  subprocess.run(["git","-C",str(self.root),"config","user.name","Test"],check=True)
  subprocess.run(["git","-C",str(self.root),"add","."],check=True)
  subprocess.run(["git","-C",str(self.root),"commit","-qm","fixture"],check=True)
 def tearDown(self): self.tmp.cleanup()
 def test_planner_orders_dependencies(self): self.assertEqual([x.id for x in plan_tasks([Task("b","B",depends_on=("a",)),Task("a","A")])],["a","b"])
 def test_planner_rejects_cycle(self):
  with self.assertRaises(PlanningError): plan_tasks([Task("a","A",depends_on=("b",)),Task("b","B",depends_on=("a",))])
 def test_path_rejects_traversal(self):
  with self.assertRaises(UnsafePath): confined_path(self.root,"../x")
 def test_inventory_detects_language(self): self.assertEqual(inspect_repository(self.root).languages["python"],1)
 def test_patch_applies_with_precondition(self):
  p=self.root/"src/a.py"; apply_patches(self.root,[FilePatch("src/a.py",sha256_text("old\n"),"new\n")]); self.assertEqual(p.read_text(),"new\n")
 def test_patch_rejects_stale_precondition(self):
  with self.assertRaises(PatchError): apply_patches(self.root,[FilePatch("src/a.py","0"*64,"new")])
 def test_task_execution_requires_allowed_path(self):
  task=Task("t","task",allowed_paths=("src/*.py",)); self.assertEqual(execute_task_patches(self.root,task,[FilePatch("src/a.py",sha256_text("old\n"),"done")]),["src/a.py"])
 def test_task_execution_denies_high_risk_without_explicit_approval(self):
  task=Task("critical","critical task",allowed_paths=("src/*.py",),risk="critical")
  with self.assertRaises(ExecutionDenied): execute_task_patches(self.root,task,[FilePatch("src/a.py",sha256_text("old\n"),"done")])
 def test_task_execution_denies_unlisted_path(self):
  with self.assertRaises(ExecutionDenied): execute_task_patches(self.root,Task("t","task",allowed_paths=("docs/*",)),[FilePatch("src/a.py",sha256_text("old\n"),"done")])
 def test_review_fails_closed_for_missing_file(self): self.assertFalse(verify_review_coverage(["a","b"],["a"]).complete)
 def test_review_approves_full_coverage(self): self.assertTrue(verify_review_coverage(["a"],["a"]).approved)
 def test_memory_hash_chain(self):
  mem=EngineeringMemory(self.root/"memory.sqlite"); mem.append("task",{"id":"a"}); self.assertEqual(mem.verify(),1)
 def test_recovery_limits_retry(self): self.assertFalse(classify_recovery(failure_kind="timeout",attempts=1,risk="low").retry_allowed)
 def test_high_risk_escalates(self): self.assertEqual(classify_recovery(failure_kind="timeout",attempts=0,risk="high").action,"escalate")
 def test_autonomy_requires_gates(self): self.assertEqual(next_state("reviewing",GateEvidence()),"blocked")
 def test_validation_argv(self): self.assertTrue(run_validation(self.root,[ValidationCommand("python",("python","-c","print(1)"))])["passed"])
 def test_github_plan_does_not_merge(self): self.assertIn("does not merge",build_pull_request_plan(title="T",summary="S",head="b",changed_paths=["x"],checks=["CI"]).body)
 def test_toolchain_detection(self):
  (self.root/"pyproject.toml").write_text("[project]\n"); self.assertEqual(detect_toolchains(self.root)[0].ecosystem,"python")

 def test_quality_gate_detects_shell_true(self):
  (self.root/"src/b.py").write_text("import subprocess\nsubprocess.run(['echo'], shell=True)\n")
  result=run_quality_gate(self.root,["src/b.py","tests/test_x.py"],require_tests_for_source=False)
  self.assertFalse(result["passed"]); self.assertIn("subprocess-shell",[x["rule"] for x in result["findings"]])
 def test_quality_gate_passes_safe_source_with_test(self):
  (self.root/"src/b.py").write_text("print('safe')\n"); (self.root/"tests").mkdir()
  (self.root/"tests/test_b.py").write_text("def test_b(): assert True\n")
  self.assertTrue(run_quality_gate(self.root,["src/b.py","tests/test_b.py"])["passed"])

 def test_legacy_memory_migration_is_idempotent(self):
  legacy=self.root/"legacy.json"; legacy.write_text('{"schema":1,"records":[{"task":"x","status":"merged"}],"accepted_phases":[],"blocked_task_ids":[]}')
  mem=EngineeringMemory(self.root/"memory.sqlite")
  self.assertTrue(migrate_legacy_json(mem,legacy)["migrated"])
  self.assertFalse(migrate_legacy_json(mem,legacy)["migrated"])
  self.assertEqual(mem.verify(),1)
 def test_recovery_decision_is_journaled_by_runtime(self):
  from dw_engine.runtime import Runtime,RuntimeConfig
  runtime=Runtime(RuntimeConfig(self.root,self.root/"runtime.sqlite"))
  self.assertEqual(runtime.recover(failure_kind="timeout",attempts=0,risk="low")["action"],"repair")
  self.assertEqual(runtime.memory.verify(),2)
  kinds={event["kind"] for event in runtime.memory.events(10)}
  self.assertIn("dw_identity_established",kinds)
  self.assertIn("recovery_decision",kinds)
 def test_github_idempotency_key_is_stable(self):
  self.assertEqual(idempotency_key("task","abc",["b","a"]),idempotency_key("task","abc",["a","b"]))

 def test_pipeline_completes_reviewable_pr_proposal(self):
  from dw_engine.memory import EngineeringMemory
  from dw_engine.validation import ValidationCommand
  from dw_engine.patches import FilePatch,sha256_text
  from dw_engine.contracts import Task,ReviewResult
  (self.root/"tests").mkdir()
  (self.root/"src/a.py").write_text('VALUE = "old"')
  test_source="""import unittest
from pathlib import Path
class PipelineFixture(unittest.TestCase):
 def test_a(self):
  self.assertEqual((Path(__file__).resolve().parents[1] / "src" / "a.py").read_text(), 'VALUE = "new"')
"""
  (self.root/"tests/test_a.py").write_text(test_source)
  task=Task("pipe-1","pipeline task","Implement one bounded behavior.",allowed_paths=("src/*.py","tests/*.py"))
  memory=EngineeringMemory(self.root/"pipeline.sqlite")
  pipeline=EngineeringPipeline(self.root,memory)
  patches=[FilePatch("src/a.py",sha256_text('VALUE = "old"'),'VALUE = "new"'),FilePatch("tests/test_a.py",sha256_text(test_source),test_source)]
  result=pipeline.run(task=task,patches=patches,validation_commands=[ValidationCommand("tests",("python","-m","unittest","discover","-s","tests"))],reviewer=lambda paths:ReviewResult(True,True,tuple(paths),(),"approved"),head_branch="dw/proposal",base_sha="a"*40,required_checks=["validate"],task_authorized=True)
  self.assertEqual(result.state,"ready_for_pr")
  self.assertIn("Ran 1 test",result.validation["checks"][0]["stderr"])
  self.assertIsNotNone(result.pull_request)
  self.assertIn("does not merge",result.pull_request.body)
  self.assertEqual(memory.verify(),2)
 def test_pipeline_blocks_when_validation_fails(self):
  from dw_engine.memory import EngineeringMemory
  from dw_engine.validation import ValidationCommand
  from dw_engine.patches import FilePatch,sha256_text
  from dw_engine.contracts import Task,ReviewResult
  (self.root/"tests").mkdir()
  (self.root/"tests/test_a.py").write_text("def test_a(): assert True\n")
  pipeline=EngineeringPipeline(self.root,EngineeringMemory(self.root/"pipeline.sqlite"))
  result=pipeline.run(task=Task("pipe-2","pipeline task",allowed_paths=("src/*.py",)),patches=[FilePatch("src/a.py",sha256_text("old\n"),"new\n")],validation_commands=[ValidationCommand("fail",("python","-c","raise SystemExit(1)"))],reviewer=lambda paths:ReviewResult(True,True,tuple(paths)),head_branch="dw/proposal",base_sha="b"*40,required_checks=["validate"])
  self.assertEqual(result.state,"blocked")
  self.assertIsNone(result.pull_request)

 def test_pipeline_requires_explicit_task_authorization(self):
  from dw_engine.memory import EngineeringMemory
  from dw_engine.validation import ValidationCommand
  from dw_engine.patches import FilePatch,sha256_text
  from dw_engine.contracts import Task,ReviewResult
  pipeline=EngineeringPipeline(self.root,EngineeringMemory(self.root/"pipeline.sqlite"))
  result=pipeline.run(task=Task("pipe-3","unauthorized task",allowed_paths=("src/*.py",)),patches=[FilePatch("src/a.py",sha256_text("old\n"),"new\n")],validation_commands=[ValidationCommand("syntax",("python","-c","print(1)"))],reviewer=lambda paths:ReviewResult(True,True,tuple(paths)),head_branch="dw/proposal",base_sha="c"*40,required_checks=["validate"])
  self.assertEqual(result.state,"blocked")
  self.assertIsNone(result.pull_request)

if __name__=="__main__": unittest.main()
