import unittest
from unittest.mock import patch
import llm_provider as provider

class LocalProviderTests(unittest.TestCase):
    def env(self, **extra):
        return {"DW_LOCAL_MODEL_URL":"http://127.0.0.1:11434/v1/chat/completions",
                "DW_LOCAL_MODEL":"coder-a", **extra}

    def test_only_loopback_local_provider_is_available(self):
        self.assertEqual(provider.configured_providers({}), [])
        self.assertEqual(provider.configured_providers(self.env()), ["local"])

    def test_coder_requires_an_explicit_model_name(self):
        env={"DW_LOCAL_MODEL_URL":"http://127.0.0.1:11434/v1/chat/completions"}
        self.assertEqual(provider.configured_providers(env),[])
        with self.assertRaises(provider.ProviderError):
            provider.model_for("local",env)
        status=provider.local_runtime_status(env)
        self.assertFalse(status["configured"])
        self.assertFalse(status["model_configured"])
        self.assertIn("coder model",status["detail"])

    def test_reviewer_requires_distinct_explicit_model(self):
        with self.assertRaises(provider.ProviderError):
            provider.model_for("local", self.env(), review=True)
        env=self.env(DW_REVIEW_LOCAL_MODEL="coder-a")
        with self.assertRaises(provider.ProviderError):
            provider.model_for("local", env, review=True)
        env["DW_REVIEW_LOCAL_MODEL"]="reviewer-b"
        self.assertEqual(provider.model_for("local", env, review=True), "reviewer-b")

    def test_remote_endpoint_is_rejected(self):
        with self.assertRaises(provider.ProviderError):
            provider._openai_request("local","prompt","coder",{"DW_LOCAL_MODEL_URL":"https://example.com/api"},False)

    def test_loopback_request_has_no_authorization_header(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def read(self,size=-1): return b'{"choices":[{"message":{"content":"local answer"}}]}'
        with patch("llm_provider.build_opener") as opener:
            opener.return_value.open.return_value=Response()
            result=provider._openai_request("local","prompt","coder",self.env(),False)
        self.assertEqual(result,"local answer")
        request=opener.return_value.open.call_args.args[0]
        self.assertNotIn("Authorization",request.headers)

    def test_redirects_are_rejected(self):
        self.assertIsNone(provider._RejectRedirects().redirect_request(None,None,302,"Found",{},"https://example.com"))

    def test_extracts_openai_compatible_response(self):
        self.assertEqual(provider.extract_text("local",{"choices":[{"message":{"content":" answer "}}]}),"answer")

    def test_rejects_empty_response(self):
        with self.assertRaises(provider.ProviderError):
            provider.extract_text("local",{"choices":[]})

    def test_timeout_is_bounded(self):
        self.assertEqual(provider.provider_timeout_seconds("local",{"DW_LOCAL_TIMEOUT_SECONDS":"900"}),300)

    def test_output_token_limit_is_bounded(self):
        self.assertEqual(provider.max_output_tokens({}), 12000)
        self.assertEqual(provider.max_output_tokens({"DW_MAX_OUTPUT_TOKENS":"-10"}), 1)
        self.assertEqual(provider.max_output_tokens({"DW_MAX_OUTPUT_TOKENS":"2048"}), 2048)
        self.assertEqual(provider.max_output_tokens({"DW_MAX_OUTPUT_TOKENS":"99999"}), 32000)

    def test_invalid_output_token_configuration_raises_provider_error(self):
        for value in ("invalid", "", None, True, 2.5):
            with self.subTest(value=value):
                with self.assertRaises(provider.ProviderError):
                    provider.max_output_tokens({"DW_MAX_OUTPUT_TOKENS": value})

    def test_invalid_output_token_configuration_fails_before_network_request(self):
        with patch("llm_provider.build_opener") as opener:
            with self.assertRaises(provider.ProviderError):
                provider._openai_request(
                    "local", "prompt", "coder",
                    self.env(DW_MAX_OUTPUT_TOKENS="invalid"), False
                )
        opener.assert_not_called()

    def test_generate_json_enables_json_mode_and_returns_object(self):
        with patch("llm_provider.generate_text", return_value=('{"ok":true}', "local", "coder-a")) as infer:
            result = provider.generate_json("prompt", env=self.env())
        self.assertEqual(result, ({"ok": True}, "local", "coder-a"))
        self.assertTrue(infer.call_args.kwargs["json_mode"])

    def test_generate_json_rejects_invalid_or_non_object_output(self):
        for output in ("not json", "[]", '"text"', "null"):
            with self.subTest(output=output):
                with patch("llm_provider.generate_text", return_value=(output, "local", "coder-a")):
                    with self.assertRaises(provider.ProviderError):
                        provider.generate_json("prompt", env=self.env())

    def test_local_runtime_status_reports_safe_missing_configuration(self):
        status = provider.local_runtime_status({})
        self.assertFalse(status["configured"])
        self.assertFalse(status["endpoint_disclosed"])
        self.assertFalse(status["external_fallback"])
        self.assertIn("not configured", status["detail"])

    def test_local_runtime_status_reports_configuration_without_claiming_health(self):
        status = provider.local_runtime_status(self.env())
        self.assertTrue(status["configured"])
        self.assertFalse(status["endpoint_disclosed"])
        self.assertFalse(status["external_fallback"])
        self.assertIn("health has not been probed", status["detail"])


    def test_inferway_requires_explicit_selection_and_key(self):
        env={"DW_CODING_PROVIDER":"inferway","DW_INFERWAY_MODEL":"qwen/qwen4-35b-a3b-uncensored"}
        self.assertEqual(provider.configured_providers(env), [])
        env["DW_INFERWAY_API_KEY"]="test-key"
        self.assertEqual(provider.configured_providers(env), ["inferway"])
        self.assertEqual(provider.model_for("inferway",env), "qwen/qwen4-35b-a3b-uncensored")

    def test_inferway_coder_requires_explicit_model_name(self):
        env={"DW_CODING_PROVIDER":"inferway","DW_INFERWAY_API_KEY":"test-key"}
        self.assertEqual(provider.configured_providers(env), [])
        with self.assertRaises(provider.ProviderError):
            provider.model_for("inferway",env)
        env["DW_INFERWAY_MODEL"]="qwen/qwen4-35b-a3b-uncensored"
        self.assertEqual(provider.configured_providers(env), ["inferway"])
        self.assertEqual(provider.model_for("inferway",env), "qwen/qwen4-35b-a3b-uncensored")

    def test_inferway_reviewer_requires_distinct_explicit_model(self):
        env={"DW_CODING_PROVIDER":"inferway","DW_INFERWAY_API_KEY":"test-key",
             "DW_INFERWAY_MODEL":"coder-model","DW_INFERWAY_REVIEW_MODEL":"coder-model"}
        self.assertEqual(provider.configured_providers(env,review=True), [])
        env["DW_INFERWAY_REVIEW_MODEL"]="reviewer-model"
        self.assertEqual(provider.configured_providers(env,review=True), ["inferway"])

    def test_inferway_request_uses_fixed_https_endpoint_and_bearer_key(self):
        env={"DW_CODING_PROVIDER":"inferway","DW_INFERWAY_API_KEY":"test-key",
             "DW_INFERWAY_MODEL":"qwen/qwen4-35b-a3b-uncensored"}
        class Response:
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def read(self,size=-1): return b'{"choices":[{"message":{"content":"remote answer"}}]}'
        with patch("llm_provider.build_opener") as opener:
            opener.return_value.open.return_value=Response()
            answer=provider._openai_request("inferway","prompt","coder",env,False)
        self.assertEqual(answer,"remote answer")
        request=opener.return_value.open.call_args.args[0]
        self.assertEqual(request.full_url,"https://api.inferway.ai/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"),"Bearer test-key")

    def test_inferway_transport_errors_do_not_echo_exception_details(self):
        from urllib.error import URLError
        env={"DW_INFERWAY_API_KEY":"test-key"}
        with patch("llm_provider.build_opener") as opener:
            opener.return_value.open.side_effect=URLError("secret prompt content")
            with self.assertRaises(provider.ProviderError) as caught:
                provider._openai_request("inferway","private prompt","coder",env,False)
        self.assertNotIn("secret prompt content",str(caught.exception))

    def test_inferway_reviewer_uses_distinct_model_on_selected_backend(self):
        env={"DW_CODING_PROVIDER":"inferway","DW_INFERWAY_API_KEY":"test-key",
             "DW_INFERWAY_MODEL":"coder-model","DW_INFERWAY_REVIEW_MODEL":"reviewer-model"}
        with patch("llm_provider._openai_request", return_value="review answer") as request:
            result=provider.generate_text("review prompt",json_mode=True,review=True,env=env)
        self.assertEqual(result,("review answer","inferway","reviewer-model"))
        self.assertEqual(request.call_args.args[0],"inferway")
        self.assertEqual(request.call_args.args[2],"reviewer-model")

    def test_inferway_stream_adapter_returns_bounded_response_chunk(self):
        env={"DW_CODING_PROVIDER":"inferway","DW_INFERWAY_API_KEY":"test-key",
             "DW_INFERWAY_MODEL":"coder-model"}
        with patch("llm_provider.generate_text",return_value=("abcdef","inferway","coder")) as infer:
            chunks=list(provider.generate_text_stream("prompt",env=env,max_output_chars=3))
        self.assertEqual(chunks,["abc"])
        self.assertTrue(infer.call_args.kwargs["env"] is env)

    def test_inferway_stream_adapter_rejects_invalid_limit_before_inference(self):
        env={"DW_CODING_PROVIDER":"inferway","DW_INFERWAY_API_KEY":"test-key",
             "DW_INFERWAY_MODEL":"coder-model"}
        with patch("llm_provider.generate_text") as infer:
            with self.assertRaises(provider.ProviderError):
                list(provider.generate_text_stream("prompt",env=env,max_output_chars=0))
        infer.assert_not_called()

    def test_cloud_provider_is_rejected(self):
        with self.assertRaises(provider.ProviderError):
            provider.model_for("gemini",{})

if __name__=="__main__": unittest.main()
