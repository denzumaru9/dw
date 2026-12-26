import sqlite3
import tempfile
import unittest
from pathlib import Path

from dw_engine.memory import EngineeringMemory, MemoryIntegrityError
from dw_engine.memory_sync_contracts import create_event_envelope
from dw_engine.memory_merge import MemoryEventMerger


class MemoryEventMergerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "memory.sqlite"
        self.memory = EngineeringMemory(self.path)
        self.merger = MemoryEventMerger(self.memory)

    def tearDown(self):
        self.temp.cleanup()

    def event(self, event_id, installation, sequence, status):
        return create_event_envelope(
            event_id=event_id,
            installation_id=installation,
            local_sequence=sequence,
            event_type="engineering_task",
            payload={"task_id": "task-shared", "status": status},
        )

    def record(self, server_sequence, envelope):
        return {"server_sequence": server_sequence, "envelope": envelope}

    def test_verified_repair_patterns_are_preserved_and_deduplicated(self):
        payload = {
            "task_id": "task-0123456789abcdef",
            "failure_fingerprint": "a" * 64,
            "repair_fingerprint": "b" * 64,
            "language": "python",
            "topic": "testing",
            "failure_class": "test_assertion",
            "resolution_class": "bounded_repair_passed",
            "verified_checks": 3,
        }
        first = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000081",
            installation_id="install-a",
            local_sequence=1,
            event_type="verified_repair_pattern",
            payload=payload,
        )
        replay = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000082",
            installation_id="install-b",
            local_sequence=1,
            event_type="verified_repair_pattern",
            payload=payload,
        )
        result = self.merger.merge_events([
            self.record(81, first),
            self.record(82, replay),
        ])
        self.assertEqual([payload], result["verified_repair_patterns"])
        self.assertEqual([], result["quarantined"])

    def test_causal_order_uses_installation_sequence_not_arrival_order(self):
        earlier = self.event(
            "00000000-0000-4000-8000-000000000061", "install-a", 1, "planned"
        )
        later = self.event(
            "00000000-0000-4000-8000-000000000062", "install-a", 2, "completed"
        )
        result = self.merger.merge_events([
            self.record(20, later),
            self.record(10, earlier),
        ])
        task = result["tasks"]["task-shared"]
        self.assertEqual("completed", task["status"])
        self.assertFalse(task["conflict"])
        self.assertEqual(sorted([earlier["event_id"], later["event_id"]]), task["event_ids"])

    def test_validation_phase_and_decision_reducers_use_local_causal_order(self):
        events = [
            create_event_envelope(
                event_id="00000000-0000-4000-8000-000000000070",
                installation_id="install-a",
                local_sequence=1,
                event_type="validation_result",
                payload={"task_id": "task-70", "passed": False, "check_id": "check-unit"},
            ),
            create_event_envelope(
                event_id="00000000-0000-4000-8000-000000000071",
                installation_id="install-a",
                local_sequence=2,
                event_type="validation_result",
                payload={"task_id": "task-70", "passed": True, "check_id": "check-unit"},
            ),
            create_event_envelope(
                event_id="00000000-0000-4000-8000-000000000072",
                installation_id="install-a",
                local_sequence=3,
                event_type="phase_acceptance",
                payload={"phase": 11, "status": "pending"},
            ),
            create_event_envelope(
                event_id="00000000-0000-4000-8000-000000000073",
                installation_id="install-a",
                local_sequence=4,
                event_type="phase_acceptance",
                payload={"phase": 11, "status": "accepted"},
            ),
            create_event_envelope(
                event_id="00000000-0000-4000-8000-000000000074",
                installation_id="install-a",
                local_sequence=5,
                event_type="decision",
                payload={"decision_id": "decision-architecture"},
            ),
        ]
        result = self.merger.merge_events([
            self.record(index + 1, event) for index, event in enumerate(events)
        ])
        self.assertTrue(result["validations"]["task-70:check-unit"]["passed"])
        self.assertEqual("accepted", result["phases"]["11"]["status"])
        self.assertEqual(["decision-architecture"], result["decisions"])
        self.assertEqual([], result["conflicts"])

    def test_concurrent_cross_installation_updates_are_retained_as_conflict(self):
        left = self.event(
            "00000000-0000-4000-8000-000000000063", "install-a", 1, "completed"
        )
        right = self.event(
            "00000000-0000-4000-8000-000000000064", "install-b", 1, "blocked"
        )
        result = self.merger.merge_events([
            self.record(11, left),
            self.record(12, right),
        ])
        task = result["tasks"]["task-shared"]
        self.assertIsNone(task["status"])
        self.assertTrue(task["conflict"])
        self.assertEqual(
            sorted([left["event_id"], right["event_id"]]),
            task["event_ids"],
        )
        self.assertEqual(1, len(result["conflicts"]))
        stored = self.merger.conflict_records()
        self.assertEqual(1, len(stored))
        self.assertEqual("task-shared", stored[0]["entity_id"])
        with sqlite3.connect(self.path) as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(sync_conflicts)")}
        self.assertNotIn("payload", columns)
        self.merger.merge_events([
            self.record(11, left),
            self.record(12, right),
        ])
        self.assertEqual(1, len(self.merger.conflict_records()))

    def test_identical_event_replay_is_deduplicated_without_losing_history(self):
        event = self.event(
            "00000000-0000-4000-8000-000000000065", "install-a", 1, "completed"
        )
        result = self.merger.merge_events([
            self.record(30, event),
            self.record(30, event),
        ])
        self.assertEqual(1, result["duplicates"])
        self.assertEqual(1, len(result["events"]))
        self.assertFalse(result["tasks"]["task-shared"]["conflict"])

    def test_same_event_id_at_different_server_sequence_is_quarantined(self):
        event = self.event(
            "00000000-0000-4000-8000-000000000069", "install-a", 1, "completed"
        )
        result = self.merger.merge_events([
            self.record(31, event),
            self.record(32, event),
        ])
        self.assertEqual(1, len(result["events"]))
        self.assertEqual(0, result["duplicates"])
        self.assertEqual("event_id_sequence_conflict", result["quarantined"][0]["reason"])

    def test_unknown_schema_is_quarantined_as_metadata_only(self):
        event = self.event(
            "00000000-0000-4000-8000-000000000066", "install-a", 1, "completed"
        )
        unknown = dict(event, schema_version=2)
        result = self.merger.merge_events([self.record(40, unknown)])
        self.assertEqual(1, len(result["quarantined"]))
        self.assertEqual("unsupported_schema", result["quarantined"][0]["reason"])
        self.assertEqual(40, result["quarantined"][0]["server_sequence"])
        stored = self.merger.quarantine_records()
        self.assertEqual(1, len(stored))
        self.assertNotIn("payload", stored[0])
        with sqlite3.connect(self.path) as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(sync_quarantine)")}
        self.assertNotIn("envelope", columns)
        self.assertNotIn("payload", columns)

    def test_same_event_id_with_different_digest_is_quarantined(self):
        original = self.event(
            "00000000-0000-4000-8000-000000000067", "install-a", 1, "completed"
        )
        changed = self.event(
            "00000000-0000-4000-8000-000000000067", "install-a", 1, "blocked"
        )
        result = self.merger.merge_events([
            self.record(50, original),
            self.record(51, changed),
        ])
        self.assertEqual(1, len(result["events"]))
        self.assertEqual("event_id_conflict", result["quarantined"][0]["reason"])
        self.assertEqual(1, len(result["tasks"]["task-shared"]["event_ids"]))

    def test_hash_chain_failure_blocks_merge_and_quarantine_writes(self):
        self.memory.append("existing", {"value": "original"})
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE events SET payload=? WHERE seq=1", ('{"value":"tampered"}',))
        event = self.event(
            "00000000-0000-4000-8000-000000000068", "install-a", 1, "completed"
        )
        with self.assertRaises(MemoryIntegrityError):
            self.merger.merge_events([self.record(60, event)])
        self.assertEqual([], self.merger.quarantine_records())
        self.assertEqual([], self.merger.conflict_records())


if __name__ == "__main__":
    unittest.main()
