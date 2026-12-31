"""Regression coverage for Unified Brain governance, mission and orchestration."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dw_engine.autonomy import GateEvidence
from dw_engine.contracts import Task

from dw_engine.brain import (
    BrainStatus, CapabilityDescriptor, CapabilityRegistry, DecisionAction,
    Objective, UnifiedBrain, EvidenceRecord,
)
from dw_engine.brain.governance import AuthorityPolicy
from dw_engine.brain.objectives import ObjectiveEngine, ObjectiveState
from dw_engine.brain.orchestration import CapabilityOrchestrator
from dw_engine.runtime import Runtime, RuntimeConfig


class BrainGovernanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "target"
        self.root.mkdir()
        (self.root / "README.md").write_text("# fixture\\n", encoding="utf-8")
        self.runtime = Runtime(RuntimeConfig(self.root, Path(self.temp.name) / "memory.sqlite3"))
        self.brain = UnifiedBrain(self.runtime)

    def tearDown(self):
        self.temp.cleanup()

    def test_default_registry_describes_specialists_without_executing_them(self):
        names = {item["name"] for item in self.brain.capabilities}
        self.assertIn("repository_intelligence", names)
        self.assertIn("quality_assurance", names)
        self.assertIn("autonomy_governance", names)
        self.assertIn("state_reconciliation", names)
        self.assertIn("checkpoint_management", names)
        self.assertIn("objective_management", names)
        self.assertIn("control_cycle", names)
        self.assertIn("review_coverage", names)
        health = {item["name"]: item["healthy"] for item in self.brain.orchestrator.health_report()}
        from dw_engine.networking import networking_status
        self.assertEqual(networking_status()["research_available"], health["internet_research"])
        self.assertTrue(all(value for name, value in health.items() if name != "internet_research"))

    def test_internet_research_is_bound_only_when_gateway_configured(self):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {
            "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
            "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
            "DW_TERMINAL_INSTALLATION_TOKEN": "test-token-value-that-is-long-enough-123456",
        }):
            with patch.object(Runtime, "search_public_information", return_value={
                "query": "http protocol", "results": [{"title": "HTTP", "extract": "Protocol", "url": "https://en.wikipedia.org/wiki/HTTP"}],
            }):
                runtime = Runtime(RuntimeConfig(self.root, Path(self.temp.name) / "network-memory.sqlite3"))
                result = runtime.brain.invoke(
                    "internet_research", "search_public_information",
                    query="http protocol", limit=1,
                )
                self.assertTrue(result.success)
                self.assertEqual("HTTP", result.output["results"][0]["title"])
            with patch.object(Runtime, "read_public_source", return_value={
                "url": "https://en.wikipedia.org/wiki/HTTP",
                "title": "HTTP",
                "text": "A full bounded source extract describing the Hypertext Transfer Protocol.",
            }):
                runtime = Runtime(RuntimeConfig(self.root, Path(self.temp.name) / "network-read-memory.sqlite3"))
                read_result = runtime.brain.invoke(
                    "internet_research", "read_public_source",
                    url="https://en.wikipedia.org/wiki/HTTP",
                )
                self.assertTrue(read_result.success, read_result.reason)
                self.assertIn("Hypertext Transfer Protocol", read_result.output["text"])

    def test_registry_rejects_duplicate_capability(self):
        registry = CapabilityRegistry()
        item = CapabilityDescriptor("planner", "strategy", ("plan",))
        registry.register(item)
        with self.assertRaises(ValueError):
            registry.register(item)

    def test_objective_validates_identity_and_risk(self):
        self.assertEqual(Objective("mission-1", "Build control plane").id, "mission-1")
        with self.assertRaises(ValueError):
            Objective("bad id", "Invalid")
        with self.assertRaises(ValueError):
            Objective("mission-2", "Invalid risk", risk="extreme")

    def test_observe_collects_repository_and_memory_state(self):
        observation = self.brain.observe()
        self.assertEqual(self.brain.status, BrainStatus.READY)
        self.assertGreaterEqual(observation["inventory_files"], 1)
        self.assertIn("memory_events", observation)
        self.assertEqual(self.runtime.memory.verify(), observation["memory_events"] + 1)

    def test_plan_delegates_to_existing_dependency_planner(self):
        tasks = [Task("second", "Second", depends_on=("first",)), Task("first", "First")]
        planned = self.brain.plan(tasks)
        self.assertEqual([task.id for task in planned], ["first", "second"])
        self.assertEqual(self.brain.status, BrainStatus.READY)

    def test_recovery_decision_respects_bounded_runtime_policy(self):
        decision = self.brain.recover(failure_kind="assertion_failure", attempts=99,
                                      risk="normal", validation_failed=True)
        self.assertEqual(decision.action, DecisionAction.BLOCK)
        self.assertEqual(self.brain.status, BrainStatus.BLOCKED)
        from dw_engine.autonomy import next_state
        self.assertEqual("ready_to_merge", next_state("validating", GateEvidence(validation_passed=True, required_checks_passed=True)))
        self.assertEqual("blocked", next_state("validating", GateEvidence(validation_passed=True, required_checks_passed=False)))
        self.assertEqual("ready_to_merge", next_state("reviewing", GateEvidence(required_checks_passed=True)))

    def test_transition_delegates_to_fail_closed_autonomy_gate(self):
        state = self.brain.transition("queued", GateEvidence(task_authorized=True), risk="normal")
        self.assertEqual(state, "planned")
        blocked = self.brain.transition("planned", GateEvidence(), risk="normal")
        self.assertEqual(blocked, "blocked")
        high_risk = self.brain.transition("queued", GateEvidence(task_authorized=True), risk="critical")
        self.assertEqual(high_risk, "blocked")
        self.assertEqual(self.brain.status, BrainStatus.BLOCKED)

    def test_policy_blocks_self_target_high_risk_paid_merge_and_secrets(self):
        policy = AuthorityPolicy("denzumaru9/dw")
        self.assertFalse(policy.authorize("write", target_repository="denzumaru9/dw")[0])
        self.assertFalse(policy.authorize("write", risk="high")[0])
        self.assertFalse(policy.authorize("paid_resource", estimated_cost=1)[0])
        self.assertFalse(policy.authorize("merge")[0])
        self.assertFalse(policy.authorize("read_secret")[0])
        self.assertFalse(policy.authorize("apply_patch", estimated_cost=float("nan"))[0])
        with self.assertRaises(ValueError):
            AuthorityPolicy("dw", budget_limit=0.01)
        self_edit = AuthorityPolicy("denzumaru9/dw", allow_worker_self_modification=True, owner_approvals=frozenset({"write_worker_repository:denzumaru9/dw"}))
        self.assertFalse(self_edit.authorize("write_worker_repository", target_repository="denzumaru9/dw", target_paths=("dw_engine/brain/governance.py",))[0])
        with self.assertRaises(ValueError):
            AuthorityPolicy("dw", allow_secret_access=True)
        self.assertFalse(AuthorityPolicy("dw", allow_merge=True).authorize("merge")[0])
        self.assertFalse(policy.authorize("apply_patch")[0])
        self.assertTrue(policy.authorize("apply_patch", target_repository="owner/target")[0])

    def test_self_modification_requires_owner_approval_exact_target_and_allowlisted_paths(self):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {"DW_SELF_MODIFICATION_APPROVAL": "OWNER_APPROVED", "DW_SELF_MODIFICATION_PATHS": "dw_engine/*"}):
            policy = AuthorityPolicy.from_environment("denzumaru9/dw")
            self.assertTrue(policy.allow_worker_self_modification)
            self.assertTrue(policy.authorize("write_worker_repository", target_repository="denzumaru9/dw", target_paths=("dw_engine/*",))[0])
            self.assertFalse(policy.authorize("write_worker_repository", target_repository="other/repo", target_paths=("dw_engine/workflow.py",))[0])
            self.assertFalse(policy.authorize("write_worker_repository", target_repository="denzumaru9/dw", target_paths=("dw_engine/brain/governance.py",))[0])
            self.assertFalse(policy.authorize("write_worker_repository", target_repository="denzumaru9/dw", target_paths=("dw_engine/workflow.py",), risk="high")[0])
            self.assertFalse(policy.authorize("merge", target_repository="denzumaru9/dw")[0])
            self.assertFalse(policy.authorize("deploy", target_repository="denzumaru9/dw")[0])
            self.assertFalse(policy.authorize("read_secret", target_repository="denzumaru9/dw")[0])
        with patch.dict(os.environ, {"DW_SELF_MODIFICATION_APPROVAL": "OWNER_APPROVED", "DW_SELF_MODIFICATION_PATHS": "dw_engine/brain/governance.py"}):
            invalid_allowlist = AuthorityPolicy.from_environment("denzumaru9/dw")
            self.assertFalse(invalid_allowlist.allow_worker_self_modification)
            self.assertFalse(invalid_allowlist.authorize("write_worker_repository", target_repository="denzumaru9/dw", target_paths=("dw_engine/workflow.py",))[0])
        with patch.dict(os.environ, {"DW_SELF_MODIFICATION_APPROVAL": "", "DW_SELF_MODIFICATION_PATHS": "dw_engine/*"}):
            denied = AuthorityPolicy.from_environment("denzumaru9/dw")
            self.assertFalse(denied.allow_worker_self_modification)
            self.assertFalse(denied.authorize("write_worker_repository", target_repository="denzumaru9/dw", target_paths=("dw_engine/workflow.py",))[0])

    def test_objective_graph_rejects_missing_and_cycles(self):
        with self.assertRaises(ValueError):
            ObjectiveEngine([Objective("a", "A", depends_on=("missing",))])
        with self.assertRaises(ValueError):
            ObjectiveEngine([Objective("a", "A", depends_on=("b",)),
                             Objective("b", "B", depends_on=("a",))])

    def test_objective_acceptance_requires_evidence_and_dependencies(self):
        verifier = lambda item: (
            item.source == "ci://run/1" and item.verifier == "ci" and item.sha256 == "a" * 64
        )
        engine = ObjectiveEngine(
            [Objective("a", "A", acceptance=("test-pass",)),
             Objective("b", "B", depends_on=("a",))],
            evidence_verifier=verifier,
        )
        with self.assertRaises(ValueError):
            engine.activate("b")
        with self.assertRaises(ValueError):
            engine.accept("a", [EvidenceRecord("test-pass", "ci://run/1", "a" * 64, "ci")])
        engine.activate("a")
        with self.assertRaises(ValueError):
            engine.accept("a", [])
        engine.accept("a", [EvidenceRecord("test-pass", "ci://run/1", "a" * 64, "ci")])
        self.assertEqual(engine.ready()[0].objective.id, "b")

    def test_objective_acceptance_blocks_without_trusted_verifier(self):
        engine = ObjectiveEngine([Objective("a", "A", acceptance=("test-pass",))])
        engine.activate("a")
        evidence = [EvidenceRecord("test-pass", "ci://run/1", "a" * 64, "ci")]
        with self.assertRaisesRegex(ValueError, "No trusted evidence verifier"):
            engine.accept("a", evidence)

    def test_capability_health_reports_unbound_handlers(self):
        registry = CapabilityRegistry()
        registry.register(CapabilityDescriptor("sample", "test", ("one", "two")))
        orchestrator = CapabilityOrchestrator(registry, AuthorityPolicy("dw/repo"))
        self.assertFalse(orchestrator.health_report()[0]["healthy"])
        orchestrator.bind("sample", "one", lambda: "ok")
        health = orchestrator.health_report()[0]
        self.assertFalse(health["healthy"])
        self.assertEqual(health["unbound_operations"], ["two"])
        orchestrator.bind("sample", "two", lambda: "ok")
        self.assertTrue(orchestrator.health_report()[0]["healthy"])

    def test_objective_task_links_are_planned_only_when_active(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "target"
            root.mkdir()
            (root / "README.md").write_text("# fixture\\n", encoding="utf-8")
            runtime = Runtime(RuntimeConfig(root, Path(tmp) / "memory.sqlite3"))
            brain = UnifiedBrain(runtime)
            brain.add_objectives([Objective("mission", "Mission", task_ids=("second", "first"))])
            tasks = [Task("second", "Second", depends_on=("first",)), Task("first", "First")]
            with self.assertRaises(ValueError):
                brain.plan_objective_tasks("mission", tasks)
            brain.activate_objective("mission")
            planned = brain.plan_objective_tasks("mission", tasks)
            self.assertEqual([item.id for item in planned], ["first", "second"])

    def test_orchestrator_requires_binding_and_policy(self):
        registry = CapabilityRegistry()
        registry.register(CapabilityDescriptor("calc", "test", ("sum",)))
        orchestrator = CapabilityOrchestrator(registry, AuthorityPolicy("dw/repo"))
        self.assertFalse(orchestrator.invoke("calc", "sum").success)
        orchestrator.bind("calc", "sum", lambda a, b: a + b)
        result = orchestrator.invoke("calc", "sum", a=2, b=3)
        self.assertTrue(result.success)
        self.assertEqual(result.output, 5)
        denied = orchestrator.invoke("calc", "sum", risk="critical", a=2, b=3)
        self.assertFalse(denied.success)

    def test_empty_objective_set_does_not_claim_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "target"
            root.mkdir()
            (root / "README.md").write_text("# fixture\\n", encoding="utf-8")
            runtime = Runtime(RuntimeConfig(root, Path(tmp) / "memory.sqlite3"))
            brain = UnifiedBrain(runtime)
            self.assertEqual(brain.decide_next_objective().action, DecisionAction.NEEDS_OWNER)

    def test_brain_decision_is_audited_and_status_maps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "target"
            root.mkdir()
            (root / "README.md").write_text("# fixture\n", encoding="utf-8")
            runtime = Runtime(RuntimeConfig(root, Path(tmp) / "memory.sqlite3"))
            verifier = lambda item: (
                item.source == "ci://run/2" and item.verifier == "ci" and item.sha256 == "b" * 64
            )
            brain = UnifiedBrain(runtime, evidence_verifier=verifier)
            self.assertIs(brain.objective_lifecycle.engine, brain.objectives)
            brain.add_objectives([Objective("first", "First objective")])
            decision = brain.decide_next_objective()
            self.assertEqual(decision.action, DecisionAction.CONTINUE)
            brain.activate_objective("first")
            brain.accept_objective("first", [EvidenceRecord("evidence-recorded", "ci://run/2", "b" * 64, "ci")])
            self.assertEqual(brain.objectives.snapshot()[0]["state"], ObjectiveState.ACCEPTED.value)
            self.assertEqual(brain.status, BrainStatus.READY)
            self.assertGreater(runtime.memory.verify(), 0)
            brain.reconcile()
            brain.checkpoint()
            restored_brain = UnifiedBrain(runtime, evidence_verifier=verifier)
            self.assertIs(restored_brain.objective_lifecycle.engine, restored_brain.objectives)
            restored = restored_brain.restore_checkpoint()
            self.assertIsNotNone(restored)
            self.assertEqual(restored_brain.objectives.snapshot()[0]["id"], "first")
            self.assertEqual(restored_brain.objectives.snapshot()[0]["state"], ObjectiveState.ACCEPTED.value)
            tick = restored_brain.run_cycle()
            self.assertFalse(tick["execution_started"])
            invoked = restored_brain.invoke("engineering_memory", "verify_history")
            self.assertTrue(invoked.success)
            self.assertGreater(invoked.output, 0)



    def test_brain_retrieval_reads_runtime_knowledge_store_database(self):
        import base64
        import os
        from unittest.mock import patch

        marker = "DW-BRAIN-KNOWLEDGE-ROUTING-ACCEPTANCE-481"
        key = bytes(range(32))
        encoded_key = base64.urlsafe_b64encode(key).decode("ascii")
        with patch.dict(os.environ, {
            "DW_KNOWLEDGE_ENCRYPTION_KEY": encoded_key,
            "DW_KNOWLEDGE_OWNER_SCOPE": "local-owner",
            "DW_KNOWLEDGE_DB": "",
        }):
            self.runtime.remember(
                marker,
                category="integration",
                provenance="synthetic Runtime-to-Brain acceptance fixture",
                owner_consented=True,
                tags=("runtime", "brain", "knowledge"),
            )
            result = self.brain.orchestrator.invoke(
                "knowledge_retrieval",
                "retrieve_technical_knowledge",
                task=marker,
            )

        self.assertTrue(result.success, result.reason)
        self.assertIn(marker, result.output)
        self.assertEqual(
            self.runtime.config.memory_path.with_name("knowledge.sqlite3"),
            self.runtime._knowledge_database_path(),
        )

    def test_brain_retrieval_honors_configured_knowledge_database_path(self):
        import base64
        import os
        from unittest.mock import patch

        marker = "DW-BRAIN-CONFIGURED-KNOWLEDGE-PATH-ACCEPTANCE-927"
        key = bytes(range(32))
        encoded_key = base64.urlsafe_b64encode(key).decode("ascii")
        configured_db = Path(self.temp.name) / "configured-state" / "owner-knowledge.sqlite3"
        configured_db.parent.mkdir(mode=0o700)
        with patch.dict(os.environ, {
            "DW_KNOWLEDGE_ENCRYPTION_KEY": encoded_key,
            "DW_KNOWLEDGE_OWNER_SCOPE": "local-owner",
            "DW_KNOWLEDGE_DB": str(configured_db),
        }):
            self.runtime.remember(
                marker,
                category="integration",
                provenance="synthetic configured-path routing fixture",
                owner_consented=True,
                tags=("runtime", "brain", "configured-path"),
            )
            result = self.brain.orchestrator.invoke(
                "knowledge_retrieval",
                "retrieve_technical_knowledge",
                task=marker,
            )
            self.assertEqual(configured_db, self.runtime._knowledge_database_path())

        self.assertTrue(result.success, result.reason)
        self.assertIn(marker, result.output)
        self.assertTrue(configured_db.is_file())



    def test_native_engineering_pipeline_uses_configured_knowledge_database(self):
        import os
        from types import SimpleNamespace
        from unittest.mock import patch

        configured_db = Path(self.temp.name) / "custom-state" / "knowledge.sqlite3"
        configured_db.parent.mkdir(mode=0o700)
        captured = {}

        def pipeline(*args, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                status="blocked",
                stages=(),
                draft=SimpleNamespace(status="blocked", plan_order=()),
                to_dict=lambda: {"status": "blocked", "stages": {}},
            )

        with patch.dict(os.environ, {"DW_KNOWLEDGE_DB": str(configured_db)}), \
             patch("dw_engine.native_pipeline.prepare_native_engineering_pipeline", side_effect=pipeline), \
             patch.object(self.brain.orchestrator, "invoke", return_value=SimpleNamespace(success=True, output="")):
            self.runtime.prepare_native_engineering(
                "inspect configured knowledge path",
                "original source snapshot",
                expected_source_commit_sha="a" * 40,
                expected_base_sha256="b" * 64,
            )

        self.assertEqual(configured_db, captured["db_path"])


    def test_owner_priority_requires_verified_identity_and_preserves_policy_gates(self):
        policy = AuthorityPolicy("denzumaru9/dw")
        self.assertFalse(policy.authorize_owner_task(
            owner_authenticated=False, operation="read",
        )[0])
        self.assertFalse(policy.authorize_owner_task(
            owner_authenticated=1, operation="read",
        )[0])
        self.assertTrue(policy.authorize_owner_task(
            owner_authenticated=True, operation="read",
        )[0])
        self.assertFalse(policy.authorize_owner_task(
            owner_authenticated=True, operation="paid_resource", estimated_cost=1,
        )[0])
        self.assertFalse(policy.authorize_owner_task(
            owner_authenticated=True, operation="read", risk="critical",
        )[0])
        self.assertFalse(policy.authorize_owner_task(
            owner_authenticated=True, operation="read_secret",
        )[0])

    def test_owner_orchestration_sets_priority_only_after_trusted_policy_and_handler(self):
        registry = CapabilityRegistry()
        registry.register(CapabilityDescriptor("sample", "test", ("read",)))
        orchestrator = CapabilityOrchestrator(registry, AuthorityPolicy("dw/repo"))
        unauthenticated = orchestrator.invoke_owner_request(
            "sample", "read", owner_authenticated=False, value="blocked",
        )
        self.assertFalse(unauthenticated.success)
        self.assertEqual(unauthenticated.priority, 0)
        orchestrator.bind("sample", "read", lambda value: value)
        accepted = orchestrator.invoke_owner_request(
            "sample", "read", owner_authenticated=True, value="owner-task",
        )
        self.assertTrue(accepted.success, accepted.reason)
        self.assertEqual(accepted.output, "owner-task")
        self.assertEqual(accepted.priority, 100)
        critical = orchestrator.invoke_owner_request(
            "sample", "read", owner_authenticated=True, risk="critical", value="blocked",
        )
        self.assertFalse(critical.success)
        self.assertEqual(critical.priority, 0)
        paid = orchestrator.invoke_owner_request(
            "sample", "read", owner_authenticated=True, estimated_cost=0.01, value="blocked",
        )
        self.assertFalse(paid.success)
        self.assertEqual(paid.priority, 0)
        unbound = CapabilityOrchestrator(registry, AuthorityPolicy("dw/repo"))
        self.assertFalse(unbound.invoke_owner_request(
            "sample", "read", owner_authenticated=True, value="blocked",
        ).success)

if __name__ == "__main__":
    unittest.main()
