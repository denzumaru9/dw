import unittest
from unittest.mock import patch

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

    def test_status_reports_local_engine_identity(self):
        engine = LocalLoopbackInferenceEngine()
        with patch("llm_provider.local_runtime_status", return_value={"configured": False}) as status:
            self.assertEqual(engine.status(), {"engine": "dw.local.loopback", "configured": False})
            status.assert_called_once()



class HybridInferenceEngineTests(unittest.TestCase):
    class LocalSuccess:
        def generate_text(self, prompt, **options):
            return "local answer", "local", "local-model"
        def generate_json(self, prompt, **options):
            return {"source": "local"}, "local", "local-model"
        def generate_text_stream(self, prompt, **options):
            yield "local stream"

    class LocalUnavailable:
        def generate_text(self, prompt, **options):
            raise ProviderError("local", "loopback unavailable", retryable=True)
        def generate_json(self, prompt, **options):
            raise ProviderError("local", "loopback unavailable", retryable=True)
        def generate_text_stream(self, prompt, **options):
            raise ProviderError("local", "loopback unavailable", retryable=True)
            yield ""

    class LocalMisconfigured:
        def generate_text(self, prompt, **options):
            raise ProviderError("local", "invalid local configuration", retryable=False)
        def generate_json(self, prompt, **options):
            raise ProviderError("local", "invalid local configuration", retryable=False)
        def generate_text_stream(self, prompt, **options):
            raise ProviderError("local", "invalid local configuration", retryable=False)
            yield ""

    class Fallback:
        def __init__(self):
            self.calls = 0
        def generate_text(self, prompt, **options):
            self.calls += 1
            return "cloud answer", "cloudflare_workers_ai", "@cf/model"
        def generate_json(self, prompt, **options):
            self.calls += 1
            return {"source": "cloud"}, "cloudflare_workers_ai", "@cf/model"
        def generate_text_stream(self, prompt, **options):
            self.calls += 1
            yield "cloud stream"

    def test_cloudflare_adapter_uses_existing_authenticated_terminal_credentials(self):
        from dw_engine.inference import CloudflareWorkersAIEngine
        env = {
            "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
            "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
            "DW_TERMINAL_INSTALLATION_TOKEN": "x" * 40,
        }
        with patch("dw_engine.memory_sync_client.MemorySyncClient") as client_type:
            client_type.return_value.terminal_inference.return_value = {
                "text": "answer", "model": "@cf/model"
            }
            result = CloudflareWorkersAIEngine(env).generate_text("prompt")
        self.assertEqual(result, ("answer", "cloudflare_workers_ai", "@cf/model"))
        client_type.assert_called_once_with(
            "https://dw.example", "x" * 40, timeout=60, max_attempts=1,
            installation_id="dw-owner",
        )

    def test_cloudflare_adapter_never_retries_inference_requests(self):
        from dw_engine.inference import CloudflareWorkersAIEngine
        env = {
            "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
            "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
            "DW_TERMINAL_INSTALLATION_TOKEN": "x" * 40,
        }
        with patch("dw_engine.memory_sync_client.MemorySyncClient") as client_type:
            client_type.return_value.terminal_inference.return_value = {
                "text": "answer", "model": "@cf/model"
            }
            CloudflareWorkersAIEngine(env).generate_text("prompt")
        self.assertEqual(client_type.call_args.kwargs["max_attempts"], 1)

    def test_local_success_never_calls_cloudflare(self):
        fallback = self.Fallback()
        engine = HybridInferenceEngine(local=self.LocalSuccess(), fallback=fallback,
                                       env={"DW_WORKERS_AI_FALLBACK_ENABLED": "true"})
        self.assertEqual(engine.generate_text("prompt")[1], "local")
        self.assertEqual(fallback.calls, 0)

    def test_retryable_local_failure_uses_cloudflare_when_explicitly_enabled(self):
        fallback = self.Fallback()
        engine = HybridInferenceEngine(local=self.LocalUnavailable(), fallback=fallback,
                                       env={"DW_WORKERS_AI_FALLBACK_ENABLED": "true"})
        self.assertEqual(engine.generate_text("prompt"), ("cloud answer", "cloudflare_workers_ai", "@cf/model"))
        self.assertEqual(fallback.calls, 1)

    def test_fallback_is_disabled_unless_explicitly_enabled(self):
        fallback = self.Fallback()
        engine = HybridInferenceEngine(local=self.LocalUnavailable(), fallback=fallback, env={})
        with self.assertRaises(ProviderError):
            engine.generate_text("prompt")
        self.assertEqual(fallback.calls, 0)

    def test_non_retryable_local_configuration_error_does_not_fallback(self):
        fallback = self.Fallback()
        engine = HybridInferenceEngine(local=self.LocalMisconfigured(), fallback=fallback,
                                       env={"DW_WORKERS_AI_FALLBACK_ENABLED": "true"})
        with self.assertRaises(ProviderError):
            engine.generate_text("prompt")
        self.assertEqual(fallback.calls, 0)

    def test_streaming_falls_back_as_one_bounded_response(self):
        fallback = self.Fallback()
        engine = HybridInferenceEngine(local=self.LocalUnavailable(), fallback=fallback,
                                       env={"DW_WORKERS_AI_FALLBACK_ENABLED": "true"})
        self.assertEqual(list(engine.generate_text_stream("prompt")), ["cloud stream"])
        self.assertEqual(fallback.calls, 1)

if __name__ == "__main__":
    unittest.main()
