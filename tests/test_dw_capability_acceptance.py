"""Capability acceptance: distinguish deterministic DW-native work from model output.

Run with:
    python -m unittest discover -s tests -p 'test_dw_capability_acceptance.py' -v

These tests do not claim independent language reasoning. Conversation output is
provided by a test double and is explicitly classified as model-assisted.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dw_engine.contracts import Task
from dw_engine.conversation import ConversationEngine
from dw_engine.planning import PlanningError, plan_tasks
from dw_engine.problem_analysis import ProblemRequirement, analyze_problem
from dw_engine.recovery import classify_recovery
from dw_engine.runtime import Runtime, RuntimeConfig
from dw_engine.task_ledger import TaskLedger
from dw_engine.terminal import TerminalMailbox


class DWNativeCapabilityAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self._knowledge_key_env = patch.dict(
            "os.environ",
            {"DW_KNOWLEDGE_ENCRYPTION_KEY": "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="},
        )
        self._knowledge_key_env.start()
        self.addCleanup(self._knowledge_key_env.stop)

    def test_dependency_planning_is_native_deterministic_and_rejects_cycles(self):
        tasks = [
            Task("publish", "Publish", depends_on=("validate",)),
            Task("validate", "Validate", depends_on=("build",)),
            Task("build", "Build"),
        ]
        self.assertEqual(
            [item.id for item in plan_tasks(tasks)],
            ["build", "validate", "publish"],
        )
        with self.assertRaises(PlanningError):
            plan_tasks([
                Task("a", "A", depends_on=("b",)),
                Task("b", "B", depends_on=("a",)),
            ])

    def test_structured_problem_decomposition_orders_steps_and_explains_decisions(self):
        analysis = analyze_problem([
            ProblemRequirement("release", "Release", depends_on=("verify",)),
            ProblemRequirement("verify", "Verify", depends_on=("implement",)),
            ProblemRequirement("implement", "Implement"),
        ])
        self.assertTrue(analysis.ready)
        self.assertEqual(analysis.ordered_task_ids, ("implement", "verify", "release"))
        reasons = {item.requirement_id: item.reason for item in analysis.decisions}
        self.assertIn("verify", reasons["release"])
        self.assertIn("implement", reasons["verify"])
        self.assertIn("No declared prerequisites", reasons["implement"])

    def test_native_problem_decisions_are_algorithmic_and_do_not_call_inference(self):
        from dw_engine.native_engine import enforce_native_mode, NativeModeError

        # A native decision must remain available with model calls explicitly forbidden.
        with self.assertRaises(NativeModeError):
            enforce_native_mode(model_call=True)
        analysis = analyze_problem([
            ProblemRequirement("respond", "Respond", depends_on=("understand",)),
            ProblemRequirement("understand", "Understand"),
        ])
        self.assertTrue(analysis.ready)
        self.assertEqual(analysis.ordered_task_ids, ("understand", "respond"))
        self.assertEqual(
            {item.requirement_id: item.reason for item in analysis.decisions}["respond"],
            "Scheduled after declared prerequisites: understand.",
        )

    def test_problem_analysis_detects_only_explicitly_declared_conflicts(self):
        analysis = analyze_problem([
            ProblemRequirement("offline", "Must work offline", conflicts_with=("cloud_only",)),
            ProblemRequirement("cloud_only", "Must require cloud"),
        ])
        self.assertFalse(analysis.ready)
        self.assertEqual(
            [(item.left, item.right) for item in analysis.conflicts],
            [("cloud_only", "offline")],
        )
        # Similar-sounding prose is not treated as a contradiction unless the
        # structured input explicitly declares the relationship.
        no_declared_conflict = analyze_problem([
            ProblemRequirement("a", "Prefer offline operation"),
            ProblemRequirement("b", "May use a cloud gateway"),
        ])
        self.assertTrue(no_declared_conflict.ready)

    def test_problem_analysis_rejects_cycles_and_unknown_conflict_targets(self):
        with self.assertRaises(PlanningError):
            analyze_problem([
                ProblemRequirement("a", "A", depends_on=("b",)),
                ProblemRequirement("b", "B", depends_on=("a",)),
            ])
        with self.assertRaises(ValueError):
            analyze_problem([
                ProblemRequirement("a", "A", conflicts_with=("missing",)),
            ])

    def test_owner_consented_memory_survives_runtime_recreation_and_can_be_forgotten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "repo"
            repo.mkdir()
            state = root / "state"
            state.mkdir(mode=0o700)
            config = RuntimeConfig(repo, state / "engineering-memory.sqlite3")
            first = Runtime(config)
            item_id = first.remember(
                "Owner prefers concise Indonesian explanations.",
                category="communication",
                provenance="explicit owner instruction",
                tags=("language", "style"),
                owner_consented=True,
                retention_days=30,
            )
            self.assertTrue(first.recall_relevant("Indonesian explanations"))
            second = Runtime(config)
            recalled = second.recall_relevant("concise Indonesian")
            self.assertTrue(any(item["id"] == item_id for item in recalled))
            self.assertTrue(second.forget(item_id))
            self.assertFalse(any(
                item["id"] == item_id
                for item in second.recall_relevant("concise Indonesian")
            ))

    def test_memory_refuses_storage_without_explicit_owner_consent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "repo"
            repo.mkdir()
            state = root / "state"
            state.mkdir(mode=0o700)
            runtime = Runtime(RuntimeConfig(repo, state / "engineering-memory.sqlite3"))
            with self.assertRaises(PermissionError):
                runtime.remember(
                    "Store this without consent",
                    category="note",
                    provenance="test",
                    owner_consented=False,
                )

    def test_task_ledger_persists_retry_and_completion_across_instances(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / "state"
            state.mkdir(mode=0o700)
            path = state / "tasks.sqlite3"
            first = TaskLedger(path)
            first.register("capability-task", "capability-idempotency", max_attempts=2)
            self.assertEqual(first.start("capability-task")["status"], "running")
            self.assertEqual(first.fail("capability-task", "transient_io")["status"], "failed")
            self.assertEqual(first.retry("capability-task")["status"], "queued")

            second = TaskLedger(path)
            self.assertEqual(second.start("capability-task")["attempts"], 2)
            completed = second.complete("capability-task", "acceptance://evidence/sha256")
            third = TaskLedger(path)
            restored = third.get("capability-task")
            self.assertEqual(restored["status"], "completed")
            self.assertEqual(restored["evidence_ref"], completed["evidence_ref"])

    def test_recovery_classifies_mechanical_failure_without_unbounded_retry(self):
        first = classify_recovery(
            failure_kind="timeout", attempts=0, risk="normal", evidence_available=True
        )
        exhausted = classify_recovery(
            failure_kind="timeout", attempts=1, risk="normal", evidence_available=True
        )
        protected = classify_recovery(
            failure_kind="protected_path", attempts=0, risk="normal", evidence_available=True
        )
        self.assertEqual(first.action, "repair")
        self.assertTrue(first.retry_allowed)
        self.assertEqual(exhausted.action, "blocked_with_diagnostics")
        self.assertFalse(exhausted.retry_allowed)
        self.assertEqual(protected.action, "escalate")
        self.assertTrue(protected.owner_input_required)


class ModelAssistedBoundaryAcceptanceTests(unittest.TestCase):
    def test_conversation_engine_builds_context_but_test_double_supplies_reasoning(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            state.mkdir(mode=0o700)
            mailbox = TerminalMailbox(state / "mailbox.sqlite3")
            previous = mailbox.send_from_owner("owner-previous", "Saya sedang membangun DW.")
            mailbox.mark_processed(previous["id"])
            mailbox.send_from_dw("reply-previous", "Saya memahami konteks proyek DW.")

            captured = {}

            def test_inference(prompt, **options):
                captured["prompt"] = prompt
                captured["options"] = options
                return "Jawaban dari test double.", "test-double", "not-a-production-model"

            engine = ConversationEngine(infer=test_inference)
            answer = engine.reply(
                mailbox,
                "Apa konteks percakapan kita?",
                knowledge=[{
                    "content": "Proyek ini berfokus pada kemampuan native DW.",
                    "category": "project",
                    "provenance": "owner-consented test fixture",
                }],
            )

            self.assertEqual(answer, "Jawaban dari test double.")
            self.assertIn("Saya sedang membangun DW.", captured["prompt"])
            self.assertIn("Saya memahami konteks proyek DW.", captured["prompt"])
            self.assertIn("kemampuan native DW", captured["prompt"])
            self.assertIn("Apa konteks percakapan kita?", captured["prompt"])
            # This test proves context assembly and the inference boundary only.
            # It does not score or attribute reasoning to DW-native components.
            self.assertEqual(captured["options"].get("json_mode"), False)


if __name__ == "__main__":
    unittest.main()
