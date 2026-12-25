import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from dw_engine.cli import main
from dw_engine.memory import EngineeringMemory
from dw_engine.memory_sync_client import SyncHTTPError


class FakeSyncClient:
    def __init__(self, endpoint, token, *, tombstone_cutoff=0):
        self.endpoint = endpoint
        self.token = token
        self.tombstone_cutoff = tombstone_cutoff
        self.called = False

    def sync_state(self):
        self.called = True
        return {"schema_version": 1, "tombstone_through_server_sequence": self.tombstone_cutoff}

    def upload_batch(self, events):
        return {"accepted": [], "rejected": []}

    def fetch_events(self, *, after, limit):
        return {"events": [], "next_cursor": after, "has_more": False, "tombstone_through_server_sequence": 0}


class RevokedSyncClient:
    def __init__(self, endpoint, token):
        self.token = token

    def sync_state(self):
        raise SyncHTTPError(401)

    def upload_batch(self, events):
        raise AssertionError("upload must not run after revoked credentials")

    def fetch_events(self, *, after, limit):
        raise AssertionError("download must not run after revoked credentials")


class MemorySyncCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "memory.sqlite"
        self.env = {
            "DW_MEMORY_GATEWAY_URL": "https://dw-gateway.example",
            "DW_MEMORY_INSTALLATION_TOKEN": "very-secret-installation-token",
            "DW_MEMORY_INSTALLATION_ID": "install-01",
        }

    def tearDown(self):
        self.temp.cleanup()

    def run_cli(self, args, *, client_factory=None):
        output = io.StringIO()
        with redirect_stdout(output):
            if client_factory is None:
                code = main(args)
            else:
                code = main(args, client_factory=client_factory)
        return code, output.getvalue()

    def test_status_is_read_only_and_never_prints_credentials(self):
        with patch.dict(os.environ, self.env, clear=True):
            code, output = self.run_cli(["memory-sync", "status", "--db", str(self.db)])
        self.assertEqual(0, code)
        self.assertFalse(self.db.exists())
        result = json.loads(output)
        self.assertTrue(result["sync_configured"])
        self.assertEqual("not_initialized", result["local_memory_integrity"])
        self.assertNotIn(self.env["DW_MEMORY_INSTALLATION_TOKEN"], output)

    def test_run_requires_owner_provided_configuration(self):
        called = []
        def factory(*args, **kwargs):
            called.append(True)
            raise AssertionError("client must not be created without credentials")
        with patch.dict(os.environ, {}, clear=True):
            code, output = self.run_cli(
                ["memory-sync", "run", "--db", str(self.db)],
                client_factory=factory,
            )
        self.assertEqual(2, code)
        self.assertEqual([], called)
        self.assertFalse(self.db.exists())
        result = json.loads(output)
        self.assertEqual("missing_sync_configuration", result["error"])

    def test_dry_run_does_not_create_client_or_modify_database(self):
        called = []
        def factory(*args, **kwargs):
            called.append(True)
            raise AssertionError("dry run must not create a network client")
        with patch.dict(os.environ, {}, clear=True):
            code, output = self.run_cli(
                ["memory-sync", "run", "--dry-run", "--db", str(self.db)],
                client_factory=factory,
            )
        self.assertEqual(0, code)
        self.assertEqual([], called)
        self.assertFalse(self.db.exists())
        result = json.loads(output)
        self.assertTrue(result["dry_run"])
        self.assertEqual(0, result["would_upload"])

    def test_run_invokes_sync_only_after_explicit_command(self):
        EngineeringMemory(self.db)
        instances = []
        def factory(endpoint, token):
            client = FakeSyncClient(endpoint, token)
            instances.append(client)
            return client
        with patch.dict(os.environ, self.env, clear=True):
            code, output = self.run_cli(
                ["memory-sync", "run", "--db", str(self.db)],
                client_factory=factory,
            )
        self.assertEqual(0, code)
        self.assertEqual(1, len(instances))
        self.assertTrue(instances[0].called)
        result = json.loads(output)
        self.assertTrue(result["ok"])
        self.assertEqual(0, result["uploaded"])
        self.assertNotIn(self.env["DW_MEMORY_INSTALLATION_TOKEN"], output)

    def test_run_rejects_page_size_above_gateway_contract(self):
        EngineeringMemory(self.db)
        with patch.dict(os.environ, self.env, clear=True):
            code, output = self.run_cli(
                ["memory-sync", "run", "--page-size", "51", "--db", str(self.db)],
                client_factory=FakeSyncClient,
            )
        self.assertEqual(2, code)
        self.assertEqual("memory_sync_failed", json.loads(output)["error"])

    def test_reconcile_tombstone_requires_exact_server_cutoff_confirmation(self):
        EngineeringMemory(self.db)
        with patch.dict(os.environ, self.env, clear=True):
            code, output = self.run_cli(
                ["memory-sync", "reconcile-tombstone", "--confirm-cutoff", "6", "--db", str(self.db)],
                client_factory=lambda endpoint, token: FakeSyncClient(endpoint, token, tombstone_cutoff=7),
            )
        self.assertEqual(2, code)
        self.assertEqual("tombstone_confirmation_mismatch", json.loads(output)["error"])

    def test_reconcile_tombstone_records_owner_confirmed_cutoff(self):
        EngineeringMemory(self.db)
        with patch.dict(os.environ, self.env, clear=True):
            code, output = self.run_cli(
                ["memory-sync", "reconcile-tombstone", "--confirm-cutoff", "7", "--db", str(self.db)],
                client_factory=lambda endpoint, token: FakeSyncClient(endpoint, token, tombstone_cutoff=7),
            )
        result = json.loads(output)
        self.assertEqual(0, code)
        self.assertTrue(result["ok"])
        self.assertEqual(7, result["reconciliation"]["through_server_sequence"])
        self.assertFalse(result["history_physically_deleted"])

    def test_cli_surfaces_tombstone_reconciliation_as_blocked(self):
        EngineeringMemory(self.db)
        def factory(endpoint, token):
            return FakeSyncClient(endpoint, token, tombstone_cutoff=7)
        with patch.dict(os.environ, self.env, clear=True):
            code, output = self.run_cli(
                ["memory-sync", "run", "--db", str(self.db)],
                client_factory=factory,
            )
        result = json.loads(output)
        self.assertEqual(2, code)
        self.assertFalse(result["ok"])
        self.assertTrue(result["tombstone_reconciliation_required"])
        self.assertEqual(7, result["tombstone_through_server_sequence"])
        self.assertEqual(0, result["uploaded"])

    def test_revoked_credential_is_reported_without_leaking_secret(self):
        EngineeringMemory(self.db)
        with patch.dict(os.environ, self.env, clear=True):
            code, output = self.run_cli(
                ["memory-sync", "run", "--db", str(self.db)],
                client_factory=RevokedSyncClient,
            )
        self.assertEqual(2, code)
        result = json.loads(output)
        self.assertEqual("memory_sync_failed", result["error"])
        self.assertEqual(401, result["status_code"])
        self.assertNotIn(self.env["DW_MEMORY_INSTALLATION_TOKEN"], output)

    def test_status_reports_corrupted_chain_without_modifying_database(self):
        memory = EngineeringMemory(self.db)
        memory.append("test", {"value": "original"})
        with __import__("sqlite3").connect(self.db) as db:
            db.execute("UPDATE events SET payload=? WHERE seq=1", ('{"value":"tampered"}',))
        before = self.db.stat().st_mtime_ns
        code, output = self.run_cli(["memory-sync", "status", "--db", str(self.db)])
        self.assertEqual(0, code)
        self.assertEqual(before, self.db.stat().st_mtime_ns)
        self.assertEqual("failed", json.loads(output)["local_memory_integrity"])


if __name__ == "__main__":
    unittest.main()
