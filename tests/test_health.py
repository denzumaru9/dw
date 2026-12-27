import tempfile
import unittest
from pathlib import Path

from dw_engine.health import build_local_health_report


class MemoryStub:
    def __init__(self, path, fail=False):
        self.path = path
        self.fail = fail

    def verify(self):
        if self.fail:
            raise ValueError("integrity")
        return 7


class LocalHealthTests(unittest.TestCase):
    def test_unconfigured_inference_is_not_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            memory_path = root / "memory.sqlite3"
            memory_path.write_text("fixture", encoding="utf-8")
            memory_path.chmod(0o600)
            report = build_local_health_report(
                root, MemoryStub(memory_path),
                inference_status={"configured": False, "endpoint_disclosed": False, "external_fallback": False},
                state_paths=(memory_path,),
            )
            self.assertEqual("not_ready", report["overall_status"])
            self.assertEqual("not_probed", report["checks"]["local_inference_process_health"])
            self.assertEqual("local_only_no_network_or_cloudflare_observability", report["scope"])

    def test_journal_integrity_failure_degrades_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            report = build_local_health_report(
                root, MemoryStub(root / "memory.sqlite3", fail=True),
                inference_status={"configured": True, "endpoint_disclosed": False, "external_fallback": False},
            )
            self.assertEqual("degraded", report["overall_status"])

    def test_insecure_state_file_degrades_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            state_file = root / "memory.sqlite3"
            state_file.write_text("fixture", encoding="utf-8")
            state_file.chmod(0o644)
            report = build_local_health_report(
                root, MemoryStub(state_file),
                inference_status={"configured": True, "endpoint_disclosed": False, "external_fallback": False},
                state_paths=(state_file,),
            )
            self.assertEqual("degraded", report["overall_status"])

    def test_symlink_state_path_is_reported_as_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            target = root / "target"
            target.write_text("fixture", encoding="utf-8")
            link = root / "memory-link.sqlite3"
            link.symlink_to(root / "missing-target")
            report = build_local_health_report(
                root, MemoryStub(target),
                inference_status={"configured": True, "endpoint_disclosed": False, "external_fallback": False},
                state_paths=(link,),
            )
            self.assertEqual("degraded", report["overall_status"])
            self.assertEqual("failed_symlink", report["checks"]["state_files_permissions"]["memory-link.sqlite3"])


    def test_capability_binding_health_is_reported_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            report = build_local_health_report(
                root, MemoryStub(root / "memory.sqlite3"),
                inference_status={"configured": False, "endpoint_disclosed": False, "external_fallback": False},
                capability_health=(
                    {"name": "runtime", "available": True, "healthy": True, "unbound_operations": []},
                    {"name": "planning", "available": True, "healthy": False, "unbound_operations": ["plan"]},
                ),
            )
        bindings = report["checks"]["brain_capability_bindings"]
        self.assertEqual(bindings["status"], "partial")
        self.assertEqual(bindings["registered"], 2)
        self.assertEqual(bindings["fully_bound"], 1)
        self.assertEqual(bindings["unbound_operations"], 1)
        self.assertEqual(report["overall_status"], "not_ready")
