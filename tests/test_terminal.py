from __future__ import annotations

import io
import json
import os
import sqlite3
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

from dw_engine.terminal import (
    TerminalConfigurationError,
    TerminalMailbox,
    TerminalResponder,
    create_app,
    notify_owner,
)
from dw_engine.conversation import ConversationEngine


class _FakeRuntime:
    def __init__(self):
        self.config = SimpleNamespace(repository=Path("/tmp/dw-fixture"))
        self.memory = SimpleNamespace(verify=lambda: 7)
        self.brain = SimpleNamespace(
            status=SimpleNamespace(value="ready"),
            run_cycle=lambda: {
                "status": "ready",
                "decision": {"action": "needs_owner", "reason": "No task."},
                "reconciled_state": {"unresolved_tasks": [], "blocked_tasks": []},
            },
        )
        self.recall_relevant = lambda query, limit=3: []


class TerminalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.mailbox = TerminalMailbox(Path(self.temp.name) / "terminal.sqlite3")
        self.token = "t" * 48
        self.app = create_app(self.mailbox, self.token)

    def test_mailbox_connection_context_closes_handle_on_success_and_error(self):
        with self.mailbox._connect() as db:
            self.assertEqual(db.execute("SELECT 1").fetchone()[0], 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")

        failed_db = None
        with self.assertRaisesRegex(RuntimeError, "fixture failure"):
            with self.mailbox._connect() as failed_db:
                raise RuntimeError("fixture failure")
        with self.assertRaises(sqlite3.ProgrammingError):
            failed_db.execute("SELECT 1")

    def request(self, method, path, *, token=None, payload=None):
        raw = b"" if payload is None else json.dumps(payload).encode()
        environ = {
            "REQUEST_METHOD": method,
            "PATH_INFO": path.split("?", 1)[0],
            "QUERY_STRING": path.split("?", 1)[1] if "?" in path else "",
            "CONTENT_LENGTH": str(len(raw)),
            "wsgi.input": io.BytesIO(raw),
        }
        if token is not None:
            environ["HTTP_AUTHORIZATION"] = f"Bearer {token}"
        captured = {}
        def start_response(status, headers):
            captured["status"] = status
            captured["headers"] = dict(headers)
        body = b"".join(self.app(environ, start_response))
        return captured["status"], json.loads(body.decode())

    def test_mailbox_rejects_world_accessible_database_directory(self):
        shared = Path(self.temp.name) / "shared"
        shared.mkdir(mode=0o755)
        shared.chmod(0o755)
        with self.assertRaisesRegex(TerminalConfigurationError, "must be private"):
            TerminalMailbox(shared / "unsafe.sqlite3")

    def test_short_owner_token_is_rejected(self):
        with self.assertRaises(TerminalConfigurationError):
            create_app(self.mailbox, "too-short")

    def test_health_is_minimal_and_owner_routes_require_auth(self):
        status, payload = self.request("GET", "/health")
        self.assertEqual(status, "200 OK")
        self.assertEqual(payload, {"ok": True, "service": "dw-terminal"})
        status, payload = self.request("GET", "/v1/terminal/inbox")
        self.assertEqual(status, "401 Unauthorized")
        self.assertEqual(payload["error"], "unauthorized")

    def test_owner_api_rate_limit_blocks_repeated_requests(self):
        for _ in range(60):
            status, _ = self.request("GET", "/v1/terminal/history")
            self.assertEqual(status, "401 Unauthorized")
        status, payload = self.request("GET", "/v1/terminal/history")
        self.assertEqual(status, "429 Too Many Requests")
        self.assertEqual(payload["error"], "rate_limited")

    def test_owner_message_is_processed_and_reply_is_pollable(self):
        status, payload = self.request(
            "POST", "/v1/terminal/messages", token=self.token,
            payload={"message_id": "mobile-1", "text": "/status"},
        )
        self.assertEqual(status, "202 Accepted")
        self.assertEqual(payload["message"]["status"], "pending")
        responder = TerminalResponder(self.mailbox, _FakeRuntime())
        self.assertEqual(responder.process_pending(), 1)
        status, payload = self.request(
            "GET", "/v1/terminal/history?after=0", token=self.token
        )
        self.assertEqual(status, "200 OK")
        self.assertEqual(len(payload["messages"]), 2)
        self.assertEqual(payload["messages"][0]["direction"], "owner_to_dw")
        self.assertEqual(payload["messages"][1]["direction"], "dw_to_owner")
        self.assertIn('"brain_status": "ready"', payload["messages"][1]["text"])
        self.assertFalse(self.mailbox.pending())

    def test_conversation_context_uses_latest_turns_after_multiple_pages(self):
        for index in range(120):
            self.mailbox.send_from_owner(f"owner-{index}", f"owner message {index}")
        engine = ConversationEngine(infer=lambda *_args, **_kwargs: ("ok", "mock", "test"))
        history = engine._history(self.mailbox, "current message")
        self.assertEqual(len(history), 12)
        self.assertEqual(history[0]["content"], "owner message 108")
        self.assertEqual(history[-1]["content"], "owner message 119")

    def test_idempotency_rejects_reusing_id_for_different_body(self):
        first = self.mailbox.send_from_owner("same-id", "hello")
        second = self.mailbox.send_from_owner("same-id", "hello")
        self.assertEqual(first["id"], second["id"])
        with self.assertRaises(ValueError):
            self.mailbox.send_from_owner("same-id", "different")

    def test_dw_can_send_proactive_owner_notification(self):
        self.assertTrue(notify_owner("DW status update", self.mailbox.path))
        history = self.mailbox.list_history(after=0, limit=10)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["direction"], "dw_to_owner")
        self.assertEqual(history[0]["text"], "DW status update")

    def test_memory_command_failures_do_not_echo_exception_text(self):
        class FailingRuntime:
            def remember(self, *_args, **_kwargs):
                raise RuntimeError("private path /owner/secret")

            def recall(self, *_args, **_kwargs):
                raise RuntimeError("private provider detail")

            def forget(self, *_args, **_kwargs):
                raise RuntimeError("private database path")

        responder = TerminalResponder(self.mailbox, FailingRuntime())
        cases = [
            ("remember", "/remember project | owner | note"),
            ("recall", "/recall note"),
            ("forget", "/forget item-1"),
        ]
        for label, command in cases:
            with self.subTest(command=label):
                result = responder.handle(command)
                self.assertIn("RuntimeError", result)
                self.assertNotIn("private", result)
                self.assertNotIn("secret", result)
                self.assertNotIn("provider", result)
                self.assertNotIn("database", result)

    def test_free_text_never_executes_shell(self):
        responder = TerminalResponder(self.mailbox, _FakeRuntime())
        answer = responder.handle("please run arbitrary command")
        self.assertIn("runtime penalaran lokal belum tersedia", answer.lower())
        self.assertIn("tidak ada layanan ai berbayar", answer.lower())
        self.assertIn("fallback eksternal", answer.lower())

    def test_process_pending_recovers_persisted_reply_without_reprocessing(self):
        owner = self.mailbox.send_from_owner("owner-crash", "/status")
        self.mailbox.send_from_dw(f"reply:{owner['id']}", "persisted reply")
        responder = TerminalResponder(self.mailbox, _FakeRuntime())
        with patch.object(responder, "handle") as handle:
            self.assertEqual(responder.process_pending(), 1)
        handle.assert_not_called()
        self.assertFalse(self.mailbox.pending())
        self.assertEqual(
            self.mailbox.existing_reply(owner["id"])["text"],
            "persisted reply",
        )

    def test_process_pending_runtime_failure_returns_safe_diagnostic(self):
        self.mailbox.send_from_owner("owner-failure", "free text")
        responder = TerminalResponder(self.mailbox, None)
        self.assertEqual(responder.process_pending(), 1)
        reply = self.mailbox.existing_reply(1)
        self.assertIsNotNone(reply)
        self.assertIn("AttributeError", reply["text"])
        self.assertNotIn("private", reply["text"])
        self.assertNotIn("secret", reply["text"])

    def test_process_pending_responder_failure_redacts_exception_detail(self):
        owner = self.mailbox.send_from_owner("owner-responder-failure", "free text")
        responder = TerminalResponder(self.mailbox, _FakeRuntime())
        with patch.object(
            responder,
            "handle",
            side_effect=RuntimeError("private /owner/secret path"),
        ):
            self.assertEqual(responder.process_pending(), 1)
        reply = self.mailbox.existing_reply(owner["id"])
        self.assertIn("RuntimeError", reply["text"])
        self.assertNotIn("private", reply["text"])
        self.assertNotIn("secret", reply["text"])
        self.assertNotIn("/owner", reply["text"])


class TerminalHttpRuntimeIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / "home"
        self.home.mkdir(mode=0o700)
        self.db = self.root / "terminal.sqlite3"
        self.token = "codespaces-test-token-" + "t" * 48
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        environment = os.environ.copy()
        environment.update({
            "HOME": str(self.home),
            "DW_TERMINAL_OWNER_TOKEN": self.token,
            "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
        })
        self.process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "dw_engine.terminal",
                "serve",
                "--root",
                str(self.root),
                "--db",
                str(self.db),
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
            ],
            cwd=Path(__file__).resolve().parents[1],
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(self._stop_server)

    def _stop_server(self):
        try:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=5)
        finally:
            # Popen does not close PIPE wrappers when the child exits.
            for stream in (self.process.stdout, self.process.stderr):
                if stream is not None and not stream.closed:
                    stream.close()

    def test_stop_server_closes_output_streams(self):
        self.assertFalse(self.process.stdout.closed)
        self.assertFalse(self.process.stderr.closed)
        self._stop_server()
        self.assertTrue(self.process.stdout.closed)
        self.assertTrue(self.process.stderr.closed)

    def _request(self, method, path, *, payload=None):
        raw = b"" if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=raw if method != "GET" else None,
            method=method,
            headers={
                "Authorization": "Bearer " + self.token,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            response = urllib.request.urlopen(request, timeout=5)
        except urllib.error.HTTPError as error:
            response = error
        body = json.loads(response.read().decode("utf-8"))
        return response.status, response.headers.get("X-DW-Request-Id"), body

    def _wait_for_server(self):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                stdout = self.process.stdout.read() if self.process.stdout else ""
                stderr = self.process.stderr.read() if self.process.stderr else ""
                self.fail(f"Terminal server exited: stdout={stdout!r} stderr={stderr!r}")
            try:
                status, request_id, payload = self._request("GET", "/health")
                if status == 200 and request_id and payload["ok"]:
                    return request_id
            except (OSError, urllib.error.URLError, json.JSONDecodeError):
                time.sleep(0.1)
        self.fail("Terminal server did not become healthy.")

    def test_codespaces_http_runtime_round_trip_and_reconnect(self):
        health_request_id = self._wait_for_server()
        self.assertRegex(health_request_id, r"^[0-9a-f-]{36}$")

        message_id = "codespaces-roundtrip-1"
        send = lambda: self._request(
            "POST",
            "/v1/terminal/messages",
            payload={"message_id": message_id, "text": "/status"},
        )
        status, send_request_id, accepted = send()
        self.assertEqual(status, 202)
        self.assertRegex(send_request_id, r"^[0-9a-f-]{36}$")
        source_id = accepted["message"]["id"]
        self.assertEqual(accepted["message"]["client_message_id"], message_id)

        duplicate_status, duplicate_request_id, duplicate = send()
        self.assertEqual(duplicate_status, 202)
        self.assertNotEqual(duplicate_request_id, send_request_id)
        self.assertEqual(duplicate["message"]["id"], source_id)

        conflict_status, conflict_request_id, conflict = self._request(
            "POST",
            "/v1/terminal/messages",
            payload={"message_id": message_id, "text": "/health"},
        )
        self.assertEqual(conflict_status, 400)
        self.assertRegex(conflict_request_id, r"^[0-9a-f-]{36}$")
        self.assertEqual(conflict["error"], "invalid_request")

        deadline = time.monotonic() + 10
        history = None
        while time.monotonic() < deadline:
            status, history_request_id, history = self._request(
                "GET", "/v1/terminal/history?after=0&limit=50"
            )
            self.assertEqual(status, 200)
            self.assertRegex(history_request_id, r"^[0-9a-f-]{36}$")
            replies = [
                item for item in history["messages"]
                if item["client_message_id"] == f"reply:{source_id}"
            ]
            owners = [item for item in history["messages"] if item["id"] == source_id]
            if (len(replies) == 1 and replies[0]["status"] == "delivered"
                    and len(owners) == 1 and owners[0]["status"] == "processed"):
                break
            time.sleep(0.1)
        self.assertIsNotNone(history)
        owner = next(item for item in history["messages"] if item["id"] == source_id)
        reply = next(
            item for item in history["messages"]
            if item["client_message_id"] == f"reply:{source_id}"
        )
        self.assertEqual(owner["status"], "processed")
        self.assertEqual(reply["direction"], "dw_to_owner")
        self.assertEqual(reply["text"], history["messages"][1]["text"])
        self.assertIn('"worker": "DW"', reply["text"])

        reconnect_status, reconnect_request_id, reconnect = self._request(
            "GET", f"/v1/terminal/history?after={source_id}&limit=1"
        )
        self.assertEqual(reconnect_status, 200)
        self.assertRegex(reconnect_request_id, r"^[0-9a-f-]{36}$")
        self.assertEqual(reconnect["next_cursor"], reply["id"])
        self.assertEqual(len(reconnect["messages"]), 1)
        self.assertEqual(reconnect["messages"][0]["client_message_id"], f"reply:{source_id}")
        self.assertEqual(
            len([
                item for item in history["messages"]
                if item["client_message_id"] == f"reply:{source_id}"
            ]),
            1,
        )


if __name__ == "__main__":
    unittest.main()
