import sqlite3
import tempfile
import unittest
from pathlib import Path

from dw_engine.memory import EngineeringMemory, MemoryIntegrityError
from dw_engine.memory_sync_contracts import canonical_json, create_event_envelope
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


    def repair_payload(self, **overrides):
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
        payload.update(overrides)
        return payload

    def repair_event(self, event_id, installation, sequence, payload):
        return create_event_envelope(
            event_id=event_id,
            installation_id=installation,
            local_sequence=sequence,
            event_type="verified_repair_pattern",
            payload=payload,
        )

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
        self.assertEqual([], result["events"])
        self.assertEqual(0, result["duplicates"])
        self.assertEqual(1, len(result["quarantined"]))
        self.assertEqual({"event_id_sequence_conflict"}, {item["reason"] for item in result["quarantined"]})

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
        self.assertEqual([], result["events"])
        self.assertEqual(2, len(result["quarantined"]))
        self.assertEqual({"event_id_conflict"}, {item["reason"] for item in result["quarantined"]})
        self.assertEqual({}, result["tasks"])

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


    def test_distinct_verified_repair_patterns_are_all_preserved(self):
        first = self.repair_payload()
        second = self.repair_payload(repair_fingerprint="c" * 64, topic="runtime")
        events = [
            self.repair_event("00000000-0000-4000-8000-000000000091", "install-a", 1, first),
            self.repair_event("00000000-0000-4000-8000-000000000092", "install-b", 1, second),
        ]
        result = self.merger.merge_events([self.record(i + 91, event) for i, event in enumerate(events)])
        self.assertEqual([first, second], result["verified_repair_patterns"])

    def test_repair_pattern_projection_is_independent_of_arrival_order(self):
        first = self.repair_payload()
        second = self.repair_payload(repair_fingerprint="c" * 64, topic="runtime")
        events = [
            self.repair_event("00000000-0000-4000-8000-000000000093", "install-a", 1, first),
            self.repair_event("00000000-0000-4000-8000-000000000094", "install-b", 1, second),
        ]
        forward = self.merger.merge_events([self.record(93, events[0]), self.record(94, events[1])])
        reverse = self.merger.merge_events([self.record(94, events[1]), self.record(93, events[0])])
        self.assertEqual(forward["verified_repair_patterns"], reverse["verified_repair_patterns"])

    def test_duplicate_patterns_across_three_installations_are_collapsed_once(self):
        payload = self.repair_payload()
        events = [
            self.repair_event("00000000-0000-4000-8000-000000000095", "install-a", 1, payload),
            self.repair_event("00000000-0000-4000-8000-000000000096", "install-b", 1, payload),
            self.repair_event("00000000-0000-4000-8000-000000000097", "install-c", 1, payload),
        ]
        result = self.merger.merge_events([self.record(i + 95, event) for i, event in enumerate(events)])
        self.assertEqual([payload], result["verified_repair_patterns"])
        self.assertEqual(3, len(result["events"]))

    def test_repair_pattern_metadata_fields_are_preserved_exactly(self):
        payload = self.repair_payload(
            language="kotlin",
            topic="architecture",
            failure_class="quality_gate",
            resolution_class="manual_fix_passed",
            verified_checks=7,
        )
        event = self.repair_event(
            "00000000-0000-4000-8000-000000000098", "install-a", 1, payload
        )
        result = self.merger.merge_events([self.record(98, event)])
        self.assertEqual(payload, result["verified_repair_patterns"][0])

    def test_repair_pattern_event_summary_exposes_only_envelope_metadata(self):
        payload = self.repair_payload()
        event = self.repair_event(
            "00000000-0000-4000-8000-000000000099", "install-a", 1, payload
        )
        result = self.merger.merge_events([self.record(99, event)])
        self.assertEqual(
            {
                "event_id", "event_type", "installation_id",
                "local_sequence", "server_sequence",
            },
            set(result["events"][0]),
        )
        self.assertEqual("verified_repair_pattern", result["events"][0]["event_type"])
        self.assertNotIn("payload", result["events"][0])

    def test_mixed_repair_pattern_and_task_events_preserve_both_projections(self):
        payload = self.repair_payload()
        repair = self.repair_event(
            "00000000-0000-4000-8000-000000000101", "install-a", 1, payload
        )
        task = self.event(
            "00000000-0000-4000-8000-000000000102", "install-a", 2, "completed"
        )
        result = self.merger.merge_events([
            self.record(101, repair), self.record(102, task)
        ])
        self.assertEqual([payload], result["verified_repair_patterns"])
        self.assertEqual("completed", result["tasks"]["task-shared"]["status"])

    def test_repair_only_batch_has_no_unrelated_conflicts_or_quarantine(self):
        event = self.repair_event(
            "00000000-0000-4000-8000-000000000103",
            "install-a", 1, self.repair_payload()
        )
        result = self.merger.merge_events([self.record(103, event)])
        self.assertEqual([], result["conflicts"])
        self.assertEqual([], result["quarantined"])
        self.assertEqual({}, result["tasks"])
        self.assertEqual({}, result["validations"])
        self.assertEqual({}, result["phases"])
        self.assertEqual([], result["decisions"])

    def test_merge_does_not_mutate_verified_repair_payload(self):
        payload = self.repair_payload()
        original = dict(payload)
        event = self.repair_event(
            "00000000-0000-4000-8000-000000000104", "install-a", 1, payload
        )
        self.merger.merge_events([self.record(104, event)])
        self.assertEqual(original, payload)

    def test_repair_pattern_deduplication_uses_complete_canonical_payload(self):
        base = self.repair_payload()
        changed = self.repair_payload(verified_checks=4)
        events = [
            self.repair_event("00000000-0000-4000-8000-000000000105", "install-a", 1, base),
            self.repair_event("00000000-0000-4000-8000-000000000106", "install-b", 1, changed),
        ]
        result = self.merger.merge_events([self.record(105, events[0]), self.record(106, events[1])])
        self.assertEqual(2, len(result["verified_repair_patterns"]))
        self.assertEqual(sorted([canonical_json(base), canonical_json(changed)]), sorted(canonical_json(item) for item in result["verified_repair_patterns"]))



    def test_event_id_digest_conflict_quarantines_both_arrival_orders(self):
        original = self.event("00000000-0000-4000-8000-000000000201", "install-a", 1, "completed")
        changed = self.event("00000000-0000-4000-8000-000000000201", "install-a", 1, "blocked")
        forward = self.merger.merge_events([self.record(201, original), self.record(202, changed)])
        reverse = self.merger.merge_events([self.record(202, changed), self.record(201, original)])
        self.assertEqual([], forward["events"])
        self.assertEqual([], reverse["events"])
        self.assertEqual(forward["quarantined"], reverse["quarantined"])
        self.assertEqual(2, len(forward["quarantined"]))

    def test_event_id_sequence_conflict_quarantines_all_copies_in_any_order(self):
        event = self.event("00000000-0000-4000-8000-000000000202", "install-a", 1, "completed")
        records = [self.record(203, event), self.record(204, event)]
        forward = self.merger.merge_events(records)
        reverse = self.merger.merge_events(list(reversed(records)))
        self.assertEqual([], forward["events"])
        self.assertEqual(forward["quarantined"], reverse["quarantined"])
        self.assertEqual(1, len(forward["quarantined"]))

    def test_identical_replay_at_same_server_sequence_keeps_one_and_counts_duplicates(self):
        event = self.event("00000000-0000-4000-8000-000000000203", "install-a", 1, "completed")
        result = self.merger.merge_events([self.record(205, event)] * 4)
        self.assertEqual(1, len(result["events"]))
        self.assertEqual(3, result["duplicates"])
        self.assertEqual([], result["quarantined"])

    def test_local_sequence_collision_quarantines_both_events_in_any_order(self):
        left = self.event("00000000-0000-4000-8000-000000000204", "install-a", 1, "completed")
        right = self.event("00000000-0000-4000-8000-000000000205", "install-a", 1, "blocked")
        records = [self.record(206, left), self.record(207, right)]
        forward = self.merger.merge_events(records)
        reverse = self.merger.merge_events(list(reversed(records)))
        self.assertEqual([], forward["events"])
        self.assertEqual(forward["quarantined"], reverse["quarantined"])
        self.assertEqual({"local_sequence_conflict"}, {item["reason"] for item in forward["quarantined"]})

    def test_server_sequence_collision_quarantines_both_events_in_any_order(self):
        left = self.event("00000000-0000-4000-8000-000000000206", "install-a", 1, "completed")
        right = self.event("00000000-0000-4000-8000-000000000207", "install-b", 1, "blocked")
        records = [self.record(208, left), self.record(208, right)]
        forward = self.merger.merge_events(records)
        reverse = self.merger.merge_events(list(reversed(records)))
        self.assertEqual([], forward["events"])
        self.assertEqual(forward["quarantined"], reverse["quarantined"])
        self.assertEqual({"server_sequence_conflict"}, {item["reason"] for item in forward["quarantined"]})

    def test_overlapping_local_and_server_collisions_never_admit_a_winner(self):
        left = self.event("00000000-0000-4000-8000-000000000208", "install-a", 1, "completed")
        local_peer = self.event("00000000-0000-4000-8000-000000000209", "install-a", 1, "blocked")
        server_peer = self.event("00000000-0000-4000-8000-000000000210", "install-b", 1, "planned")
        records = [self.record(209, left), self.record(210, local_peer), self.record(209, server_peer)]
        result = self.merger.merge_events(records)
        self.assertEqual([], result["events"])
        self.assertEqual(4, len(result["quarantined"]))
        self.assertEqual({}, result["tasks"])

    def test_three_way_event_id_conflict_quarantines_every_variant(self):
        event_id = "00000000-0000-4000-8000-000000000211"
        a = self.event(event_id, "install-a", 1, "completed")
        b = self.event(event_id, "install-a", 1, "blocked")
        c = self.event(event_id, "install-a", 1, "planned")
        records = [self.record(211, a), self.record(212, b), self.record(213, c)]
        forward = self.merger.merge_events(records)
        reverse = self.merger.merge_events(list(reversed(records)))
        self.assertEqual([], forward["events"])
        self.assertEqual(3, len(forward["quarantined"]))
        self.assertEqual(forward["quarantined"], reverse["quarantined"])

    def test_valid_independent_event_survives_unrelated_identity_collision(self):
        bad_a = self.event("00000000-0000-4000-8000-000000000212", "install-a", 1, "completed")
        bad_b = self.event("00000000-0000-4000-8000-000000000212", "install-a", 1, "blocked")
        good = self.event("00000000-0000-4000-8000-000000000213", "install-b", 1, "planned")
        result = self.merger.merge_events([
            self.record(214, bad_a), self.record(215, bad_b), self.record(216, good)
        ])
        self.assertEqual([good["event_id"]], [item["event_id"] for item in result["events"]])
        self.assertEqual("planned", result["tasks"]["task-shared"]["status"])
        self.assertEqual(2, len(result["quarantined"]))

    def test_conflicting_duplicate_records_are_never_exposed_in_event_summaries(self):
        first = self.event("00000000-0000-4000-8000-000000000214", "install-a", 1, "completed")
        second = self.event("00000000-0000-4000-8000-000000000214", "install-a", 1, "blocked")
        result = self.merger.merge_events([self.record(217, first), self.record(218, second)])
        exposed_ids = {item["event_id"] for item in result["events"]}
        quarantined_ids = {item["event_id"] for item in result["quarantined"]}
        self.assertNotIn(first["event_id"], exposed_ids)
        self.assertIn(first["event_id"], quarantined_ids)

    def test_quarantine_metadata_for_conflict_contains_no_payload_fields(self):
        first = self.event("00000000-0000-4000-8000-000000000215", "install-a", 1, "completed")
        second = self.event("00000000-0000-4000-8000-000000000215", "install-a", 1, "blocked")
        result = self.merger.merge_events([self.record(219, first), self.record(220, second)])
        for item in result["quarantined"]:
            self.assertEqual(
                {"quarantine_id", "event_id", "schema_version", "payload_digest", "server_sequence", "reason"},
                set(item),
            )
            self.assertNotIn("payload", item)

    def test_conflict_record_survives_reopen_and_replay_without_payload(self):
        left = self.event(
            "00000000-0000-4000-8000-000000000217", "install-a", 1, "completed"
        )
        right = self.event(
            "00000000-0000-4000-8000-000000000218", "install-b", 1, "blocked"
        )
        records = [self.record(223, left), self.record(224, right)]
        self.merger.merge_events(records)
        first = self.merger.conflict_records(limit=10)
        self.assertEqual(1, len(first))
        self.assertEqual("open", first[0]["status"])
        self.assertNotIn("payload", first[0])
        self.assertNotIn("payload", first[0]["values"])

        reopened = MemoryEventMerger(EngineeringMemory(self.path))
        persisted_before_replay = reopened.conflict_records(limit=10)
        self.assertEqual(1, len(persisted_before_replay))
        self.assertEqual(first[0]["conflict_id"], persisted_before_replay[0]["conflict_id"])
        self.assertEqual(first[0]["first_seen"], persisted_before_replay[0]["first_seen"])
        self.assertEqual("open", persisted_before_replay[0]["status"])
        self.assertNotIn("payload", persisted_before_replay[0])
        self.assertNotIn("payload", persisted_before_replay[0]["values"])

        reopened.merge_events(list(reversed(records)))
        after = reopened.conflict_records(limit=10)
        self.assertEqual(1, len(after))
        self.assertEqual(first[0]["conflict_id"], after[0]["conflict_id"])
        self.assertEqual(first[0]["first_seen"], after[0]["first_seen"])
        self.assertGreaterEqual(after[0]["last_seen"], first[0]["last_seen"])
        self.assertEqual("open", after[0]["status"])
        self.assertNotIn("payload", after[0])

    def test_same_event_replay_conflict_is_idempotently_quarantined_in_storage(self):
        first = self.event("00000000-0000-4000-8000-000000000216", "install-a", 1, "completed")
        second = self.event("00000000-0000-4000-8000-000000000216", "install-a", 1, "blocked")
        records = [self.record(221, first), self.record(222, second)]
        self.merger.merge_events(records)
        self.merger.merge_events(list(reversed(records)))
        stored = self.merger.quarantine_records(limit=20)
        matching = [item for item in stored if item["event_id"] == first["event_id"]]
        self.assertEqual(2, len(matching))
        self.assertEqual({"event_id_conflict"}, {item["reason"] for item in matching})


if __name__ == "__main__":
    unittest.main()
