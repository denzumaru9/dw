from __future__ import annotations

import io
import time
import unittest
import urllib.error
from unittest.mock import patch

from dw_engine.terminal_runner import _ResponderDeadlineExceeded, _cloudflare_inference, _handle_with_timeout, _request


class CloudflareWorkersAiGatewayTests(unittest.TestCase):
    def test_inference_uses_authenticated_worker_route_and_bounded_options(self):
        with patch("dw_engine.terminal_runner._request", return_value={"text": "jawaban DW"}) as request:
            result = _cloudflare_inference(
                "https://dw.example", "dw-owner", "t" * 48, "prompt aman"
            )
        self.assertEqual(result, ("jawaban DW", "cloudflare_workers_ai", "@cf/zai-org/glm-4.7-flash"))
        request.assert_called_once_with(
            "https://dw.example", "dw-owner", "t" * 48, "POST", "/v1/terminal/inference",
            {"prompt": "prompt aman", "max_tokens": 2048, "temperature": 0.1},
            timeout_seconds=150,
        )

    def test_inference_fails_closed_without_direct_provider_fallback(self):
        from llm_provider import ProviderError
        with patch("dw_engine.terminal_runner._request", side_effect=RuntimeError("private details")) as request:
            with self.assertRaises(ProviderError):
                _cloudflare_inference("https://dw.example", "dw-owner", "t" * 48, "prompt")
        request.assert_called_once()

    def test_json_mode_is_rejected_before_any_request(self):
        from llm_provider import ProviderError
        with patch("dw_engine.terminal_runner._request") as request:
            with self.assertRaises(ProviderError):
                _cloudflare_inference("https://dw.example", "dw-owner", "t" * 48, "prompt", json_mode=True)
        request.assert_not_called()


class TerminalRunnerDiagnosticTests(unittest.TestCase):
    def test_cloudflare_error_envelope_exposes_only_numeric_code(self):
        body = (
            b'{"success":false,"errors":[{"code":1010,'
            b'"message":"Sensitive provider detail must not be logged"}],"messages":[]}'
        )
        error = urllib.error.HTTPError(
            "https://example.invalid/v1/terminal/runner/claim",
            403,
            "Forbidden",
            {
                "Content-Type": "application/json",
                "Server": "cloudflare",
                "cf-ray": "aabbccddeeff0011-IAD",
            },
            io.BytesIO(body),
        )
        with patch("dw_engine.terminal_runner.urllib.request.urlopen", side_effect=error) as mocked:
            with self.assertRaises(RuntimeError) as raised:
                _request(
                    "https://example.invalid",
                    "dw-owner",
                    "t" * 48,
                    "POST",
                    "/v1/terminal/runner/claim",
                    {"limit": 10},
                )
        request = mocked.call_args.args[0]
        self.assertEqual(request.get_header("User-agent"), "DW-Terminal-Runner/1.0")
        message = str(raised.exception)
        self.assertIn("code=cloudflare_error_1010", message)
        self.assertIn("upstream_code=1010", message)
        self.assertIn("request_id=aabbccddeeff0011-IAD", message)
        self.assertIn("json_shape=object", message)
        self.assertIn("json_keys=errors,messages,success", message)
        self.assertIn("first_error_keys=code,message", message)
        self.assertIn("body_fingerprint=", message)
        self.assertNotIn("Sensitive provider detail", message)

    def test_worker_error_code_is_preserved_without_body_text(self):
        body = b'{"error":"installation_revoked","request_id":"safe-request-123"}'
        error = urllib.error.HTTPError(
            "https://example.invalid/v1/terminal/runner/claim",
            403,
            "Forbidden",
            {"Content-Type": "application/json", "Server": "cloudflare"},
            io.BytesIO(body),
        )
        with patch("dw_engine.terminal_runner.urllib.request.urlopen", side_effect=error):
            with self.assertRaises(RuntimeError) as raised:
                _request(
                    "https://example.invalid",
                    "dw-owner",
                    "t" * 48,
                    "POST",
                    "/v1/terminal/runner/claim",
                    {"limit": 10},
                )
        message = str(raised.exception)
        self.assertIn("code=installation_revoked", message)
        self.assertIn("request_id=safe-request-123", message)
        self.assertNotIn("installation_revoked", message.split("request_id=")[-1])


    def test_runner_uses_latest_history_window_in_chronological_order(self):
        from tempfile import TemporaryDirectory
        from dw_engine import terminal_runner

        calls = []

        def fake_request(base, installation, token, method, path, payload=None):
            calls.append((method, path, payload))
            if path == "/v1/terminal/runner/claim":
                return {"messages": [{"id": 1001, "text": "hello"}]}
            if path == "/v1/terminal/history?before=9007199254740991&limit=50":
                return {"messages": [
                    {"id": index, "direction": "owner_to_dw",
                     "client_message_id": f"owner-{index}", "text": f"message {index}"}
                    for index in range(951, 1001)
                ], "next_cursor": 951}
            if path == "/v1/terminal/history?before=951&limit=50":
                return {"messages": [
                    {"id": index, "direction": "owner_to_dw",
                     "client_message_id": f"owner-{index}", "text": f"message {index}"}
                    for index in range(901, 951)
                ], "next_cursor": 901}
            if path == "/v1/terminal/history?before=901&limit=50":
                return {"messages": [], "next_cursor": 901}
            if path == "/v1/terminal/runner/reply":
                return {"message": {"id": 1002}}
            self.fail(f"Unexpected gateway path: {path}")

        with TemporaryDirectory() as temp:
            environment = {
                "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
                "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
                "DW_TERMINAL_INSTALLATION_TOKEN": "t" * 48,
                "RUNNER_TEMP": temp,
                "DW_TERMINAL_RUNTIME_ROOT": str(__import__("pathlib").Path(temp) / "runtime-context"),
            }
            with (
                patch.dict("os.environ", environment),
                patch("dw_engine.terminal_runner._request", side_effect=fake_request),
                patch("dw_engine.terminal_runner.Runtime"),
                patch("dw_engine.terminal_runner.TerminalMailbox") as mailbox,
                patch("dw_engine.terminal_runner.TerminalResponder") as responder,
            ):
                responder.return_value.handle.return_value = "hello back"
                self.assertEqual(0, terminal_runner.main())

        claim_call = next(call for call in calls if call[1] == "/v1/terminal/runner/claim")
        self.assertEqual({"limit": 1}, claim_call[2])
        history_calls = [call for call in calls if call[1].startswith("/v1/terminal/history?")]
        self.assertEqual(
            ["/v1/terminal/history?before=9007199254740991&limit=50",
             "/v1/terminal/history?before=951&limit=50",
             "/v1/terminal/history?before=901&limit=50"],
            [call[1] for call in history_calls],
        )
        self.assertEqual(100, mailbox.return_value.send_from_owner.call_count +
                         mailbox.return_value.send_from_dw.call_count)
        replayed = mailbox.return_value.send_from_owner.call_args_list
        self.assertEqual("owner-901", replayed[0].args[0])
        self.assertEqual("owner-1000", replayed[-1].args[0])
        reply = next(call for call in calls if call[1] == "/v1/terminal/runner/reply")
        self.assertEqual({"message_id": 1001, "text": "hello back"}, reply[2])

    def test_runner_caps_reverse_rehydration_at_newest_500_rows(self):
        from tempfile import TemporaryDirectory
        from dw_engine import terminal_runner

        history_paths = []

        def fake_request(base, installation, token, method, path, payload=None):
            if path == "/v1/terminal/runner/claim":
                return {"messages": [{"id": 600, "text": "current"}]}
            if path.startswith("/v1/terminal/history?before="):
                history_paths.append(path)
                cursor = int(path.split("before=", 1)[1].split("&", 1)[0])
                upper = 599 if cursor == 9_007_199_254_740_991 else cursor - 1
                lower = upper - 49
                return {
                    "messages": [
                        {"id": index, "direction": "owner_to_dw",
                         "client_message_id": f"owner-{index}", "text": f"message {index}"}
                        for index in range(lower, upper + 1)
                    ],
                    "next_cursor": lower,
                }
            if path == "/v1/terminal/runner/reply":
                return {"message": {"id": 552}}
            self.fail(f"Unexpected gateway path: {path}")

        with TemporaryDirectory() as temp:
            environment = {
                "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
                "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
                "DW_TERMINAL_INSTALLATION_TOKEN": "t" * 48,
                "RUNNER_TEMP": temp,
            }
            with (
                patch.dict("os.environ", environment),
                patch("dw_engine.terminal_runner._request", side_effect=fake_request),
                patch("dw_engine.terminal_runner.Runtime"),
                patch("dw_engine.terminal_runner.TerminalMailbox") as mailbox,
                patch("dw_engine.terminal_runner.TerminalResponder") as responder,
            ):
                responder.return_value.handle.return_value = "reply"
                self.assertEqual(0, terminal_runner.main())

        self.assertEqual(10, len(history_paths))
        self.assertEqual(500, mailbox.return_value.send_from_owner.call_count)
        replayed = mailbox.return_value.send_from_owner.call_args_list
        self.assertEqual("owner-100", replayed[0].args[0])
        self.assertEqual("owner-599", replayed[-1].args[0])

    def test_runner_rejects_non_advancing_history_cursor_before_reply(self):
        from tempfile import TemporaryDirectory
        from dw_engine import terminal_runner

        def fake_request(base, installation, token, method, path, payload=None):
            if path == "/v1/terminal/runner/claim":
                return {"messages": [{"id": 7, "text": "hello"}]}
            if path == "/v1/terminal/history?before=9007199254740991&limit=50":
                return {
                    "messages": [{"id": 1, "direction": "owner_to_dw",
                                  "client_message_id": "owner-1", "text": "hello"}],
                    "next_cursor": 9007199254740991,
                }
            self.fail(f"Unexpected gateway path: {path}")

        with TemporaryDirectory() as temp:
            environment = {
                "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
                "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
                "DW_TERMINAL_INSTALLATION_TOKEN": "t" * 48,
                "RUNNER_TEMP": temp,
            }
            with (
                patch.dict("os.environ", environment),
                patch("dw_engine.terminal_runner._request", side_effect=fake_request),
                patch("dw_engine.terminal_runner.Runtime"),
                patch("dw_engine.terminal_runner.TerminalMailbox"),
                patch("dw_engine.terminal_runner.TerminalResponder") as responder,
            ):
                with self.assertRaisesRegex(SystemExit, "Invalid conversation history cursor"):
                    terminal_runner.main()
        responder.return_value.handle.assert_not_called()


    def test_empty_queue_exits_without_initializing_runtime_or_loading_history(self):
        from dw_engine import terminal_runner

        with (
            patch.dict("os.environ", {
                "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
                "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
                "DW_TERMINAL_INSTALLATION_TOKEN": "t" * 48,
            }),
            patch("dw_engine.terminal_runner._request",
                  return_value={"messages": []}) as request,
            patch("dw_engine.terminal_runner.Runtime") as runtime,
            patch("dw_engine.terminal_runner.TerminalMailbox") as mailbox,
        ):
            self.assertEqual(0, terminal_runner.main())

        request.assert_called_once()
        runtime.assert_not_called()
        mailbox.assert_not_called()

    def test_runner_rejects_malformed_claim_instead_of_reporting_success(self):
        from tempfile import TemporaryDirectory
        from dw_engine import terminal_runner

        malformed_messages = [
            {"id": True, "text": "hello"},
            {"id": 7, "text": ""},
            {"id": 7, "text": "x" * 4001},
        ]
        for malformed in malformed_messages:
            with self.subTest(message=malformed):
                with TemporaryDirectory() as temp:
                    environment = {
                        "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
                        "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
                        "DW_TERMINAL_INSTALLATION_TOKEN": "t" * 48,
                        "RUNNER_TEMP": temp,
                    }
                    with (
                        patch.dict("os.environ", environment),
                        patch("dw_engine.terminal_runner._request",
                              return_value={"messages": [malformed]}) as request,
                        patch("dw_engine.terminal_runner.Runtime"),
                        patch("dw_engine.terminal_runner.TerminalMailbox"),
                        patch("dw_engine.terminal_runner.TerminalResponder") as responder,
                    ):
                        with self.assertRaisesRegex(SystemExit, "Invalid claimed message"):
                            terminal_runner.main()
                    self.assertEqual(1, request.call_count)
                    responder.return_value.handle.assert_not_called()

    def test_deadline_aborts_full_run_without_sending_failure_reply(self):
        from tempfile import TemporaryDirectory
        from dw_engine import terminal_runner

        def fake_request(base, installation, token, method, path, payload=None):
            if path == "/v1/terminal/runner/claim":
                return {"messages": [{"id": 7, "text": "hello"}]}
            if path == "/v1/terminal/history?before=9007199254740991&limit=50":
                return {"messages": [], "next_cursor": 9007199254740991}
            self.fail(f"Unexpected gateway path: {path}")

        with TemporaryDirectory() as temp:
            environment = {
                "DW_TERMINAL_GATEWAY_URL": "https://dw.example",
                "DW_TERMINAL_INSTALLATION_ID": "dw-owner",
                "DW_TERMINAL_INSTALLATION_TOKEN": "t" * 48,
                "RUNNER_TEMP": temp,
            }
            with (
                patch.dict("os.environ", environment),
                patch("dw_engine.terminal_runner._request", side_effect=fake_request) as request,
                patch("dw_engine.terminal_runner.Runtime"),
                patch("dw_engine.terminal_runner.TerminalMailbox"),
                patch("dw_engine.terminal_runner.TerminalResponder") as responder,
                patch("dw_engine.terminal_runner._handle_with_timeout",
                      side_effect=_ResponderDeadlineExceeded("deadline")),
            ):
                with self.assertRaisesRegex(SystemExit, "runner stopped safely"):
                    terminal_runner.main()

        self.assertEqual(2, request.call_count)
        responder.return_value.handle.assert_not_called()

    def test_responder_is_interrupted_when_it_exceeds_deadline(self):
        class StalledResponder:
            def handle(self, _message):
                time.sleep(1)

        started = time.monotonic()
        with self.assertRaisesRegex(_ResponderDeadlineExceeded, "execution deadline"):
            _handle_with_timeout(StalledResponder(), "test", timeout_seconds=0.05)
        self.assertLess(time.monotonic() - started, 0.5)



if __name__ == "__main__":
    unittest.main()
