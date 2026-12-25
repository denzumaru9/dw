"""One-scenario acceptance for instruction, ledger, memory, learning and recovery continuity.

The native pipeline remains proposal-only. This test proves it reaches the real
benchmark-evaluation gate and that the gate rejects missing run evidence. The
sync provider is a deterministic fake; no hosted writes or model calls occur.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from dw_engine.memory import EngineeringMemory
from dw_engine.memory_outbox import MemorySyncOutbox
from dw_engine.memory_sync import MemorySync
from dw_engine.memory_sync_contracts import CURRENT_SCHEMA_VERSION, create_event_envelope
from dw_engine.runtime import Runtime, RuntimeConfig
from dw_engine.verified_learning_sync import enqueue_verified_repair_pattern


ROOT = Path(__file__).resolve().parents[1]


class _AcceptanceSyncClient:
    def __init__(self, remote_event):
        self.remote_event = remote_event
        self.uploaded = []
        self.sent_remote = False

    def sync_state(self):
        return {
            "schema_version": CURRENT_SCHEMA_VERSION,
            "tombstone_through_server_sequence": 0,
        }

    def upload_batch(self, events):
        self.uploaded.extend(events)
        return {
            "accepted": [
                {"event_id": item["event_id"], "server_sequence": 100 + index}
                for index, item in enumerate(events)
            ],
            "rejected": [],
        }

    def fetch_events(self, *, after, limit):
        if not self.sent_remote and self.remote_event["server_sequence"] > after:
            self.sent_remote = True
            return {
                "events": [self.remote_event],
                "next_cursor": self.remote_event["server_sequence"],
                "has_more": False,
                "tombstone_through_server_sequence": 0,
            }
        return {
            "events": [],
            "next_cursor": after,
            "has_more": False,
            "tombstone_through_server_sequence": 0,
        }


class RepositoryLifecycleContinuityAcceptanceTests(unittest.TestCase):
    def test_instruction_evaluation_memory_learning_ledger_and_recovery_survive_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / "state"
            state.mkdir(mode=0o700)
            config = RuntimeConfig(repository=ROOT, memory_path=state / "memory.sqlite3")
            runtime = Runtime(config)

            commit = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
                timeout=10,
            ).stdout.strip()
            self.assertRegex(commit, r"^[a-f0-9]{40}$")
            request = (
                "Implement a Python function named add_numbers that adds two numbers "
                "in tests/_dw_repository_acceptance.py"
            )
            proposal = runtime.prepare_native_engineering(
                request,
                "",
                expected_source_commit_sha=commit,
                expected_base_sha256=hashlib.sha256(b"").hexdigest(),
                task_id="native-acceptance-01",
            )
            self.assertEqual("ready_for_review", proposal["draft"]["status"])
            self.assertTrue(proposal["draft"]["generated_source"])
            self.assertEqual("queued", proposal["continuity"]["task_ledger"]["status"])
            self.assertFalse(proposal["continuity"]["completion_claimed"])

            suite_payload = json.loads(
                (ROOT / "benchmarks/dw_native_v1/suite.json").read_text(encoding="utf-8")
            )
            evaluation = runtime.brain.orchestrator.invoke(
                "native_engineering",
                "evaluate_capability_runs",
                suite_payload=suite_payload,
                bundles=[],
                expected_track="dw_native",
            )
            self.assertFalse(evaluation.success)
            self.assertIn("run", evaluation.reason.lower())

            failed_source = "def add_numbers(a, b):\n    return a - b\n"
            repaired_source = "def add_numbers(a, b):\n    return a + b\n"

            def checks_pass(source):
                namespace = {}
                exec(compile(source, "<repair-fixture>", "exec"), namespace)
                return (
                    namespace["add_numbers"](2, 3) == 5
                    and namespace["add_numbers"](-1, 4) == 3
                )

            self.assertFalse(checks_pass(failed_source))
            self.assertTrue(checks_pass(repaired_source))
            failure_fingerprint = hashlib.sha256(failed_source.encode("utf-8")).hexdigest()
            repair_fingerprint = hashlib.sha256(repaired_source.encode("utf-8")).hexdigest()
            runtime.memory.append("pipeline_repair_result", {
                "task_id": "fixture-repair-01",
                "attempt": 1,
                "changed_paths": ["tests/test_repository_lifecycle_acceptance.py"],
                "validation_passed": True,
                "quality_passed": True,
                "failure_fingerprint": failure_fingerprint,
                "repair_fingerprint": repair_fingerprint,
            })
            self.assertTrue(enqueue_verified_repair_pattern(
                runtime.memory,
                installation_id="dw-ci-acceptance",
                task_id="fixture-repair-01",
                failure_fingerprint=failure_fingerprint,
                repair_fingerprint=repair_fingerprint,
                changed_paths=["tests/test_repository_lifecycle_acceptance.py"],
                failed_checks=["unittest assertion"],
                verified_checks=2,
                task_title="verified test repair fixture",
            ))

            remote_envelope = create_event_envelope(
                event_id="00000000-0000-4000-8000-000000000901",
                installation_id="remote-acceptance",
                local_sequence=1,
                event_type="verified_repair_pattern",
                payload={
                    "task_id": "task-remote-acceptance",
                    "failure_fingerprint": "c" * 64,
                    "repair_fingerprint": "d" * 64,
                    "language": "python",
                    "topic": "testing",
                    "failure_class": "test_assertion",
                    "resolution_class": "bounded_repair_passed",
                    "verified_checks": 2,
                },
            )
            client = _AcceptanceSyncClient({
                "server_sequence": 1,
                "envelope": remote_envelope,
            })
            sync = MemorySync(
                MemorySyncOutbox(runtime.memory),
                client,
                installation_id="dw-ci-acceptance",
            )
            sync_result = sync.run_once()
            self.assertEqual(1, sync_result["uploaded"])
            self.assertEqual(1, sync_result["downloaded"])
            self.assertEqual(1, len(client.uploaded))

            interrupted_id = "interrupted-acceptance-01"
            runtime.task_ledger.register(interrupted_id, "idem-interrupted-acceptance")
            runtime.task_ledger.start(interrupted_id)
            with runtime.task_ledger._connect() as db:
                db.execute(
                    "UPDATE tasks SET updated_at=? WHERE task_id=?",
                    ("2000-01-01T00:00:00+00:00", interrupted_id),
                )
            recovered = runtime.recover_interrupted_tasks(stale_after_seconds=1)
            self.assertEqual([interrupted_id], [item["task_id"] for item in recovered])
            self.assertEqual("failed", recovered[0]["status"])

            restarted = Runtime(config)
            self.assertGreater(restarted.memory.verify(), 0)
            self.assertEqual(
                "queued", restarted.task_ledger.get("native-acceptance-01")["status"]
            )
            self.assertEqual(
                "failed", restarted.task_ledger.get(interrupted_id)["status"]
            )
            learning = restarted.brain.orchestrator.invoke(
                "engineering_memory",
                "get_verified_learning_context",
                limit=12,
                max_chars=3000,
            )
            self.assertTrue(learning.success)
            self.assertIn("pipeline_repair_result", learning.output)
            self.assertIn("hosted_verified_repair_pattern", learning.output)
            self.assertTrue(any(
                event["kind"] == "interrupted_tasks_recovered"
                for event in restarted.memory.events(limit=100)
            ))


if __name__ == "__main__":
    unittest.main()
