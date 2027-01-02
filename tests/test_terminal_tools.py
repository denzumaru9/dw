from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from dw_engine.terminal_tools import _search_query, execute_terminal_tool
from dw_engine.networking import networking_status


class TerminalToolRoutingTests(unittest.TestCase):

    def test_offline_inference_flag_does_not_disable_explicit_public_research_gateway(self):
        status = networking_status({
            "DW_EXTERNAL_AI_ENABLED": "false",
            "DW_TERMINAL_GATEWAY_URL": "https://dw-memory-worker.example.workers.dev",
            "DW_TERMINAL_INSTALLATION_ID": "test-installation",
            "DW_TERMINAL_INSTALLATION_TOKEN": "x" * 40,
        })
        self.assertTrue(status["research_available"])
        self.assertEqual("dw_memory_gateway", status["backend"])

    def test_indonesian_websearch_phrase_extracts_actual_topic(self):
        message = "Cari informasi terbaru di internet tentang teknologi AI Agent Memory menggunakan web search."
        self.assertEqual("teknologi AI Agent Memory", _search_query(message))

    def test_websearch_is_executed_through_brain_capability(self):
        calls = []
        def invoke(capability, operation, **kwargs):
            calls.append((capability, operation, kwargs))
            return SimpleNamespace(success=True, output={
                "results": [{
                    "title": "AI Agent Memory",
                    "snippet": "A current public source summary.",
                    "url": "https://example.org/ai-agent-memory",
                }],
            }, reason="ok")
        runtime = SimpleNamespace(brain=SimpleNamespace(invoke=invoke))
        with patch("dw_engine.networking.record_tool_execution_trace", return_value={"accepted": 1}):
            answer = execute_terminal_tool(
                runtime,
                "Cari informasi terbaru di internet tentang teknologi AI Agent Memory menggunakan web search.",
            )
        self.assertIn("AI Agent Memory", answer)
        self.assertIn("https://example.org/ai-agent-memory", answer)
        self.assertEqual("internet_research", calls[0][0])
        self.assertEqual("search_public_information", calls[0][1])
        self.assertEqual("teknologi AI Agent Memory", calls[0][2]["query"])
        self.assertEqual(5, calls[0][2]["limit"])

    def test_github_file_read_uses_brain_capability(self):
        calls = []
        def invoke(capability, operation, **kwargs):
            calls.append((capability, operation, kwargs))
            return SimpleNamespace(success=True, output={
                "kind": "file", "full_name": "octocat/hello-world", "path": "README.md",
                "ref": "main", "url": "https://github.com/octocat/hello-world/blob/main/README.md",
                "content": "# hello",
            }, reason="ok")
        runtime = SimpleNamespace(brain=SimpleNamespace(invoke=invoke))
        with patch("dw_engine.networking.record_tool_execution_trace", return_value={"accepted": 1}):
            answer = execute_terminal_tool(runtime, "/github-file octocat/hello-world README.md")
        self.assertIn("# hello", answer)
        self.assertEqual("github_public_read", calls[0][0])
        self.assertEqual("read_public_file", calls[0][1])
        self.assertEqual("octocat/hello-world", calls[0][2]["repository"])
        self.assertEqual("README.md", calls[0][2]["path"])

    def test_github_url_is_parsed_as_owner_repo_not_github_com_owner(self):
        calls = []
        def invoke(capability, operation, **kwargs):
            calls.append((capability, operation, kwargs))
            return SimpleNamespace(success=True, output={
                "kind": "repository", "full_name": "denzumaru9/dw",
                "default_branch": "main", "description": "DW",
                "url": "https://github.com/denzumaru9/dw",
            }, reason="ok")
        runtime = SimpleNamespace(brain=SimpleNamespace(invoke=invoke))
        with patch("dw_engine.networking.record_tool_execution_trace", return_value={"accepted": 1}):
            answer = execute_terminal_tool(
                runtime, "Baca repository publik https://github.com/denzumaru9/dw"
            )
        self.assertIn("denzumaru9/dw", answer)
        self.assertEqual("read_public_repository", calls[0][1])
        self.assertEqual("denzumaru9/dw", calls[0][2]["repository"])

    def test_terminal_responder_executes_websearch_before_conversation_inference(self):
        from pathlib import Path
        import tempfile
        from dw_engine.terminal import TerminalMailbox, TerminalResponder

        calls = []
        def invoke(capability, operation, **kwargs):
            calls.append((capability, operation, kwargs))
            return SimpleNamespace(success=True, output={"results": [{
                "title": "Agent memory", "snippet": "Public source result.",
                "url": "https://example.org/agent-memory",
            }]}, reason="ok")
        with tempfile.TemporaryDirectory() as temp:
            mailbox = TerminalMailbox(Path(temp) / "terminal.sqlite3")
            runtime = SimpleNamespace(brain=SimpleNamespace(invoke=invoke))
            responder = TerminalResponder(mailbox, runtime)
            with patch("dw_engine.networking.record_tool_execution_trace", return_value={"accepted": 1}):
                answer = responder.handle(
                    "Cari informasi terbaru di internet tentang teknologi AI Agent Memory menggunakan web search."
                )
        self.assertIn("https://example.org/agent-memory", answer)
        self.assertEqual("internet_research", calls[0][0])
        self.assertEqual("search_public_information", calls[0][1])

    def test_search_wording_without_explicit_internet_intent_stays_in_chat(self):
        runtime = SimpleNamespace()
        self.assertIsNone(execute_terminal_tool(runtime, "Cari informasi tentang protokol HTTP."))

    def test_ordinary_conversation_does_not_call_a_tool(self):
        runtime = SimpleNamespace()
        self.assertIsNone(execute_terminal_tool(runtime, "Jelaskan konsep memori agen AI."))


if __name__ == "__main__":
    unittest.main()
