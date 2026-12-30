import json
import unittest
from io import BytesIO
from unittest.mock import patch

from dw_engine.networking import networking_status, search_public_information, read_public_source, record_conversation_feedback, conversation_feedback_context


class _Response:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")
    def __enter__(self):
        return self
    def __exit__(self, *_args):
        return False
    def read(self, size=-1):
        return self.payload[:size]


class NetworkingCapabilityTests(unittest.TestCase):
    def test_status_does_not_disclose_gateway_credentials(self):
        env = {
            "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
            "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
            "DW_TERMINAL_INSTALLATION_TOKEN": "private-test-token-value-which-is-long-enough",
        }
        status = networking_status(env)
        self.assertTrue(status["research_available"])
        self.assertEqual("dw_memory_gateway", status["backend"])
        self.assertFalse(status["external_fallback"])
        self.assertNotIn("private-test-token", repr(status))

    def test_status_reports_missing_gateway_as_unavailable(self):
        status = networking_status({})
        self.assertFalse(status["research_available"])
        self.assertEqual("unavailable", status["backend"])


    def test_feedback_roundtrip_uses_signed_gateway_and_returns_aggregate_context(self):
        env = {
            "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
            "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
            "DW_TERMINAL_INSTALLATION_TOKEN": "private-test-token-value-which-is-long-enough",
        }
        calls = []
        def fake_open(request, timeout=0):
            calls.append(request)
            if request.full_url.endswith("/v1/terminal/feedback"):
                return _Response({"recorded": True, "message_id": 12, "rating": "too_long"})
            return _Response({"ratings": {"too_long": 2, "helpful": 1}, "window_days": 30})
        with patch("dw_engine.networking.build_opener") as opener:
            opener.return_value.open.side_effect = fake_open
            result = record_conversation_feedback(12, "too_long", "b" * 64, 120, env=env)
            context = conversation_feedback_context(env=env)
        self.assertTrue(result["recorded"])
        self.assertIn("too_long=2", context)
        self.assertEqual(2, len(calls))
        self.assertEqual("POST", calls[0].get_method())
        self.assertEqual("GET", calls[1].get_method())
        self.assertNotIn("private-test-token", calls[0].full_url)
        self.assertNotIn(b"private-test-token", calls[0].data or b"")

    def test_read_public_source_uses_authenticated_gateway(self):
        env = {
            "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
            "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
            "DW_TERMINAL_INSTALLATION_TOKEN": "private-test-token-value-which-is-long-enough",
        }
        payload = {
            "url": "https://docs.example.org/reference",
            "title": "Reference",
            "text": "Full source page content " * 12,
            "content_type": "text/html",
        }
        with patch("dw_engine.networking.build_opener") as opener:
            opener.return_value.open.return_value = _Response(payload)
            result = read_public_source("https://docs.example.org/reference", env=env)
        self.assertEqual(result["title"], "Reference")
        self.assertIn("Full source page", result["text"])
        request = opener.return_value.open.call_args.args[0]
        self.assertTrue(request.full_url.startswith("https://dw.example/v1/research/read?"))
        self.assertEqual("GET", request.get_method())
        self.assertNotIn("private-test-token", request.full_url)

    def test_read_public_source_rejects_non_https_target(self):
        with self.assertRaises(ValueError):
            read_public_source("http://docs.example.org/reference", env={})

    def test_search_uses_gateway_and_filters_non_https_links(self):
        env = {
            "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
            "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
            "DW_TERMINAL_INSTALLATION_TOKEN": "private-test-token-value-which-is-long-enough",
        }
        payload = {"source": "duckduckgo_html", "results": [
            {"title": "HTTP", "snippet": "Hypertext Transfer Protocol", "url": "https://developer.mozilla.org/en-US/docs/Web/HTTP"},
            {"title": "bad", "snippet": "bad", "url": "http://attacker.example/"},
        ]}
        with patch("dw_engine.networking.build_opener") as opener:
            opener.return_value.open.return_value = _Response(payload)
            result = search_public_information("HTTP protocol", env=env)
        self.assertEqual(1, len(result["results"]))
        self.assertEqual("HTTP", result["results"][0]["title"])
        request = opener.return_value.open.call_args.args[0]
        self.assertTrue(request.full_url.startswith("https://dw.example/v1/research/search?"))
        self.assertNotIn("private-test-token", request.full_url)
        self.assertNotIn(b"private-test-token", request.data or b"")


if __name__ == "__main__":
    unittest.main()
