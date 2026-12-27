"""Cross-language golden fixture checks for the Android Phone-First Core."""
from __future__ import annotations

import tempfile
import xml.etree.ElementTree as ET
import unittest
from datetime import datetime, timezone
from pathlib import Path

from dw_engine.task_ledger import TaskLedger, _RETRYABLE_ERROR_KINDS

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "android/app/src/test/resources/phone_first_contracts.properties"


def _properties(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or not key.strip():
            raise AssertionError(f"Malformed Phone-First fixture line: {raw!r}")
        values[key.strip()] = value.strip()
    return values


class PhoneFirstGoldenFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = _properties(FIXTURE)

    def test_retryable_failure_kinds_match_python_task_ledger(self):
        self.assertEqual(
            set(self.fixture["failure.retryable"].split(",")),
            set(_RETRYABLE_ERROR_KINDS),
        )

    def test_python_task_ledger_accepts_every_shared_risk_value(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = TaskLedger(Path(directory) / "phone-first.db")
            for index, risk in enumerate(self.fixture["task.risks"].split(",")):
                record = ledger.register(f"fixture-{index}", f"fixture-idem-{index}", risk=risk)
                self.assertEqual(risk, record["risk"])

    def test_android_core_service_is_private_and_process_local(self):
        manifest = ET.parse(ROOT / "android/app/src/main/AndroidManifest.xml").getroot()
        android_ns = "{http://schemas.android.com/apk/res/android}"
        services = [item for item in manifest.iter("service") if item.get(android_ns + "name") == ".DwCoreService"]
        self.assertEqual(1, len(services))
        self.assertEqual("false", services[0].get(android_ns + "exported"))
        source = (ROOT / "android/app/src/main/java/id/dw/terminal/DwCoreService.kt").read_text(encoding="utf-8")
        self.assertIn("DwCoreRuntime(applicationContext)", source)
        self.assertIn("runtime?.close()", source)
        self.assertNotIn("TerminalApi", source)
        self.assertNotIn("OkHttpClient", source)

    def test_unimplemented_device_features_do_not_request_permissions(self):
        manifest = ET.parse(ROOT / "android/app/src/main/AndroidManifest.xml").getroot()
        android_ns = "{http://schemas.android.com/apk/res/android}"
        permissions = {item.get(android_ns + "name") for item in manifest.findall("uses-permission")}
        for unused in (
            "android.permission.CAMERA",
            "android.permission.RECORD_AUDIO",
            "android.permission.ACCESS_FINE_LOCATION",
            "android.permission.ACCESS_COARSE_LOCATION",
            "android.permission.READ_EXTERNAL_STORAGE",
        ):
            self.assertNotIn(unused, permissions)
        self.assertIn("android.permission.POST_NOTIFICATIONS", permissions)
        device_access = (ROOT / "android/app/src/main/java/id/dw/terminal/DeviceAccessActivity.kt").read_text(encoding="utf-8")
        self.assertIn("RequestPermission()", device_access)
        self.assertIn("notificationPermission.launch", device_access)
        main_activity = (ROOT / "android/app/src/main/java/id/dw/terminal/MainActivity.kt").read_text(encoding="utf-8")
        self.assertNotIn("POST_NOTIFICATIONS", main_activity)
        self.assertNotIn("RequestPermission()", main_activity)

    def test_python_task_ledger_enforces_shared_retry_budget(self):
        maximum = int(self.fixture["task.max_attempts"])
        with tempfile.TemporaryDirectory() as directory:
            ledger = TaskLedger(Path(directory) / "retry-budget.db")
            record = ledger.register(
                "retry-valid", "retry-valid-idem", max_attempts=maximum
            )
            self.assertEqual(maximum, record["max_attempts"])
            for invalid in (0, maximum + 1):
                with self.subTest(max_attempts=invalid), self.assertRaises(ValueError):
                    ledger.register(
                        f"retry-invalid-{invalid}",
                        f"retry-invalid-idem-{invalid}",
                        max_attempts=invalid,
                    )

    def test_python_task_ledger_restores_every_shared_state_value(self):
        now = datetime.now(timezone.utc).isoformat()
        states = self.fixture["task.states"].split(",")
        for index, state in enumerate(states):
            with self.subTest(state=state), tempfile.TemporaryDirectory() as directory:
                ledger = TaskLedger(Path(directory) / "phone-first.db")
                snapshot = {
                    "schema_version": 1,
                    "tasks": [{
                        "task_id": f"fixture-{index}",
                        "idempotency_key": f"fixture-idem-{index}",
                        "risk": "normal",
                        "approval_required": False,
                        "approval_ref_hash": None,
                        "status": state,
                        "attempts": 0,
                        "max_attempts": 2,
                        "last_error_kind": None,
                        "evidence_ref": None,
                        "created_at": now,
                        "updated_at": now,
                    }],
                }
                result = ledger.restore_snapshot(snapshot)
                self.assertEqual(1, result["restored"])


if __name__ == "__main__":
    unittest.main()
