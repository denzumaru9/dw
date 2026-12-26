import unittest
from unittest.mock import patch

import dw_engine.inference as inference
from dw_engine.inference import HybridInferenceEngine, LocalLoopbackInferenceEngine
from llm_provider import ProviderError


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

    def test_status_reports_local_engine_and_external_fallback_disabled(self):
        engine = LocalLoopbackInferenceEngine()
        with patch("llm_provider.local_runtime_status", return_value={"configured": False}) as status:
            self.assertEqual(
                engine.status(),
                {"engine": "dw.local.loopback", "configured": False, "external_fallback": False},
            )
            status.assert_called_once()

    def test_legacy_hybrid_name_is_a_local_only_compatibility_alias(self):
        self.assertIs(HybridInferenceEngine, LocalLoopbackInferenceEngine)
        self.assertFalse(hasattr(inference, "CloudflareWorkersAIEngine"))

    def test_legacy_fallback_environment_and_credentials_cannot_enable_remote_inference(self):
        engine = HybridInferenceEngine()
        legacy_environment = {
            "DW_WORKERS_AI_FALLBACK_ENABLED": "true",
            "DW_TERMINAL_GATEWAY_URL": "https://example.invalid",
            "DW_TERMINAL_INSTALLATION_ID": "legacy-installation",
            "DW_TERMINAL_INSTALLATION_TOKEN": "not-a-real-token",
            "DW_LOCAL_MODEL_URL": "http://127.0.0.1:11434/v1/chat/completions",
            "DW_LOCAL_MODEL": "local-model",
        }
        with patch("llm_provider.generate_text", side_effect=ProviderError("local", "loopback unavailable", retryable=True)) as local:
            with self.assertRaises(ProviderError):
                engine.generate_text("prompt", env=legacy_environment)
        local.assert_called_once()
        self.assertFalse(hasattr(engine, "fallback"))

    def test_local_failure_is_returned_without_remote_retry_or_provider_rotation(self):
        engine = LocalLoopbackInferenceEngine()
        with patch("llm_provider.generate_text", side_effect=ProviderError("local", "loopback unavailable", retryable=True)) as local:
            with self.assertRaises(ProviderError):
                engine.generate_text("prompt")
        local.assert_called_once()


if __name__ == "__main__":
    unittest.main()
