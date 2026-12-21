import hashlib
import json
import unittest
import uuid

from dw_engine.memory_sync_contracts import (
    CURRENT_SCHEMA_VERSION,
    SyncContractError,
    canonical_json,
    create_event_envelope,
    validate_event_envelope,
)


class MemorySyncContractTests(unittest.TestCase):
    def test_canonical_json_is_stable_across_key_order(self):
        self.assertEqual(canonical_json({"b": 2, "a": 1}), canonical_json({"a": 1, "b": 2}))

    def test_event_envelope_has_stable_identity_and_digest(self):
        event_id = str(uuid.uuid4())
        event = create_event_envelope(
            event_id=event_id,
            installation_id="install-01",
            local_sequence=1,
            event_type="engineering_task",
            payload={"task_id": "task-01", "status": "completed"},
        )
        self.assertEqual(event_id, event["event_id"])
        self.assertEqual(CURRENT_SCHEMA_VERSION, event["schema_version"])
        self.assertEqual(
            hashlib.sha256(canonical_json({k: v for k, v in event.items() if k != "digest"}).encode()).hexdigest(),
            event["digest"],
        )
        self.assertIsNone(validate_event_envelope(event))

    def test_retry_with_same_identity_and_content_is_deterministic(self):
        args = dict(
            event_id="00000000-0000-4000-8000-000000000001",
            installation_id="install-01",
            local_sequence=7,
            event_type="validation_result",
            payload={"task_id": "task-01", "passed": True, "check_id": "check-unit"},
        )
        self.assertEqual(create_event_envelope(**args), create_event_envelope(**args))

    def test_rejects_invalid_identity_and_sequence(self):
        with self.assertRaises(SyncContractError):
            create_event_envelope(
                event_id="not-a-uuid",
                installation_id="install-01",
                local_sequence=0,
                event_type="engineering_task",
                payload={"task_id": "task-01", "status": "completed"},
            )

    def test_rejects_unknown_schema_and_tampered_digest(self):
        event = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000002",
            installation_id="install-01",
            local_sequence=1,
            event_type="engineering_task",
            payload={"task_id": "task-01", "status": "completed"},
        )
        incompatible = dict(event, schema_version=CURRENT_SCHEMA_VERSION + 1)
        with self.assertRaises(SyncContractError):
            validate_event_envelope(incompatible)
        boolean_version = dict(event, schema_version=True)
        with self.assertRaises(SyncContractError):
            validate_event_envelope(boolean_version)
        tampered = dict(event, payload={"task_id": "task-02", "status": "completed"})
        with self.assertRaises(SyncContractError):
            validate_event_envelope(tampered)

    def test_rejects_boolean_or_out_of_range_task_phase(self):
        for phase in (True, 31, -1):
            with self.subTest(phase=phase), self.assertRaises(SyncContractError):
                create_event_envelope(
                    event_id=str(uuid.uuid4()),
                    installation_id="install-01",
                    local_sequence=1,
                    event_type="engineering_task",
                    payload={"task_id": "task-01", "status": "completed", "phase": phase},
                )

    def test_rejects_secrets_and_arbitrary_file_content(self):
        forbidden = [
            {"task_id": "task-01", "api_key": "secret"},
            {"task_id": "task-01", "file_content": "source code"},
            {"task_id": "task-01", "environment": {"TOKEN": "secret"}},
        ]
        for payload in forbidden:
            with self.subTest(payload=payload), self.assertRaises(SyncContractError):
                create_event_envelope(
                    event_id=str(uuid.uuid4()),
                    installation_id="install-01",
                    local_sequence=1,
                    event_type="engineering_task",
                    payload=payload,
                )

    def test_rejects_oversized_and_non_object_payloads(self):
        for payload in ("not-an-object", {"task_id": "task-" + "x" * 20000, "status": "completed"}):
            with self.subTest(payload_type=type(payload).__name__), self.assertRaises(SyncContractError):
                create_event_envelope(
                    event_id=str(uuid.uuid4()),
                    installation_id="install-01",
                    local_sequence=1,
                    event_type="engineering_task",
                    payload=payload,
                )


if __name__ == "__main__":
    unittest.main()
