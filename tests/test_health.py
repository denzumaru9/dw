import sqlite3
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


    def test_media_readiness_uses_detected_local_runtime_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            report = build_local_health_report(
                root, MemoryStub(root / "memory.sqlite3"),
                inference_status={"configured": False, "endpoint_disclosed": False, "external_fallback": False},
                media_status={
                    "backend_policy": "local_only",
                    "network_fallback": False,
                    "automatic_model_download": False,
                    "capabilities": {
                        "pdf_text_extraction": {"status": "READY", "runtime": "pypdf"},
                        "image_ocr": {"status": "BLOCKED", "runtime": "Pillow + Tesseract"},
                        "speech_to_text": {"status": "BLOCKED", "runtime": "FFmpeg + whisper.cpp + local model"},
                        "local_vision_understanding": {"status": "CONFIGURED", "runtime": "Pillow + loopback model"},
                    },
                },
            )
        media = report["checks"]["media_processing"]
        self.assertEqual("partial", media["status"])
        self.assertEqual(1, media["ready_capabilities"])
        self.assertEqual(1, media["configured_capabilities"])
        self.assertEqual(2, media["blocked_capabilities"])
        self.assertFalse(media["network_fallback"])
        self.assertFalse(media["automatic_model_download"])
        self.assertIn("modality-specific acceptance", media["note"])

    def test_media_readiness_is_explicit_when_not_probed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            report = build_local_health_report(
                root, MemoryStub(root / "memory.sqlite3"),
                inference_status={"configured": False, "endpoint_disclosed": False, "external_fallback": False},
            )
        self.assertEqual("not_probed", report["checks"]["media_processing"]["status"])

    def test_task_ledger_summary_is_read_only_and_aggregate_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            ledger = root / "task-ledger.sqlite3"
            with sqlite3.connect(ledger) as db:
                db.execute("CREATE TABLE tasks (task_id TEXT, status TEXT)")
                db.executemany(
                    "INSERT INTO tasks(task_id,status) VALUES(?,?)",
                    [("one", "queued"), ("two", "completed"), ("three", "blocked")],
                )
            report = build_local_health_report(
                root, MemoryStub(root / "memory.sqlite3"),
                inference_status={"configured": False, "endpoint_disclosed": False, "external_fallback": False},
                task_ledger_path=ledger,
            )
        summary = report["checks"]["task_ledger"]
        self.assertEqual(summary["status"], "pass")
        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["active"], 1)
        self.assertEqual(summary["attention_required"], 1)
        self.assertEqual(summary["terminal"], 1)
        self.assertNotIn("tasks", summary)
        self.assertNotIn("task_id", summary)

    def test_missing_task_ledger_is_not_created_by_health_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            ledger = root / "not-created.sqlite3"
            report = build_local_health_report(
                root, MemoryStub(root / "memory.sqlite3"),
                inference_status={"configured": False, "endpoint_disclosed": False, "external_fallback": False},
                task_ledger_path=ledger,
            )
            self.assertEqual(report["checks"]["task_ledger"]["status"], "not_created")
            self.assertFalse(ledger.exists())
