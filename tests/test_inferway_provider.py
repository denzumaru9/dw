import unittest
import llm_provider


class InferwaySelectionTests(unittest.TestCase):
    def env(self, **extra):
        return {
            "DW_CODING_PROVIDER": "inferway",
            "INFERWAY_API_KEY": "test-key-never-real",
            "DW_INFERWAY_BASE_URL": "https://api.inferway.ai/v1",
            "DW_INFERWAY_MODEL": "qwen/qwen4-35b-a3b-uncensored",
            **extra,
        }

    def test_inferway_requires_explicit_selection_and_key(self):
        self.assertEqual(llm_provider.configured_providers({}), [])
        self.assertEqual(llm_provider.configured_providers(self.env(INFERWAY_API_KEY="")), [])
        self.assertEqual(llm_provider.configured_providers(self.env()), ["inferway"])

    def test_legacy_key_name_remains_compatible(self):
        legacy = self.env(INFERWAY_API_KEY="")
        legacy["DW_INFERWAY_API_KEY"] = "legacy-test-key"
        self.assertEqual(llm_provider.configured_providers(legacy), ["inferway"])

    def test_no_automatic_provider_rotation_or_fallback(self):
        env = self.env(DW_LOCAL_MODEL_URL="http://127.0.0.1:11434/v1/chat/completions", DW_LOCAL_MODEL="local")
        self.assertEqual(llm_provider.configured_providers(env), ["inferway"])
        self.assertEqual(llm_provider.model_for("inferway", env), "qwen/qwen4-35b-a3b-uncensored")

    def test_only_official_https_endpoint_is_accepted(self):
        from inferway_provider import _inferway_endpoint
        for value in ("http://api.inferway.ai/v1", "https://example.com/v1",
                      "https://api.inferway.ai/v2", "https://user:pass@api.inferway.ai/v1"):
            with self.subTest(value=value), self.assertRaises(llm_provider.ProviderError):
                _inferway_endpoint(self.env(DW_INFERWAY_BASE_URL=value))

    def test_model_and_timeout_are_explicit(self):
        self.assertEqual(llm_provider.model_for("inferway", self.env()), "qwen/qwen4-35b-a3b-uncensored")
        self.assertEqual(llm_provider.provider_timeout_seconds("inferway", self.env(DW_INFERWAY_TIMEOUT_SECONDS="999")), 300)

    def test_http_402_is_a_hard_stop_for_paid_requests(self):
        from inferway_provider import _raise_http
        with self.assertRaises(llm_provider.ProviderError) as caught:
            _raise_http(402)
        self.assertEqual(caught.exception.status, 402)
        self.assertIn("paid requests are refused", str(caught.exception))

    def test_api_key_never_required_for_local_provider(self):
        local = {"DW_CODING_PROVIDER":"local","DW_LOCAL_MODEL":"coder","DW_LOCAL_MODEL_URL":"http://127.0.0.1:11434/v1/chat/completions"}
        self.assertEqual(llm_provider.configured_providers(local), ["local"])


if __name__ == "__main__":
    unittest.main()
