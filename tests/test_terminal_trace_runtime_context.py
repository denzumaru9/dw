"""Regression tests for privacy-safe Terminal traces and runtime-aware conversation context."""
import json
import os
import unittest
from types import SimpleNamespace
from io import StringIO
from unittest.mock import patch

from dw_engine.terminal_runner import _trace
from dw_engine.conversation import ConversationEngine


class TerminalTraceTests(unittest.TestCase):
    def test_trace_emits_allowlisted_correlation_metadata_only(self):
        output = StringIO()
        with patch("sys.stdout", output):
            _trace(
                "inference_started",
                message_id=91,
                run_id="52584649725",
                provider="inferway",
                model="qwen/qwen4-35b-a3b-uncensored",
                secret="do-not-log",
                prompt="owner private message",
            )
        line = output.getvalue().strip()
        self.assertTrue(line.startswith("DW_TRACE "))
        payload = json.loads(line[len("DW_TRACE "):])
        self.assertEqual("inference_started", payload["event"])
        self.assertEqual(91, payload["message_id"])
        self.assertEqual("52584649725", payload["run_id"])
        self.assertNotIn("secret", payload)
        self.assertNotIn("prompt", payload)
        self.assertNotIn("do-not-log", line)
        self.assertNotIn("owner private message", line)

    def test_prompt_includes_actual_ephemeral_provider_runtime_metadata(self):
        engine = ConversationEngine(
            engine=SimpleNamespace(
                generate_text_stream=lambda *_args, **_kwargs: iter(["ok"]),
                generate_json=lambda *_args, **_kwargs: {},
            ),
            infer=lambda *_args, **_kwargs: ("ok", "inferway", "model"),
        )
        with patch.dict(os.environ, {
            "GITHUB_ACTIONS": "true",
            "DW_CODING_PROVIDER": "inferway",
            "DW_INFERWAY_MODEL": "qwen/test-model",
            "INFERWAY_API_KEY": "test-key-not-used",
        }), patch("llm_provider.configured_providers", return_value=["inferway"]), patch("llm_provider.model_for", return_value="qwen/test-model"):
            _text, prompt = engine._build_prompt(type("Mailbox", (), {"list_history": lambda *_a, **_k: []})(), "can DW update itself?", [])
        self.assertIn("GitHub Actions one-shot runner", prompt)
        self.assertIn("provider=inferway", prompt)
        self.assertIn("model=qwen/test-model", prompt)
        self.assertIn("inference_configured=true", prompt)
        self.assertIn("tidak memberi hak mengubah repo", prompt)
        self.assertIn("Runner ephemeral bukan proses cloud persisten", prompt)
        self.assertIn("jawaban ringkas", prompt)
        self.assertIn("Jangan menawarkan bantuan lanjutan generik", prompt)

    def test_conversation_defaults_bound_history_context_and_output(self):
        from dw_engine.conversation import ConversationConfig
        config = ConversationConfig()
        self.assertEqual(12, config.max_history_messages)
        self.assertEqual(8000, config.max_context_chars)
        self.assertEqual(1800, config.max_output_chars)


if __name__ == "__main__":
    unittest.main()
