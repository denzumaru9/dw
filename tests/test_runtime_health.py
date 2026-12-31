import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dw_engine.runtime import Runtime, RuntimeConfig


class RuntimeKnowledgeHealthPathTests(unittest.TestCase):
    def test_runtime_health_wires_local_multimodal_readiness_into_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            repository = root / "repo"
            repository.mkdir(mode=0o700)
            state = root / "state"
            state.mkdir(mode=0o700)
            runtime = Runtime(RuntimeConfig(repository=repository, memory_path=state / "memory.sqlite3"))
            with patch(
                "dw_engine.runtime.local_runtime_status",
                return_value={"configured": False, "endpoint_disclosed": False, "external_fallback": False},
            ), patch(
                "dw_engine.runtime.multimodal_runtime_status",
                return_value={
                    "backend_policy": "local_only",
                    "network_fallback": False,
                    "automatic_model_download": False,
                    "capabilities": {"pdf_text_extraction": {"status": "READY", "runtime": "pypdf"}},
                },
            ):
                report = runtime.health_report()
            self.assertEqual("ready", report["checks"]["media_processing"]["status"])
            self.assertEqual(1, report["checks"]["media_processing"]["ready_capabilities"])

    def test_health_report_uses_configured_knowledge_database_without_creating_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            repository = root / "repo"
            repository.mkdir(mode=0o700)
            state = root / "state"
            state.mkdir(mode=0o700)
            memory_path = state / "memory.sqlite3"
            configured_dir = root / "custom-state"
            configured_dir.mkdir(mode=0o700)
            configured_db = configured_dir / "owner-knowledge.sqlite3"
            runtime = Runtime(RuntimeConfig(repository=repository, memory_path=memory_path))

            with patch.dict(os.environ, {"DW_KNOWLEDGE_DB": str(configured_db)}), patch(
                "dw_engine.runtime.local_runtime_status",
                return_value={
                    "configured": True,
                    "endpoint_disclosed": False,
                    "external_fallback": False,
                },
            ):
                report = runtime.health_report()

            paths = report["checks"]["state_files_permissions"]
            self.assertEqual("not_created", paths[configured_db.name])
            self.assertNotIn("knowledge.sqlite3", paths)
            self.assertFalse(configured_db.exists())
            self.assertIsNone(runtime._knowledge)


if __name__ == "__main__":
    unittest.main()
