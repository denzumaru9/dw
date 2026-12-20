import unittest
from unittest.mock import patch
from llm_provider import configured_providers, extract_text, model_for, provider_timeout_seconds, ProviderError, generate_text, _gemini_request, _openai_request

class MultiProviderTests(unittest.TestCase):
    def test_cloud_providers_are_excluded_when_external_ai_is_disabled_even_with_keys(self):
        env = {
            "ENCEP_EXTERNAL_AI_ENABLED": "false",
            "ENCEP_PROVIDER_ORDER": "gemini,groq,openrouter,cloudflare,inferway",
            "ENCEP_REVIEW_PROVIDER_ORDER": "gemini,groq,openrouter,cloudflare,inferway",
            "ENCEP_LOCAL_MODEL_URL": "http://127.0.0.1:11434/v1/chat/completions",
            "GEMINI_API_KEY": "must-not-be-used",
            "GROQ_API_KEY": "must-not-be-used",
            "OPENROUTER_API_KEY": "must-not-be-used",
            "CLOUDFLARE_API_TOKEN": "must-not-be-used",
            "CLOUDFLARE_ACCOUNT_ID": "account",
            "CLOUDFLARE_MODEL": "@cf/example/model",
            "INFERWAY_API_KEY": "must-not-be-used",
        }
        self.assertEqual(configured_providers(env), ["local"])
        self.assertEqual(configured_providers(env, review=True), ["local"])

    def test_direct_gemini_request_fails_closed_before_sdk_import(self):
        with self.assertRaisesRegex(ProviderError, "external AI is disabled"):
            _gemini_request("prompt", "gemini-test", {"ENCEP_EXTERNAL_AI_ENABLED": "false", "GEMINI_API_KEY": "present"}, False)

    def test_direct_cloud_openai_compatible_request_fails_closed_before_network(self):
        env = {"ENCEP_EXTERNAL_AI_ENABLED": "false", "GROQ_API_KEY": "present"}
        with self.assertRaisesRegex(ProviderError, "external AI is disabled"):
            _openai_request("groq", "prompt", "model", env, False)

    def test_generate_text_never_attempts_cloud_when_external_ai_is_disabled(self):
        env = {
            "ENCEP_EXTERNAL_AI_ENABLED": "false",
            "ENCEP_PROVIDER_ORDER": "gemini,groq",
            "GEMINI_API_KEY": "present",
            "GROQ_API_KEY": "present",
        }
        with patch("llm_provider._gemini_request") as gemini, patch("llm_provider._openai_request") as openai:
            with self.assertRaises(ProviderError):
                generate_text("prompt", env=env)
            gemini.assert_not_called()
            openai.assert_not_called()

    def test_inferway_is_first_default_and_skips_missing_credentials(self):
        env={"ENCEP_EXTERNAL_AI_ENABLED":"true","INFERWAY_API_KEY":"i","GEMINI_API_KEY":"g","GROQ_API_KEY":"q","CLOUDFLARE_API_TOKEN":"c","CLOUDFLARE_ACCOUNT_ID":"a","CLOUDFLARE_MODEL":"@cf/example/model"}
        self.assertEqual(configured_providers(env),["inferway","gemini","groq","cloudflare"])
    def test_inferway_model_and_custom_order(self):
        env={"ENCEP_EXTERNAL_AI_ENABLED":"true","INFERWAY_API_KEY":"i","INFERWAY_MODEL":"inferway/custom-model","ENCEP_PROVIDER_ORDER":"inferway,gemini"}
        self.assertEqual(configured_providers(env),["inferway"])
        self.assertEqual(model_for("inferway",env),"inferway/custom-model")
    def test_cloudflare_requires_account_and_model(self):
        base={"ENCEP_EXTERNAL_AI_ENABLED":"true","CLOUDFLARE_API_TOKEN":"t","CLOUDFLARE_ACCOUNT_ID":"a"}
        self.assertEqual(configured_providers(base),[])
        self.assertEqual(configured_providers({**base,"CLOUDFLARE_MODEL":"@cf/example/model"}),["cloudflare"])
    def test_review_cloudflare_model(self):
        env={"ENCEP_EXTERNAL_AI_ENABLED":"true","CLOUDFLARE_API_TOKEN":"t","CLOUDFLARE_ACCOUNT_ID":"a","ENCEP_REVIEW_CLOUDFLARE_MODEL":"@cf/example/reviewer","ENCEP_REVIEW_PROVIDER_ORDER":"cloudflare"}
        self.assertEqual(configured_providers(env,review=True),["cloudflare"])
        self.assertEqual(model_for("cloudflare",env,review=True),"@cf/example/reviewer")
    def test_review_excludes_coding_provider(self):
        env={"ENCEP_EXTERNAL_AI_ENABLED":"true","GEMINI_API_KEY":"g","GROQ_API_KEY":"q","ENCEP_REVIEW_PROVIDER_ORDER":"gemini,groq"}
        self.assertEqual(configured_providers(env,review=True,exclude_provider="gemini"),["groq"])
        self.assertEqual(configured_providers({"ENCEP_EXTERNAL_AI_ENABLED":"true","GEMINI_API_KEY":"g"},review=True,exclude_provider="gemini"),[])
    def test_provider_timeout_override_and_shared_default(self):
        self.assertEqual(provider_timeout_seconds("gemini", {}), 90)
        self.assertEqual(provider_timeout_seconds("gemini", {"ENCEP_PROVIDER_TIMEOUT_SECONDS": "45"}), 45)
        self.assertEqual(provider_timeout_seconds("gemini", {"ENCEP_GEMINI_TIMEOUT_SECONDS": "30", "ENCEP_PROVIDER_TIMEOUT_SECONDS": "45"}), 30)
        self.assertEqual(provider_timeout_seconds("local", {"ENCEP_LOCAL_TIMEOUT_SECONDS": "120"}), 120)
        self.assertEqual(provider_timeout_seconds("local", {"ENCEP_LOCAL_TIMEOUT_SECONDS": "360"}), 300)
        self.assertEqual(provider_timeout_seconds("local", {}), 90)

    def test_local_provider_is_never_retried_after_timeout_or_network_failure(self):
        env = {
            "ENCEP_EXTERNAL_AI_ENABLED": "false",
            "ENCEP_PROVIDER_ORDER": "local",
            "ENCEP_LOCAL_MODEL_URL": "http://127.0.0.1:11434/v1/chat/completions",
        }
        failure = ProviderError("local", "network error: timed out", retryable=True)
        with patch("llm_provider._openai_request", side_effect=failure) as request:
            with self.assertRaisesRegex(ProviderError, "all eligible providers failed"):
                generate_text("prompt", env=env)
        self.assertEqual(request.call_count, 1)

    def test_model_override(self):
        self.assertEqual(model_for("groq",{"GROQ_MODEL":"custom/model"}),"custom/model")
    def test_inferway_uses_openai_compatible_response_extraction(self):
        self.assertEqual(extract_text("inferway",{"choices":[{"message":{"content":" Inferway answer "}}]}),"Inferway answer")
    def test_extract_openai(self):
        self.assertEqual(extract_text("groq",{"choices":[{"message":{"content":" valid "}}]}),"valid")
    def test_extract_cloudflare(self):
        self.assertEqual(extract_text("cloudflare",{"result":{"response":"hello"}}),"hello")
    def test_rejects_unknown_and_empty_content(self):
        for payload in ({"choices":[]},{"choices":[{"message":{"content":"  "}}]},{"result":{"response":""}}):
            with self.assertRaises(ProviderError): extract_text("provider",payload)

if __name__=="__main__": unittest.main()
