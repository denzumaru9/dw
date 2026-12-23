import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from dw_engine.cli import main
from llm_provider import ProviderError, probe_local_runtime


class LocalInferenceProbeTests(unittest.TestCase):
    def configured_env(self, **extra):
        return {
            "DW_LOCAL_MODEL_URL": "http://127.0.0.1:11434/v1/chat/completions",
            "DW_LOCAL_MODEL": "test-local-model",
            **extra,
        }

    def test_unconfigured_runtime_is_not_probed(self):
        with patch("llm_provider._openai_request") as request:
            report = probe_local_runtime({})

        request.assert_not_called()
        self.assertEqual(report["process_health"], "not_configured")
        self.assertEqual(report["probe"], "not_run")
        self.assertFalse(report["endpoint_disclosed"])
        self.assertFalse(report["external_fallback"])

    def test_probe_uses_bounded_request_and_never_discloses_model_response(self):
        private_response = "private generated content"
        with patch("llm_provider._openai_request", return_value=private_response) as request:
            report = probe_local_runtime(self.configured_env())

        self.assertEqual(report["process_health"], "pass")
        self.assertEqual(report["probe"], "passed")
        self.assertFalse(report["response_disclosed"])
        self.assertNotIn(private_response, str(report))
        args = request.call_args.args
        self.assertEqual(args[0], "local")
        self.assertEqual(args[1], "Respond with the single word OK.")
        self.assertEqual(args[3]["DW_MAX_OUTPUT_TOKENS"], "8")
        self.assertEqual(args[3]["DW_LOCAL_TIMEOUT_SECONDS"], "15")

    def test_probe_failure_returns_safe_diagnostic_without_exception_text(self):
        with patch(
            "llm_provider._openai_request",
            side_effect=ProviderError("local", "private endpoint detail"),
        ):
            report = probe_local_runtime(self.configured_env())

        self.assertEqual(report["process_health"], "failed")
        self.assertEqual(report["probe"], "failed")
        self.assertEqual(report["error"], "ProviderError")
        self.assertNotIn("private endpoint detail", str(report))
        self.assertFalse(report["endpoint_disclosed"])

    def test_status_cli_is_read_only_and_does_not_probe(self):
        output = io.StringIO()
        with patch("dw_engine.cli.local_runtime_status", return_value={"configured": False}), \
             patch("dw_engine.cli.probe_local_runtime") as probe, \
             redirect_stdout(output):
            result = main(["inference", "status"])

        self.assertEqual(result, 0)
        probe.assert_not_called()
        self.assertIn('"configured": false', output.getvalue())

    def test_probe_cli_returns_nonzero_when_local_runtime_is_unavailable(self):
        output = io.StringIO()
        with patch(
            "dw_engine.cli.probe_local_runtime",
            return_value={"process_health": "failed", "probe": "failed"},
        ), redirect_stdout(output):
            result = main(["inference", "probe"])

        self.assertEqual(result, 2)
        self.assertIn('"process_health": "failed"', output.getvalue())


if __name__ == "__main__":
    unittest.main()
