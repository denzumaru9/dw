import unittest
from unittest.mock import patch

from dw_engine.inference import LocalLoopbackInferenceEngine


class LocalLoopbackInferenceEngineTests(unittest.TestCase):
    def test_engine_has_stable_dw_identity(self):
        self.assertEqual(LocalLoopbackInferenceEngine.engine_id, "dw.local.loopback")

    def test_text_calls_only_local_provider_adapter(self):
        engine = LocalLoopbackInferenceEngine()
        with patch("llm_provider.generate_text", return_value=("answer", "local", "model-x")) as call:
            result = engine.generate_text("prompt", env={"DW_LOCAL_MODEL": "model-x"})
        self.assertEqual(result, ("answer", "local", "model-x"))
        call.assert_called_once()

    def test_stream_calls_only_local_provider_adapter(self):
        engine = LocalLoopbackInferenceEngine()
        with patch("llm_provider.generate_text_stream", return_value=iter(["a", "b"])) as call:
            self.assertEqual(list(engine.generate_text_stream("prompt")), ["a", "b"])
        call.assert_called_once()

    def test_structured_calls_only_local_provider_adapter(self):
        engine = LocalLoopbackInferenceEngine()
        with patch("llm_provider.generate_json", return_value=({"ok": True}, "local", "model-x")) as call:
            result = engine.generate_json("prompt")
        self.assertEqual(result[0], {"ok": True})
        call.assert_called_once()

    def test_status_reports_local_engine_identity(self):
        engine = LocalLoopbackInferenceEngine()
        with patch("llm_provider.local_runtime_status", return_value={"configured": False}) as status:
            self.assertEqual(engine.status(), {"engine": "dw.local.loopback", "configured": False})
            status.assert_called_once()


if __name__ == "__main__":
    unittest.main()
