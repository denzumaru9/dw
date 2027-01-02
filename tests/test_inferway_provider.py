import json
import unittest
import llm_provider
from inferway_provider import _body, _normalize_completion_payload, _raise_http, _text_value


class InferwaySelectionTests(unittest.TestCase):
    def env(self, **extra):
        return {
            "DW_CODING_PROVIDER": "inferway",
            "INFERWAY_API_KEY": "test-key-never-real",
            "DW_INFERWAY_BASE_URL": "https://api.inferway.ai/v1",
            "DW_INFERWAY_MODEL": "qwen/qwen4-35b-a3b-uncensored",
            **extra,
        }


    def test_request_disables_thinking_with_bounded_acceptance_budget(self):
        body = json.loads(_body("Say OK.", "qwen/qwen4-35b-a3b-uncensored", self.env(DW_MAX_OUTPUT_TOKENS="32")))
        self.assertEqual(body["max_tokens"], 32)
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})

    def test_inferway_requires_explicit_selection_and_key(self):
        self.assertEqual(llm_provider.configured_providers({}), [])
        self.assertEqual(llm_provider.configured_providers(self.env(INFERWAY_API_KEY="")), [])
        self.assertEqual(llm_provider.configured_providers(self.env()), ["inferway"])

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

    def test_live_inferway_workflow_requires_manual_dispatch(self):
        from pathlib import Path
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "dw-inferway-acceptance.yml").read_text(encoding="utf-8")
        self.assertIn("  push:", workflow)  # Push still runs the cheap unit job.
        self.assertIn("if: github.event_name == 'workflow_dispatch'", workflow)
        self.assertNotIn("if: github.event_name == 'push' || github.event_name == 'workflow_dispatch'", workflow)

    def test_phase7_task02_risk_uses_assigned_scope_not_guardrail_exclusions(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from dw_engine.workflow import run_lifecycle
        with TemporaryDirectory() as d:
            root = Path(d) / "repo"
            root.mkdir()
            state = Path(d) / "state"
            state.mkdir(mode=0o700)
            task = "\n".join([
                "[DW_TASK_ID=phase-07-task-02] [ROADMAP_PHASE=7]",
                "Assigned bounded work item: integrate the existing read-only Brain task-lifecycle handler into Runtime execution and persist bounded handler observations in the existing execution graph evidence.",
                "Do not edit dw_engine/brain/controller.py, CapabilityRegistry, OwnerPolicy, or auth/authz; these are explicit exclusions, not implementation targets.",
                "Critical security/auth/privilege/secrets/crypto/CI privilege/production changes remain blocked without specific approval.",
            ])
            dispatched = {"status":"task_assigned","phase":7,"task_id":"phase-07-task-02","task":task}
            generated = {
                "status":"generated","changed_paths":["dw_engine/runtime.py"],
                "diff_sha256":"a"*64,"reviewed_paths":["dw_engine/runtime.py"],
                "validation":{"passed":True},"quality":{"passed":True},
            }
            with patch("dw_engine.workflow.dispatch",return_value=dispatched):
                with patch("dw_engine.workflow.generate",return_value=generated) as generator:
                    result = run_lifecycle(root,state/"memory.sqlite")
            self.assertEqual("completed",result["status"])
            generator.assert_called_once()

    def test_http_402_is_a_hard_stop_for_paid_requests(self):
        from inferway_provider import _raise_http
        with self.assertRaises(llm_provider.ProviderError) as caught:
            _raise_http(402)
        self.assertEqual(caught.exception.status, 402)
        self.assertIn("paid requests are refused", str(caught.exception))

    def test_http_429_reports_only_allowlisted_rate_limit_headers(self):
        headers = {
            "Retry-After": "30",
            "X-RateLimit-Scope": "model",
            "X-RateLimit-Remaining": "0",
            "X-RateLimit-Reset": "1798560000",
            "X-Provider-Debug": "must-never-be-logged",
        }
        with self.assertRaises(llm_provider.ProviderError) as caught:
            _raise_http(429, headers)
        message = str(caught.exception)
        self.assertEqual(caught.exception.status, 429)
        self.assertEqual(caught.exception.retry_after_seconds, 30)
        self.assertIn("retry_after=30", message)
        self.assertIn("rate_limit_scope=model", message)
        self.assertIn("rate_limit_remaining=0", message)
        self.assertIn("rate_limit_reset=1798560000", message)
        self.assertNotIn("must-never-be-logged", message)

    def test_http_429_ignores_malformed_rate_limit_headers(self):
        headers = {
            "Retry-After": "30; Authorization: Bearer secret",
            "X-RateLimit-Scope": "model\nAuthorization: secret",
            "X-RateLimit-Remaining": "0;secret",
            "X-RateLimit-Reset": "not-a-timestamp",
        }
        with self.assertRaises(llm_provider.ProviderError) as caught:
            _raise_http(429, headers)
        self.assertEqual(str(caught.exception), "inferway: HTTP 429")
        self.assertIsNone(caught.exception.retry_after_seconds)

    def test_api_key_never_required_for_local_provider(self):
        local = {"DW_CODING_PROVIDER":"local","DW_LOCAL_MODEL":"coder","DW_LOCAL_MODEL_URL":"http://127.0.0.1:11434/v1/chat/completions"}
        self.assertEqual(llm_provider.configured_providers(local), ["local"])

    def test_normalizes_array_content_parts_without_reasoning(self):
        payload = {"choices":[{"message":{
            "reasoning":"private reasoning field must not be surfaced",
            "content":[{"type":"text","text":"DW "},{"type":"output_text","text":"ready"}]
        }}]}
        normalized = _normalize_completion_payload(payload)
        self.assertEqual(llm_provider.extract_text("inferway", normalized), "DW ready")
        self.assertNotIn("private reasoning", llm_provider.extract_text("inferway", normalized))

    def test_normalizes_stream_content_parts(self):
        self.assertEqual(_text_value([{"type":"text","text":"hello"},{"type":"image"}]), "hello")

    def test_preserves_whitespace_between_completion_parts(self):
        payload = {"choices":[{"message":{"content":[
            {"type":"text","text":"DW "},
            {"type":"output_text","text":"ready"}
        ]}}]}
        normalized = _normalize_completion_payload(payload)
        self.assertEqual(llm_provider.extract_text("inferway", normalized), "DW ready")

    def test_preserves_whitespace_only_stream_chunks(self):
        self.assertEqual(_text_value(["DW", " ", "ready"]), "DW ready")
        self.assertEqual(_text_value([{"type":"text","text":" "}, {"type":"text","text":"ready"}]), " ready")

    def test_ignores_non_text_parts_without_joining_words(self):
        self.assertEqual(_text_value([
            {"type":"text","text":"DW "},
            {"type":"image","data":"ignored"},
            {"type":"text","text":"ready"}
        ]), "DW ready")

    def test_preserves_string_content(self):
        payload = {"choices":[{"message":{"content":"  hello  "}}]}
        self.assertEqual(llm_provider.extract_text("inferway", _normalize_completion_payload(payload)), "hello")


if __name__ == "__main__":
    unittest.main()
