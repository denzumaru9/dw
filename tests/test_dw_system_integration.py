"""Repository-wide composition and integration-contract acceptance tests."""
import tempfile
import unittest
from pathlib import Path
from dw_engine.integration import COMPONENTS, audit_repository_integration
from dw_engine.runtime import Runtime, RuntimeConfig

class SystemIntegrationTests(unittest.TestCase):
    def test_catalog_covers_distinct_domains_and_cross_platform_components(self):
        self.assertEqual(len({x.name for x in COMPONENTS}),len(COMPONENTS))
        paths=[p for x in COMPONENTS for p in x.modules]
        self.assertGreaterEqual(len(paths),50)
        self.assertIn("dw_engine/brain/controller.py",paths)
        self.assertIn("services/dw-memory-gateway/src/worker.ts",paths)
        self.assertIn("android/app/src/main/AndroidManifest.xml",paths)
        self.assertIn("dw_engine/github_public.py",paths)
        self.assertIn("dw_engine/terminal_tools.py",paths)
        self.assertIn("dw_engine/terminal_coding.py",paths)
        self.assertIn("dw_engine/roadmap_integrity.py",paths)
        self.assertIn("scripts/validate_roadmap_integrity.py",paths)
        component_by_name = {item.name: item for item in COMPONENTS}
        self.assertIn("dw_engine/github_public.py", component_by_name["github_coordination"].modules)
        self.assertIn("dw_engine/terminal_tools.py", component_by_name["terminal_and_android"].modules)
        self.assertIn("dw_engine/response_quality.py", component_by_name["conversation_sessions"].modules)
        self.assertIn("dw_engine/context_recovery.py", component_by_name["recovery_and_evolution"].modules)
        self.assertIn("dw_engine/self_coding_acceptance.py", component_by_name["validation_and_assurance"].modules)

    def test_complete_fixture_reports_brain_bindings_and_gated_lanes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for spec in COMPONENTS:
                for relative in spec.modules:
                    path=root/relative; path.parent.mkdir(parents=True,exist_ok=True); path.write_text("# fixture\n")
            health=[{"name":x.brain_capability,"healthy":True} for x in COMPONENTS if x.brain_capability]
            report=audit_repository_integration(root,capability_health=health)
            self.assertEqual(report["status"],"integrated_with_gated_boundaries")
            self.assertEqual(report["missing_catalog_files"],[])
            self.assertIn("explicit_patch_execution",report["gated_activation_lanes"])

    def test_missing_runtime_component_is_an_integration_gap(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for spec in COMPONENTS:
                for relative in spec.modules:
                    if relative=="dw_engine/runtime.py": continue
                    path=root/relative; path.parent.mkdir(parents=True,exist_ok=True); path.write_text("# fixture\n")
            report=audit_repository_integration(root)
            self.assertEqual(report["status"],"integration_gaps")
            self.assertIn("dw_engine/runtime.py",report["missing_runtime_files"])

    def test_brain_routes_structured_problem_analysis_without_model_inference(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(__file__).resolve().parents[1]
            runtime=Runtime(RuntimeConfig(root,Path(d)/"memory.sqlite3"))
            result=runtime.brain.invoke(
                "task_planning","analyze_problem",
                requirements=[
                    {"id":"ship","title":"Ship","depends_on":["verify"]},
                    {"id":"verify","title":"Verify","depends_on":["build"]},
                    {"id":"build","title":"Build"},
                ],
            )
            self.assertTrue(result.success,result.reason)
            self.assertEqual(result.output["ordered_task_ids"],["build","verify","ship"])
            self.assertTrue(result.output["ready"])
            self.assertIn("verify",result.output["decisions"][2]["reason"])
            health={item["name"]:item for item in runtime.brain.orchestrator.health_report()}
            self.assertIn("analyze_problem",health["task_planning"]["bound_operations"])

    def test_runtime_brain_exposes_native_pipeline_and_provider_status(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(__file__).resolve().parents[1]
            runtime=Runtime(RuntimeConfig(root,Path(d)/"memory.sqlite3"))
            report=runtime.integration_report()
            self.assertEqual(report["status"],"integrated_with_gated_boundaries")
            self.assertEqual(report["brain_binding_gaps"],[])
            self.assertEqual(report["source_inventory"]["unclassified_source_file_count"],0)
            by_name={x["name"]:x for x in report["components"]}
            self.assertEqual(by_name["native_engineering"]["binding_status"],"brain_bound")
            self.assertEqual(by_name["provider_inference"]["binding_status"],"brain_bound")
            self.assertEqual(by_name["github_coordination"]["binding_status"],"brain_bound")
            self.assertEqual(by_name["memory_and_knowledge"]["binding_status"],"brain_bound")
            self.assertEqual(by_name["conversation_sessions"]["binding_status"],"brain_bound")
            self.assertEqual(by_name["conversation_sessions"]["bound_operations"],["reply_to_message"])
            self.assertEqual(by_name["self_model_introspection"]["binding_status"],"brain_bound")
            self.assertEqual(by_name["self_model_introspection"]["bound_operations"],["describe_self"])
            expected = {
                "native_training": ["evaluate_model", "fine_tune_model", "fine_tune_transformer_lora_adapter", "get_active_transformer_adapter", "get_training_status", "promote_model_version", "promote_transformer_adapter_version", "register_model_version", "register_transformer_adapter_version", "resume_checkpoint", "rollback_model_version", "rollback_transformer_adapter_version", "save_checkpoint", "train_model", "train_transformer_lora_adapter"],
                "coding_engine": ["extract_code", "inspect_codebase", "run_coding_validators"],
                "reasoning_engine": ["diagnose_validation_failure", "engineering_reasoning_protocol", "structure_validation_feedback"],
                "algorithm_verification": ["verify_algorithm"],
                "architecture_analysis": ["analyze_python_architecture"],
                "sql_migration_review": ["review_migration_directory", "review_postgres_migration"],
                "knowledge_retrieval": ["retrieve_domain_knowledge", "retrieve_technical_knowledge"],
                "request_understanding": ["classify_task_intent", "normalize_clarification_request"],
                "media_processing": ["process_local_media_bytes", "validate_media_input"],
            }
            for name, operations in expected.items():
                self.assertEqual(by_name[name]["binding_status"], "brain_bound", name)
                self.assertEqual(by_name[name]["bound_operations"], operations, name)


    def test_brain_invokes_existing_coding_reasoning_and_assurance_engines(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            (root / "sample.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            state = Path(directory) / "state"
            state.mkdir(mode=0o700)
            runtime = Runtime(RuntimeConfig(root, state / "memory.sqlite3"))
            brain = runtime.brain

            inspected = brain.invoke("coding_engine", "inspect_codebase")
            self.assertTrue(inspected.success, inspected.reason)
            self.assertEqual(inspected.output["mode"], "offline_deterministic")
            self.assertIn("sample.py", inspected.output["index"]["files"])
            self.assertFalse(inspected.output["source_mutated"])

            extracted = brain.invoke(
                "coding_engine", "extract_code",
                raw="\x60\x60\x60python\ndef add(a, b):\n    return a + b\n\x60\x60\x60",
                language="python",
            )
            self.assertTrue(extracted.success, extracted.reason)
            self.assertIn("def add", extracted.output)

            diagnosis = brain.invoke(
                "reasoning_engine", "diagnose_validation_failure",
                feedback="AssertionError: expected 2 actual 3",
            )
            self.assertTrue(diagnosis.success, diagnosis.reason)
            self.assertTrue(diagnosis.output["code"])

            protocol = brain.invoke(
                "reasoning_engine", "engineering_reasoning_protocol",
                task="Fix a reproducible calculation defect",
                validation_feedback="AssertionError: expected 2 actual 3",
            )
            self.assertTrue(protocol.success, protocol.reason)
            self.assertIn("EVIDENCE-FIRST", protocol.output)

            def candidate(values):
                return sum(values)

            def oracle(values):
                return sum(values)

            verified = brain.invoke(
                "algorithm_verification", "verify_algorithm",
                candidate=candidate, oracle=oracle, cases=[([1, 2],), ([0, 5, 7],)],
            )
            self.assertTrue(verified.success, verified.reason)
            self.assertEqual(verified.output["status"], "PASS")
            self.assertEqual(verified.output["checked_cases"], 2)
            self.assertFalse(verified.output["execution_sandboxed"])

            architecture = brain.invoke("architecture_analysis", "analyze_python_architecture")
            self.assertTrue(architecture.success, architecture.reason)
            self.assertEqual(architecture.output["module_count"], 1)

            sql = brain.invoke(
                "sql_migration_review", "review_postgres_migration",
                sql="DROP TABLE example;",
                path="fixture.sql",
            )
            self.assertTrue(sql.success, sql.reason)
            self.assertEqual(sql.output["verdict"], "REVIEW_REQUIRED")

            knowledge = brain.invoke(
                "knowledge_retrieval", "retrieve_technical_knowledge",
                task="debugging root cause and regression test",
            )
            self.assertTrue(knowledge.success, knowledge.reason)
            self.assertTrue(knowledge.output)

            intent = brain.invoke(
                "request_understanding", "classify_task_intent",
                task="Please implement a function in src/math_ops.py",
            )
            self.assertTrue(intent.success, intent.reason)
            self.assertEqual(intent.output["intent"], "code")

            clarification = brain.invoke(
                "request_understanding", "normalize_clarification_request",
                data={
                    "question": "Which input format should this operation accept?",
                    "reason": "The request does not specify the accepted input format.",
                    "missing_information": ["input format"],
                },
                task="Implement the operation",
            )
            self.assertTrue(clarification.success, clarification.reason)
            self.assertEqual(clarification.output["status"], "NEEDS_INPUT")

    def test_coding_validator_adapter_runs_only_fixed_repository_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            tests = root / "tests"
            tests.mkdir()
            (tests / "test_ok.py").write_text(
                "import unittest\nclass Smoke(unittest.TestCase):\n    def test_ok(self): self.assertEqual(2 + 2, 4)\n",
                encoding="utf-8",
            )
            state = Path(directory) / "state"
            state.mkdir(mode=0o700)
            runtime = Runtime(RuntimeConfig(root, state / "memory.sqlite3"))
            result = runtime.brain.invoke("coding_engine", "run_coding_validators")
            self.assertTrue(result.success, result.reason)
            self.assertTrue(result.output["passed"])
            self.assertFalse(result.output["commands_caller_supplied"])

    def test_audit_finds_unclassified_source_files(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for spec in COMPONENTS:
                for relative in spec.modules:
                    path=root/relative; path.parent.mkdir(parents=True,exist_ok=True); path.write_text("# fixture\\n")
            extra=root/"dw_engine"/"unmapped_specialist.py"
            extra.parent.mkdir(parents=True,exist_ok=True); extra.write_text("# unowned\\n")
            report=audit_repository_integration(root,capability_health=[])
            self.assertEqual(report["status"],"integration_gaps")
            self.assertIn("dw_engine/unmapped_specialist.py",report["source_inventory"]["unclassified_source_files"])

    def test_brain_engineering_pipeline_persists_task_and_journal_continuity(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            root=Path(__file__).resolve().parents[1]
            memory_path=Path(d)/"memory.sqlite3"
            runtime=Runtime(RuntimeConfig(root,memory_path))
            original="# implementation pending\n"
            result=runtime.brain.orchestrator.invoke(
                "native_engineering","prepare_engineering",
                request="Implement a Python function named add_numbers that adds two numbers in src/math_ops.py",
                original_content=original,
                expected_source_commit_sha="a"*40,
                expected_base_sha256=hashlib.sha256(original.encode()).hexdigest(),
            )
            self.assertTrue(result.success,result.reason)
            continuity=result.output["continuity"]
            self.assertEqual(continuity["task_ledger"]["status"],"queued")
            self.assertFalse(continuity["completion_claimed"])
            self.assertEqual(runtime.task_ledger.get(continuity["task_ledger"]["task_id"])["status"],"queued")
            self.assertGreater(runtime.memory.verify(),0)


    def test_github_plan_and_verified_learning_are_brain_contracts(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(__file__).resolve().parents[1]
            runtime=Runtime(RuntimeConfig(root,Path(d)/"memory.sqlite3"))
            learning=runtime.brain.orchestrator.invoke(
                "engineering_memory","get_verified_learning_context"
            )
            self.assertTrue(learning.success,learning.reason)
            self.assertEqual(learning.output,"")
            plan=runtime.brain.orchestrator.invoke(
                "github_coordination","prepare_pull_request_plan",
                title="Integration acceptance",
                summary="Wire read-only integration contracts.",
                head="dw/integration-acceptance",
                changed_paths=["dw_engine/integration.py"],
                checks=["native-engineering","validators"],
            )
            self.assertTrue(plan.success,plan.reason)
            self.assertIn("does not merge or deploy",plan.output["body"])


    def test_benchmark_evaluation_and_learning_proposals_are_brain_contracts(self):
        from dw_engine.native_engine import BenchmarkSuite
        with tempfile.TemporaryDirectory() as d:
            root=Path(__file__).resolve().parents[1]
            runtime=Runtime(RuntimeConfig(root,Path(d)/"memory.sqlite3"))
            suite_payload={
                "suite_id":"brain-contract-suite",
                "tasks":[
                    {"id":"intent-1","category":"instruction"},
                    {"id":"synthesis-1","category":"synthesis"},
                ],
            }
            suite=BenchmarkSuite.from_dict(suite_payload)
            bundle={
                "suite_id":suite.suite_id,"suite_sha256":suite.suite_sha256,
                "track":"dw_native","status":"completed","run_id":"brain-run-1",
                "commit_sha":"c"*40,"config":{},"environment":{},
                "model_calls":False,"network_access":False,
                "results":[
                    {"task_id":"intent-1","passed":True,"evidence":"artifact://intent"},
                    {"task_id":"synthesis-1","passed":True,"evidence":"artifact://synthesis"},
                ],
            }
            evaluated=runtime.brain.orchestrator.invoke(
                "native_engineering","evaluate_capability_runs",
                suite_payload=suite_payload,bundles=[bundle],expected_track="dw_native",
            )
            self.assertTrue(evaluated.success,evaluated.reason)
            self.assertEqual(evaluated.output["pass_rate"],1.0)
            proposed=runtime.brain.orchestrator.invoke(
                "native_engineering","propose_learning_candidates",
                suite_payload=suite_payload,bundle=bundle,
            )
            self.assertTrue(proposed.success,proposed.reason)
            self.assertEqual(len(proposed.output),2)
            self.assertTrue(all(x["promotion_allowed"] is False for x in proposed.output))
            self.assertTrue(all(x["status"]=="proposal_only" for x in proposed.output))


    def test_every_tracked_repository_file_has_owner_and_static_inventory(self):
        from dw_engine.repository_audit import audit_complete_repository
        root=Path(__file__).resolve().parents[1]
        report=audit_complete_repository(root)
        self.assertEqual(report["status"],"inventory_complete")
        self.assertGreaterEqual(report["tracked_file_count"],280)
        self.assertEqual(report["accounted_file_count"],report["tracked_file_count"])
        self.assertEqual(report["unowned_file_count"],0)
        self.assertEqual(report["missing_file_count"],0)
        self.assertGreater(report["code_file_count"],150)
        self.assertGreater(report["indexed_symbol_count"],100)
        self.assertGreater(report["python_internal_import_edge_count"],100)
        paths=[item["path"] for item in report["files"]]
        self.assertEqual(len(paths),len(set(paths)))
        self.assertTrue(all(len(item["sha256"])==64 for item in report["files"]))
        self.assertGreater(report["python_potential_call_edge_count"],0)
        self.assertIn("android/app/src/main/java/id/dw/terminal/MainActivity.kt",paths)
        self.assertIn("services/dw-memory-gateway/src/worker.ts",paths)
        self.assertIn("dw_engine/repository_audit.py",paths)
        self.assertIn("README.md",paths)

    def test_brain_assesses_self_development_grant_without_mutating_roadmap_or_commands(self):
        import json
        import os
        from unittest.mock import patch
        from dw_engine.brain.self_development import assess_self_development_request

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative in ("dw_engine/identity.py", "dw_engine/execution.py", "gemini_runner.py",
                             ".github/workflows/autonomous-dev.yml"):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("# fixture\\n", encoding="utf-8")
            state = {
                "dispatch_mode": "implementation_queue",
                "implementation_queue": [1],
                "authorized_phases": [1],
                "phase_status": [{"phase": 7, "name": "Android product dan device integration", "status": "IN_PROGRESS"}],
                "authorization": {"granted": True},
            }
            roadmap = root / "roadmap_execution.json"
            roadmap.write_text(json.dumps(state), encoding="utf-8")
            evidence = root / "roadmap_evidence.json"
            evidence.write_text('{"accepted_phases":[]}', encoding="utf-8")
            before = (roadmap.read_bytes(), evidence.read_bytes())
            task = "Implement bounded parser [DW_TASK_ID=phase-01-task-01] [ROADMAP_PHASE=1]"
            with patch.dict(os.environ, {
                "DW_SELF_MODIFICATION_APPROVAL": "OWNER_APPROVED",
                "DW_SELF_MODIFICATION_PATHS": "dw_engine/*,docs/*",
            }):
                allowed = assess_self_development_request(root, task, validation_evidence={
                    "checks": [{"name": "unit-tests", "passed": True}],
                })
                self.assertTrue(allowed["eligible"], allowed["reason"])
                self.assertFalse(allowed["execution_started"])
                self.assertFalse(allowed["roadmap_state_mutated"])
                self.assertEqual(allowed["validation_evidence"], [{"name": "unit-tests", "passed": True}])
                forbidden = assess_self_development_request(
                    root, "Implement Android APK [DW_TASK_ID=phase-01-task-01] [ROADMAP_PHASE=1]"
                )
                self.assertFalse(forbidden["eligible"])
                self.assertIn("protected", forbidden["reason"])
                mismatched = assess_self_development_request(
                    root, "Implement parser [DW_TASK_ID=phase-02-task-01] [ROADMAP_PHASE=1]"
                )
                self.assertFalse(mismatched["eligible"])
                android_phase = assess_self_development_request(
                    root, "Implement a local module [DW_TASK_ID=phase-07-task-01] [ROADMAP_PHASE=7]"
                )
                self.assertFalse(android_phase["eligible"])
                self.assertIn("Android", android_phase["reason"])
            self.assertEqual((roadmap.read_bytes(), evidence.read_bytes()), before)

    def test_brain_exposes_read_only_self_development_assessment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(__file__).resolve().parents[1]
            runtime = Runtime(RuntimeConfig(root, Path(directory) / "memory.sqlite3"))
            result = runtime.brain.invoke(
                "native_engineering", "assess_self_development",
                task="Implement parser [DW_TASK_ID=phase-01-task-01] [ROADMAP_PHASE=1]",
            )
            self.assertTrue(result.success, result.reason)
            self.assertIn(result.output["status"], {"eligible", "blocked"})
            self.assertFalse(result.output["execution_started"])
            health = {item["name"]: item for item in runtime.brain.orchestrator.health_report()}
            self.assertIn("assess_self_development", health["native_engineering"]["bound_operations"])

if __name__=="__main__": unittest.main()
