"""End-to-end contract test for one authenticated DW Terminal runner round-trip.

This test uses an in-memory gateway transport and a deterministic responder.
It exercises the real runner HTTP signing/request code without sending messages
to the production Worker or invoking a hosted inference provider.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch

from dw_engine import terminal_runner


class _Response:
    def __init__(self, payload: dict):
        self._body = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit: int = -1) -> bytes:
        return self._body


class TerminalRunnerRoundTripTests(unittest.TestCase):
    def test_claim_history_local_reply_and_gateway_persistence(self):
        installation_id = "dw-roundtrip-test"
        token = "roundtrip-test-token-" + ("x" * 40)
        calls: list[tuple[str, str, dict]] = []
        persisted_replies: list[dict] = []

        def fake_urlopen(request, timeout=0):
            method = request.get_method()
            parsed = urlsplit(request.full_url)
            path = parsed.path + (("?" + parsed.query) if parsed.query else "")
            headers = {key.lower(): value for key, value in request.header_items()}
            body = request.data or b""

            self.assertGreater(timeout, 0)
            self.assertEqual(f"Bearer {token}", headers["authorization"])
            self.assertEqual(installation_id, headers["x-dw-installation-id"])
            self.assertEqual("installation-v1", headers["x-dw-gateway-key-id"])
            self.assertEqual("DW-Terminal-Runner/1.0", headers["user-agent"])

            digest = hashlib.sha256(body).hexdigest()
            self.assertEqual(digest, headers["x-dw-body-sha256"])
            canonical = "\n".join((
                method,
                path,
                headers["x-dw-gateway-timestamp"],
                headers["x-dw-gateway-nonce"],
                digest,
                installation_id,
                "installation-v1",
            ))
            expected_signature = hmac.new(
                token.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256
            ).hexdigest()
            self.assertTrue(hmac.compare_digest(
                expected_signature, headers["x-dw-gateway-signature"]
            ))

            payload = json.loads(body.decode("utf-8")) if body else {}
            calls.append((method, path, payload))

            if method == "POST" and path == "/v1/terminal/runner/claim":
                self.assertEqual({"limit": 3}, payload)
                return _Response({"messages": [{"id": 73, "client_message_id": "owner-73", "text": "Pesan pertama."}, {"id": 75, "client_message_id": "owner-75", "text": "Pesan kedua."}, {"id": 77, "client_message_id": "owner-77", "text": "Pesan ketiga."}]})
            if method == "GET" and path == (
                "/v1/terminal/history?before=9007199254740991&limit=50"
            ):
                return _Response({
                    "messages": [],
                    "next_cursor": 9007199254740991,
                })
            if method == "POST" and path == "/v1/terminal/runner/traces":
                self.assertIn("events", payload)
                return _Response({"accepted": len(payload["events"])})
            if method == "POST" and path == "/v1/terminal/runner/reply":
                self.assertIn(payload["message_id"], {73, 75, 77})
                persisted_replies.append(payload)
                return _Response({"message": {"id": 74}})
            self.fail(f"Unexpected runner request: {method} {path}")

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "repository"
            (root / ".git").mkdir(parents=True)
            (root / "dw_engine").mkdir()
            (root / "ROADMAP.txt").write_text("test roadmap\n", encoding="utf-8")
            runner_temp = Path(temp) / "runner-temp"

            environment = {
                "DW_TERMINAL_GATEWAY_URL": "https://gateway.test",
                "DW_TERMINAL_INSTALLATION_ID": installation_id,
                "DW_TERMINAL_INSTALLATION_TOKEN": token,
                "DW_REPOSITORY_ROOT": str(root),
                "RUNNER_TEMP": str(runner_temp),
                "DW_CODING_PROVIDER": "local",
                "DW_EXTERNAL_AI_ENABLED": "false",
                "DW_WORKERS_AI_FALLBACK_ENABLED": "false",
                "DW_TASK_LEDGER_SNAPSHOT_ENABLED": "false",
            }
            with (
                patch.dict("os.environ", environment, clear=False),
                patch("urllib.request.urlopen", side_effect=fake_urlopen),
                patch("dw_engine.terminal_runner.Runtime"),
                patch("dw_engine.terminal_runner.TerminalMailbox"),
                patch("dw_engine.terminal_runner.ConversationEngine"),
                patch("dw_engine.terminal_runner.TerminalResponder") as responder,
            ):
                responder.return_value.handle.return_value = "DW: Pesan diterima dan diproses."
                self.assertEqual(0, terminal_runner.main())

        core_calls = [call for call in calls if call[1] != "/v1/terminal/runner/traces"]
        trace_calls = [call for call in calls if call[1] == "/v1/terminal/runner/traces"]
        self.assertGreaterEqual(len(trace_calls), 2)
        self.assertTrue(all(call[2].get("events") for call in trace_calls))
        self.assertEqual(
            [
                ("POST", "/v1/terminal/runner/claim", {"limit": 3}),
                ("GET", "/v1/terminal/history?before=9007199254740991&limit=50", {}),
                ("POST", "/v1/terminal/runner/reply", {"message_id": 73, "text": "DW: Pesan diterima dan diproses."}),
                ("POST", "/v1/terminal/runner/reply", {"message_id": 75, "text": "DW: Pesan diterima dan diproses."}),
                ("POST", "/v1/terminal/runner/reply", {"message_id": 77, "text": "DW: Pesan diterima dan diproses."}),
            ],
            core_calls,
        )
        self.assertEqual([
            {"message_id": 73, "text": "DW: Pesan diterima dan diproses."},
            {"message_id": 75, "text": "DW: Pesan diterima dan diproses."},
            {"message_id": 77, "text": "DW: Pesan diterima dan diproses."},
        ], persisted_replies)
        self.assertEqual(3, responder.return_value.handle.call_count)
        responder.return_value.handle.assert_any_call("Pesan pertama.")
        responder.return_value.handle.assert_any_call("Pesan kedua.")
        responder.return_value.handle.assert_any_call("Pesan ketiga.")


if __name__ == "__main__":
    unittest.main()
