import json
import unittest
from io import BytesIO
from unittest.mock import patch

from dw_engine.networking import networking_status, search_public_information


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

    def test_search_uses_gateway_and_filters_non_wikipedia_links(self):
        env = {
            "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
            "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
            "DW_TERMINAL_INSTALLATION_TOKEN": "private-test-token-value-which-is-long-enough",
        }
        payload = {"source": "Wikipedia", "results": [
            {"title": "HTTP", "extract": "Hypertext Transfer Protocol", "url": "https://en.wikipedia.org/?curid=1"},
            {"title": "bad", "extract": "bad", "url": "https://attacker.example/"},
        ]}
        with patch("dw_engine.networking.build_opener") as opener:
            opener.return_value.open.return_value = _Response(payload)
            result = search_public_information("HTTP protocol", env=env)
        self.assertEqual(1, len(result["results"]))
        self.assertEqual("HTTP", result["results"][0]["title"])
        request = opener.return_value.open.call_args.args[0]
        self.assertTrue(request.full_url.startswith("https://dw.example/v1/research/search?"))
        self.assertNotIn("private-test-token", repr(request.headers))


if __name__ == "__main__":
    unittest.main()
