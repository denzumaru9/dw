import tempfile
import unittest
from pathlib import Path

from dw_engine.memory import EngineeringMemory
from dw_engine.memory_outbox import MemorySyncOutbox
from dw_engine.memory_sync_client import SyncClientError
from dw_engine.memory_sync_contracts import CURRENT_SCHEMA_VERSION, create_event_envelope
from dw_engine.memory_sync import MemorySync


class FakeSyncClient:
    def __init__(self, pages=None, *, upload_error=None, schema_version=CURRENT_SCHEMA_VERSION, tombstone_cutoff=0):
        self.pages = list(pages or [])
        self.upload_error = upload_error
        self.schema_version = schema_version
        self.tombstone_cutoff = tombstone_cutoff
        self.uploaded_batches = []
        self.fetch_calls = 0
        self.state_calls = 0

    def sync_state(self):
        self.state_calls += 1
        if self.schema_version != CURRENT_SCHEMA_VERSION:
            raise SyncClientError("Unsupported schema.")
        return {"schema_version": self.schema_version, "tombstone_through_server_sequence": self.tombstone_cutoff}

    def upload_batch(self, events):
        self.uploaded_batches.append(events)
        if self.upload_error:
            raise self.upload_error
        return {
            "accepted": [{
                "event_id": events[0]["event_id"],
                "server_sequence": 101,
            }],
            "rejected": [
                {"event_id": event["event_id"], "code": "policy_rejected"}
                for event in events[1:]
            ],
        }

    def fetch_events(self, *, after, limit):
        self.fetch_calls += 1
        if not self.pages:
            return {
                "events": [],
                "next_cursor": after,
                "has_more": False,
                "tombstone_through_server_sequence": self.tombstone_cutoff,
            }
        page = self.pages.pop(0)
        page.setdefault("tombstone_through_server_sequence", self.tombstone_cutoff)
        return page


class MemorySyncOrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "memory.sqlite"
        self.memory = EngineeringMemory(self.path)
        self.outbox = MemorySyncOutbox(self.memory)
        self.events = [
            create_event_envelope(
                event_id=f"00000000-0000-4000-8000-00000000004{i}",
                installation_id="install-01",
                local_sequence=i + 1,
                event_type="engineering_task",
                payload={"task_id": f"task-4{i}", "status": "completed"},
            )
            for i in range(2)
        ]
        for event in self.events:
            self.outbox.enqueue(event)

    def tearDown(self):
        self.temp.cleanup()

    def test_default_page_size_matches_gateway_and_rejects_oversized_pages(self):
        client = FakeSyncClient()
        sync = MemorySync(self.outbox, client, installation_id="install-01")
        self.assertEqual(50, sync.page_size)
        with self.assertRaises(ValueError):
            MemorySync(self.outbox, client, installation_id="install-01", page_size=51)

    def test_tombstone_cutoff_blocks_sync_even_when_local_cursor_is_ahead(self):
        remote = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000058",
            installation_id="install-remote",
            local_sequence=1,
            event_type="engineering_task",
            payload={"task_id": "task-58", "status": "completed"},
        )
        self.outbox.apply_download_batch(
            "install-01",
            [{"server_sequence": 20, "envelope": remote}],
            expected_cursor=0,
            new_cursor=20,
        )
        client = FakeSyncClient(tombstone_cutoff=12)
        sync = MemorySync(self.outbox, client, installation_id="install-01")
        result = sync.run_once()
        self.assertTrue(result["tombstone_reconciliation_required"])
        self.assertEqual(12, result["tombstone_through_server_sequence"])
        self.assertEqual(20, result["download_cursor"])
        self.assertEqual([], client.uploaded_batches)
        self.assertEqual(0, client.fetch_calls)
        self.assertEqual({"pending": 2, "uploaded": 0}, self.outbox.status())

    def test_sync_resumes_only_after_owner_confirms_exact_tombstone_cutoff(self):
        client = FakeSyncClient(tombstone_cutoff=7)
        blocked = MemorySync(self.outbox, client, installation_id="install-01").run_once()
        self.assertTrue(blocked["tombstone_reconciliation_required"])
        self.assertEqual([], client.uploaded_batches)
        self.outbox.reconcile_tombstone("install-01", through_server_sequence=7)
        resumed = MemorySync(self.outbox, client, installation_id="install-01").run_once()
        self.assertFalse(resumed["tombstone_reconciliation_required"])
        self.assertEqual(1, resumed["uploaded"])
        self.assertEqual(7, resumed["download_cursor"])

    def test_sync_rechecks_tombstone_cutoff_on_each_download_page(self):
        remote = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000059",
            installation_id="install-remote",
            local_sequence=1,
            event_type="engineering_task",
            payload={"task_id": "task-59", "status": "completed"},
        )
        client = FakeSyncClient(pages=[{
            "events": [{"server_sequence": 8, "envelope": remote}],
            "next_cursor": 8,
            "has_more": False,
            "tombstone_through_server_sequence": 8,
        }], tombstone_cutoff=0)
        result = MemorySync(self.outbox, client, installation_id="install-01").run_once()
        self.assertTrue(result["tombstone_reconciliation_required"])
        self.assertEqual(8, result["tombstone_through_server_sequence"])
        self.assertEqual(0, result["download_cursor"])
        self.assertEqual([], self.outbox.active_downloaded_events("install-01"))

    def test_sync_fails_closed_if_hosted_tombstone_cutoff_regresses(self):
        self.outbox.reconcile_tombstone("install-01", through_server_sequence=8)
        client = FakeSyncClient(tombstone_cutoff=7)
        with self.assertRaises(SyncClientError):
            MemorySync(self.outbox, client, installation_id="install-01").run_once()
        self.assertEqual([], client.uploaded_batches)

    def test_run_once_is_explicit_uploads_and_applies_download_pages(self):
        remote_events = [
            create_event_envelope(
                event_id="00000000-0000-4000-8000-000000000050",
                installation_id="install-remote",
                local_sequence=1,
                event_type="engineering_task",
                payload={"task_id": "task-50", "status": "completed"},
            ),
            create_event_envelope(
                event_id="00000000-0000-4000-8000-000000000051",
                installation_id="install-remote",
                local_sequence=2,
                event_type="engineering_task",
                payload={"task_id": "task-51", "status": "completed"},
            ),
        ]
        client = FakeSyncClient(pages=[
            {
                "events": [{"server_sequence": 1, "envelope": remote_events[0]}],
                "next_cursor": 1,
                "has_more": True,
            },
            {
                "events": [{"server_sequence": 2, "envelope": remote_events[1]}],
                "next_cursor": 2,
                "has_more": False,
            },
        ])
        sync = MemorySync(self.outbox, client, installation_id="install-01")
        self.assertEqual([], client.uploaded_batches)
        self.assertEqual(0, client.state_calls)

        result = sync.run_once()

        self.assertEqual(1, client.state_calls)
        self.assertEqual([self.events], client.uploaded_batches)
        self.assertEqual(2, client.fetch_calls)
        self.assertEqual(1, result["uploaded"])
        self.assertEqual(1, result["rejected"])
        self.assertEqual(2, result["downloaded"])
        self.assertEqual(2, result["download_cursor"])
        self.assertEqual({"pending": 1, "uploaded": 1}, self.outbox.status())
        self.assertEqual(4, self.memory.verify())

    def test_upload_acknowledgement_rejects_malformed_submitted_batch(self):
        malformed_batches = [
            None,
            [],
            [{"event_id": []}],
            [{"event_id": "event-1"}, {"event_id": "event-1"}],
            [{"event_id": 1}],
            [None],
        ]
        for submitted in malformed_batches:
            with self.subTest(submitted=submitted):
                with self.assertRaises(SyncClientError):
                    MemorySync._validate_upload_acknowledgement(
                        {"accepted": [], "rejected": []}, submitted
                    )

    def test_malformed_upload_acknowledgement_cannot_partially_mark_outbox(self):
        class MalformedAcknowledgementClient(FakeSyncClient):
            def upload_batch(self, events):
                self.uploaded_batches.append(events)
                return {
                    "accepted": [
                        {"event_id": events[0]["event_id"], "server_sequence": 101},
                        {"event_id": "00000000-0000-4000-8000-000000000099", "server_sequence": 102},
                    ],
                    "rejected": [],
                }

        client = MalformedAcknowledgementClient()
        sync = MemorySync(self.outbox, client, installation_id="install-01")

        with self.assertRaises(SyncClientError):
            sync.run_once()

        self.assertEqual({ "pending": 2, "uploaded": 0 }, self.outbox.status())
        self.assertEqual(0, client.fetch_calls)

    def test_network_failure_leaves_outbox_pending_and_local_memory_available(self):
        client = FakeSyncClient(upload_error=TimeoutError("temporary"))
        sync = MemorySync(self.outbox, client, installation_id="install-01")
        with self.assertRaises(TimeoutError):
            sync.run_once()
        self.assertEqual({"pending": 2, "uploaded": 0}, self.outbox.status())
        self.memory.append("offline_local_write", {"ok": True})
        self.assertEqual(3, self.memory.verify())

    def test_schema_incompatibility_blocks_sync_before_any_upload(self):
        client = FakeSyncClient(schema_version=CURRENT_SCHEMA_VERSION + 1)
        sync = MemorySync(self.outbox, client, installation_id="install-01")
        with self.assertRaises(SyncClientError):
            sync.run_once()
        self.assertEqual([], client.uploaded_batches)
        self.assertEqual({"pending": 2, "uploaded": 0}, self.outbox.status())

    def test_run_once_surfaces_cross_installation_conflicts(self):
        left = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000056",
            installation_id="install-left",
            local_sequence=1,
            event_type="engineering_task",
            payload={"task_id": "task-shared", "status": "completed"},
        )
        right = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000057",
            installation_id="install-right",
            local_sequence=1,
            event_type="engineering_task",
            payload={"task_id": "task-shared", "status": "blocked"},
        )
        client = FakeSyncClient(pages=[{
            "events": [
                {"server_sequence": 4, "envelope": left},
                {"server_sequence": 5, "envelope": right},
            ],
            "next_cursor": 5,
            "has_more": False,
        }])
        result = MemorySync(self.outbox, client, installation_id="install-01").run_once()
        self.assertEqual(2, result["downloaded"])
        self.assertEqual(1, len(result["conflicts"]))
        self.assertEqual("engineering_task", result["conflicts"][0]["entity_type"])
        self.assertEqual("task-shared", result["conflicts"][0]["entity_id"])

    def test_unknown_schema_quarantine_stops_cursor_before_unreadable_event(self):
        before = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000053",
            installation_id="install-remote",
            local_sequence=10,
            event_type="engineering_task",
            payload={"task_id": "task-53", "status": "completed"},
        )
        unknown = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000054",
            installation_id="install-remote",
            local_sequence=11,
            event_type="engineering_task",
            payload={"task_id": "task-54", "status": "completed"},
        )
        unknown = dict(unknown, schema_version=CURRENT_SCHEMA_VERSION + 1)
        after = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000055",
            installation_id="install-remote",
            local_sequence=12,
            event_type="engineering_task",
            payload={"task_id": "task-55", "status": "completed"},
        )
        client = FakeSyncClient(pages=[{
            "events": [
                {"server_sequence": 1, "envelope": before},
                {"server_sequence": 2, "envelope": unknown},
                {"server_sequence": 3, "envelope": after},
            ],
            "next_cursor": 3,
            "has_more": False,
        }])
        sync = MemorySync(self.outbox, client, installation_id="install-01")
        result = sync.run_once()
        self.assertEqual(1, result["downloaded"])
        self.assertEqual(1, result["download_cursor"])
        self.assertTrue(result["more_downloads_available"])
        self.assertEqual(1, result["quarantined"])
        quarantine = MemorySyncOutbox(self.memory).status()
        self.assertEqual({"pending": 1, "uploaded": 1}, quarantine)
        from dw_engine.memory_merge import MemoryEventMerger
        records = MemoryEventMerger(self.memory).quarantine_records()
        self.assertEqual("unsupported_schema", records[0]["reason"])
        self.assertNotIn("payload", records[0])

    def test_page_limit_bounds_download_loop(self):
        pages = []
        for i in range(10):
            remote = create_event_envelope(
                event_id=f"00000000-0000-4000-8000-{i + 1:012d}",
                installation_id="install-remote",
                local_sequence=i + 3,
                event_type="engineering_task",
                payload={"task_id": f"task-5{i:02d}", "status": "completed"},
            )
            pages.append({
                "events": [{"server_sequence": i + 1, "envelope": remote}],
                "next_cursor": i + 1,
                "has_more": True,
            })
        client = FakeSyncClient(pages=pages)
        sync = MemorySync(self.outbox, client, installation_id="install-01", max_download_pages=3)
        result = sync.run_once()
        self.assertEqual(3, client.fetch_calls)
        self.assertTrue(result["more_downloads_available"])
        self.assertEqual(3, result["download_cursor"])


if __name__ == "__main__":
    unittest.main()
