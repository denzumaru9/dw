from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dw_engine.identity import get_identity, identity_fingerprint, record_identity
from dw_engine.memory import EngineeringMemory
from dw_engine.runtime import Runtime, RuntimeConfig
from dw_engine.contracts import Task
from dw_engine.execution import ExecutionDenied, execute_task_patches
from dw_engine.patches import FilePatch, sha256_text


class IdentityContractTests(unittest.TestCase):
    def test_identity_is_stable_and_separates_dw_from_encep(self):
        identity = get_identity()
        self.assertEqual(identity["id"], "dw")
        self.assertEqual(identity["name"], "DW")
        self.assertEqual(identity["full_name"], "Deterministic Worker")
        self.assertNotEqual(identity["id"], identity["parent_system"].lower())
        self.assertIn("must not claim to be ENCEP", identity["relationship"]["boundary"])
        self.assertTrue(identity["purpose"])
        self.assertTrue(identity["principles"])
        self.assertTrue(identity["responsibilities"])
        self.assertTrue(identity["authority"]["write"])
        self.assertEqual(len(identity_fingerprint()), 64)

    def test_identity_copy_cannot_mutate_canonical_contract(self):
        first = get_identity()
        first["name"] = "ENCEP"
        self.assertEqual(get_identity()["name"], "DW")

    def test_identity_record_is_idempotent_per_fingerprint(self):
        with tempfile.TemporaryDirectory() as directory:
            memory = EngineeringMemory(Path(directory) / "memory.sqlite")
            fingerprint = record_identity(memory)
            self.assertEqual(record_identity(memory), fingerprint)
            events = [e for e in memory.events() if e["kind"] == "dw_identity_established"]
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]["payload"]["fingerprint"], fingerprint)
            self.assertEqual(memory.verify(), 1)

    def test_secret_path_writes_are_denied_even_when_task_allows_them(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            secret = root / ".env"
            secret.write_text("TOKEN=do-not-touch", encoding="utf-8")
            task = Task(id="secret-write", title="secret write", allowed_paths=(".env",))
            patch = FilePatch(".env", sha256_text(secret.read_text(encoding="utf-8")), "TOKEN=changed")
            with self.assertRaises(ExecutionDenied):
                execute_task_patches(root, task, [patch])
            self.assertEqual(secret.read_text(encoding="utf-8"), "TOKEN=do-not-touch")

    def test_identity_contract_is_owner_controlled(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            identity_file = root / "dw_engine" / "identity.py"
            identity_file.parent.mkdir(parents=True)
            identity_file.write_text("IDENTITY = {}", encoding="utf-8")
            task = Task(id="identity-edit", title="identity edit", allowed_paths=("dw_engine/identity.py",))
            patch = FilePatch("dw_engine/identity.py", sha256_text(identity_file.read_text(encoding="utf-8")), "IDENTITY = {\"name\": \"ENCEP\"}")
            with self.assertRaises(ExecutionDenied):
                execute_task_patches(root, task, [patch])
            self.assertEqual(identity_file.read_text(encoding="utf-8"), "IDENTITY = {}")

    def test_runtime_exposes_and_records_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = Runtime(RuntimeConfig(root, root / ".dw" / "memory.sqlite"))
            self.assertEqual(runtime.identity["id"], "dw")
            exposed = runtime.identity
            exposed["name"] = "ENCEP"
            self.assertEqual(runtime.identity["name"], "DW")
            self.assertEqual(runtime.identity_fingerprint, identity_fingerprint())
            self.assertEqual(runtime.memory.verify(), 1)
            runtime.record_development("identity_contract_added", {"component": "identity"})
            events = runtime.memory.events()
            self.assertEqual(events[-1]["kind"], "dw_development_milestone")
            self.assertEqual(events[-1]["payload"]["event"], "identity_contract_added")


if __name__ == "__main__":
    unittest.main()
