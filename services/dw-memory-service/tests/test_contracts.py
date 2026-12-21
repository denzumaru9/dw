import unittest

from dw_memory_service.contracts import (
    SyncContractError,
    canonical_json,
    validate_event_envelope,
)


class ServiceEventContractTests(unittest.TestCase):
    def test_matches_local_python_canonical_digest_fixture(self):
        envelope = {
            "schema_version": 1,
            "event_id": "00000000-0000-4000-8000-000000000101",
            "installation_id": "install-01",
            "local_sequence": 1,
            "event_type": "engineering_task",
            "payload": {"task_id": "task-01", "status": "completed"},
            "digest": "7e31b7db5cacd230704ebcb97280400bc6e0fc3d86cb8266ae9aa831f8d231bf",
        }
        validate_event_envelope(envelope)

    def test_rejects_unknown_schema_sensitive_fields_and_tampering(self):
        base = {
            "schema_version": 1,
            "event_id": "00000000-0000-4000-8000-000000000101",
            "installation_id": "install-01",
            "local_sequence": 1,
            "event_type": "engineering_task",
            "payload": {"task_id": "task-01", "status": "completed"},
        }
        import hashlib
        digest = hashlib.sha256(canonical_json(base).encode("utf-8")).hexdigest()
        envelope = {**base, "digest": digest}
        with self.assertRaises(SyncContractError):
            validate_event_envelope({**envelope, "schema_version": 2})
        with self.assertRaises(SyncContractError):
            validate_event_envelope({**envelope, "digest": "0" * 64})
        unsafe = {**base, "payload": {"task_id": "task-01", "status": "completed", "source_code": "private"}}
        unsafe_digest = hashlib.sha256(canonical_json(unsafe).encode("utf-8")).hexdigest()
        with self.assertRaises(SyncContractError):
            validate_event_envelope({**unsafe, "digest": unsafe_digest})


if __name__ == "__main__":
    unittest.main()
