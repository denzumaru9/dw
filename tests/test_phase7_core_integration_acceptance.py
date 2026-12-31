"""Phase 7 acceptance: Brain reachability, canonical state ownership and restart recovery."""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from dw_engine.runtime import Runtime, RuntimeConfig
from dw_engine.terminal import TerminalMailbox, TerminalResponder


ROOT = Path(__file__).resolve().parents[1]


class Phase7CoreIntegrationAcceptanceTests(unittest.TestCase):
    def test_capability_inventory_invocation_state_ownership_and_restart_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            state_dir = Path(directory) / "state"
            state_dir.mkdir(mode=0o700)
            config = RuntimeConfig(
                repository=ROOT,
                memory_path=state_dir / "engineering-memory.sqlite3",
            )
            runtime = Runtime(config)

            report = runtime.integration_report()
            registered = {
                item["name"]: item for item in report["capability_inventory"]
            }
            self.assertEqual(report["capability_count"], len(runtime.brain.registry.all()))
            self.assertIn("reasoning_engine", registered)
            self.assertIn("task_lifecycle", registered)
            self.assertIn("brain_objectives", report["state_ownership"])
            self.assertEqual(
                "dw_engine/task_ledger.py",
                report["state_ownership"]["task_lifecycle"],
            )
            for capability in registered.values():
                declared = set(capability["declared_operations"])
                bound = set(capability["bound_operations"])
                unbound = set(capability["unbound_operations"])
                self.assertEqual(declared, bound | unbound)
                self.assertFalse(bound & unbound)

            route = runtime.brain.select_capability_route(
                "Periksa status inference model lokal."
            )
            self.assertEqual("selected", route["status"])
            self.assertEqual("provider_inference", route["capability"])
            self.assertEqual("get_inference_status", route["operation"])
            routed_status = runtime.brain.invoke(
                route["capability"], route["operation"], **route["arguments"]
            )
            self.assertTrue(routed_status.success, routed_status.reason)
            self.assertIsInstance(routed_status.output, dict)

            class CapturingConversation:
                def __init__(self):
                    self.knowledge = []

                def reply(self, mailbox, message, *, knowledge=None):
                    self.knowledge = list(knowledge or [])
                    return "Brain routed specialist response."

            capture = CapturingConversation()
            conversation_result = runtime.brain.invoke(
                "conversation",
                "reply_to_message",
                mailbox=TerminalMailbox(state_dir / "conversation.sqlite3"),
                message="Periksa status inference model lokal.",
                conversation=capture,
            )
            self.assertTrue(conversation_result.success, conversation_result.reason)
            self.assertEqual("Brain routed specialist response.", conversation_result.output)
            tool_result = next(
                item for item in capture.knowledge
                if item.get("category") == "hasil alat read-only"
            )
            self.assertIn("Brain memilih capability provider_inference", tool_result["content"])

            self.assertEqual(
                "no_route",
                runtime.brain.select_capability_route(
                    "Ubah file runtime dan jalankan deployment."
                )["status"],
            )

            # A real deterministic specialist is reached through UnifiedBrain,
            # not called directly by the test.
            reasoning = runtime.brain.invoke(
                "reasoning_engine",
                "engineering_reasoning_protocol",
                task="Explain the root cause and validation criteria.",
                validation_feedback="",
            )
            self.assertTrue(reasoning.success, reasoning.reason)
            self.assertIsInstance(reasoning.output, str)
            self.assertTrue(reasoning.output)

            task_id = "phase7-restart-acceptance"
            registered_task = runtime.brain.invoke(
                "task_lifecycle",
                "register_task",
                task_id=task_id,
                idempotency_key="phase7-restart-acceptance-key",
                risk="normal",
                approval_required=False,
                max_attempts=2,
            )
            self.assertTrue(registered_task.success, registered_task.reason)
            self.assertEqual("queued", registered_task.output["status"])

            started_task = runtime.brain.invoke(
                "task_lifecycle", "start_task", task_id=task_id,
            )
            self.assertTrue(started_task.success, started_task.reason)
            self.assertEqual("running", started_task.output["status"])

            checkpoint = runtime.brain.invoke(
                "checkpoint_management", "create_checkpoint",
            )
            self.assertTrue(checkpoint.success, checkpoint.reason)
            self.assertTrue(checkpoint.output)

            # Simulate an abandoned execution lease, then use the existing
            # fail-closed recovery path. No interrupted work is auto-replayed.
            with sqlite3.connect(runtime.task_ledger.path) as db:
                db.execute(
                    "UPDATE tasks SET updated_at=? WHERE task_id=?",
                    ("2000-01-01T00:00:00+00:00", task_id),
                )
            mailbox = TerminalMailbox(state_dir / "terminal.sqlite3")
            responder = TerminalResponder(mailbox, runtime)
            recovered = responder.startup_recovery
            self.assertEqual([task_id], [item["task_id"] for item in recovered])
            self.assertEqual("failed", recovered[0]["status"])

            restarted = Runtime(config)
            restored_task = restarted.brain.invoke(
                "task_lifecycle", "get_task", task_id=task_id,
            )
            self.assertTrue(restored_task.success, restored_task.reason)
            self.assertEqual("failed", restored_task.output["status"])
            self.assertGreater(restarted.memory.verify(), 0)
            self.assertTrue(any(
                event["kind"] == "unified_brain_checkpoint_restored"
                for event in restarted.memory.events(limit=100)
            ))
            self.assertTrue(any(
                event["kind"] == "interrupted_tasks_recovered"
                for event in restarted.memory.events(limit=100)
            ))


if __name__ == "__main__":
    unittest.main()
