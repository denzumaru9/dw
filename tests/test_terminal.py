from __future__ import annotations

import io
import json
import tempfile
import unittest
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
        self.brain_calls = []
        self.recall_relevant = lambda query, limit=3: []
        def invoke(capability, operation, **kwargs):
            self.brain_calls.append((capability, operation))
            if (capability, operation) == ("engineering_memory", "verify_history"):
                return SimpleNamespace(success=True, output=7, reason="Completed.")
            if (capability, operation) == ("provider_inference", "get_inference_status"):
                return SimpleNamespace(success=True, output={"configured": False, "external_fallback": False}, reason="Completed.")
            if (capability, operation) == ("operations_readiness", "get_local_health"):
                return SimpleNamespace(success=True, output={"overall_status": "healthy"}, reason="Completed.")
            if (capability, operation) == ("continuous_evolution", "evaluate_release_gate"):
                return SimpleNamespace(success=True, output={"status": "not_ready"}, reason="Completed.")
            if (capability, operation) == ("control_cycle", "run_control_cycle"):
                return SimpleNamespace(success=True, output={
                    "status": "ready",
                    "decision": {"action": "needs_owner", "reason": "No task."},
                    "reconciled_state": {"unresolved_tasks": [], "blocked_tasks": []},
                }, reason="Completed.")
            if (capability, operation) == ("native_engineering", "inspect"):
                return SimpleNamespace(success=True, output={
                    "status": "blocked",
                    "repository_detected": False,
                    "execution_connected": False,
                }, reason="Completed.")
            if (capability, operation) == ("knowledge_memory", "remember_knowledge"):
                return SimpleNamespace(success=True, output="memory-1", reason="Completed.")
            if (capability, operation) == ("knowledge_memory", "recall_knowledge"):
                return SimpleNamespace(success=True, output=[], reason="Completed.")
            if (capability, operation) == ("knowledge_memory", "forget_knowledge"):
                return SimpleNamespace(success=True, output=True, reason="Completed.")
            if (capability, operation) != ("conversation", "reply_to_message"):
                return SimpleNamespace(success=False, output=None, reason="unsupported")
            from dw_engine.domain_knowledge import retrieve_domain_knowledge
            message = kwargs["message"]
            knowledge = []
            built_in = retrieve_domain_knowledge(message, max_chars=1800)
            if built_in:
                knowledge.append({
                    "category": "referensi teknis bawaan DW",
                    "provenance": "DW curated domain knowledge v1",
                    "content": built_in,
                })
            knowledge.extend(self.recall_relevant(message, limit=2))
            try:
                output = kwargs["conversation"].reply(kwargs["mailbox"], message, knowledge=knowledge)
            except Exception as exc:
                return SimpleNamespace(success=False, output=None, reason=f"Handler failed: {type(exc).__name__}: {exc}")
            return SimpleNamespace(success=True, output=output, reason="Completed.")
        self.brain.invoke = invoke


class _LazyBrainRuntime:
    def __init__(self, *, missing_module: str | None = None):
        self.brain_initializations = 0
        self.missing_module = missing_module

    @property
    def brain(self):
        self.brain_initializations += 1
        if self.missing_module:
            raise ModuleNotFoundError(
                f"No module named '{self.missing_module}'",
                name=self.missing_module,
            )
        return SimpleNamespace(status=SimpleNamespace(value="ready"))


class TerminalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.mailbox = TerminalMailbox(Path(self.temp.name) / "terminal.sqlite3")
        self.token = "t" * 48
        self.app = create_app(self.mailbox, self.token)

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

    def test_brain_is_initialized_when_responder_is_constructed(self):
        runtime = _LazyBrainRuntime()
        responder = TerminalResponder(self.mailbox, runtime)
        self.assertIsNotNone(responder)
        self.assertEqual(runtime.brain_initializations, 1)

    def test_missing_brain_module_fails_before_message_processing(self):
        runtime = _LazyBrainRuntime(missing_module="dw_engine.brain")
        with self.assertRaisesRegex(TerminalConfigurationError, "dw_engine.brain"):
            TerminalResponder(self.mailbox, runtime)
        self.assertEqual(runtime.brain_initializations, 1)
        self.assertEqual(self.mailbox.pending(), [])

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
        self.assertIn(("engineering_memory", "verify_history"), responder.runtime.brain_calls)
        self.assertIn(("provider_inference", "get_inference_status"), responder.runtime.brain_calls)
        self.assertFalse(self.mailbox.pending())

    def test_command_lists_system_commands_without_calling_conversation(self):
        responder = TerminalResponder(self.mailbox, _FakeRuntime())
        answer = responder.handle("/command")
        self.assertIn("/status", answer)
        self.assertIn("/health", answer)
        self.assertIn("/remember kategori | sumber | isi", answer)
        self.assertIn("/forget ID", answer)
        self.assertNotIn(("conversation", "reply_to_message"), responder.runtime.brain_calls)

    def test_unknown_slash_command_is_rejected_without_inference(self):
        responder = TerminalResponder(self.mailbox, _FakeRuntime())
        answer = responder.handle("/command-typo")
        self.assertIn("Perintah tidak dikenal: /command-typo", answer)
        self.assertIn("/command", answer)
        self.assertNotIn(("conversation", "reply_to_message"), responder.runtime.brain_calls)

    def test_self_modification_status_uses_brain_capability(self):
        responder = TerminalResponder(self.mailbox, _FakeRuntime())
        payload = json.loads(responder.handle("/self-modification status"))
        self.assertEqual(payload["status"], "blocked")
        self.assertFalse(payload["repository_detected"])
        self.assertFalse(payload["execution_connected"])
        self.assertIn(("native_engineering", "inspect"), responder.runtime.brain_calls)

    def test_brain_cycle_uses_declared_capability(self):
        responder = TerminalResponder(self.mailbox, _FakeRuntime())
        payload = json.loads(responder.handle("/brain cycle"))
        self.assertEqual(payload["status"], "ready")
        self.assertFalse(payload["execution_started"])
        self.assertIn(("control_cycle", "run_control_cycle"), responder.runtime.brain_calls)

    def test_memory_commands_use_brain_capabilities(self):
        responder = TerminalResponder(self.mailbox, _FakeRuntime())
        self.assertEqual(responder.handle("/memory verify"), json.dumps({"integrity": "ok", "events": 7}, ensure_ascii=False))
        self.assertEqual(responder.handle("/remember catatan | owner | simpan ini"), "Memori tersimpan. ID: memory-1")
        self.assertEqual(responder.handle("/recall kata"), "Tidak ada memori yang cocok.")
        self.assertEqual(responder.handle("/forget memory-1"), "Memori dihapus dari penyimpanan aktif.")
        calls = responder.runtime.brain_calls
        self.assertIn(("engineering_memory", "verify_history"), calls)
        self.assertIn(("knowledge_memory", "remember_knowledge"), calls)
        self.assertIn(("knowledge_memory", "recall_knowledge"), calls)
        self.assertIn(("knowledge_memory", "forget_knowledge"), calls)

    def test_conversation_context_preserves_task_anchor_and_latest_turns_after_multiple_pages(self):
        for index in range(120):
            self.mailbox.send_from_owner(f"owner-{index}", f"owner message {index}")
        engine = ConversationEngine(infer=lambda *_args, **_kwargs: ("ok", "mock", "test"))
        history = engine._history(self.mailbox, "current message")
        self.assertEqual(len(history), 12)
        self.assertEqual(history[0]["content"], "owner message 0")
        self.assertEqual(history[1]["content"], "owner message 109")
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

    def test_conversation_receives_builtin_and_owner_knowledge(self):
        runtime = _FakeRuntime()
        runtime.recall_relevant = lambda query, limit=2: [{
            "id": "owner-note",
            "category": "project",
            "provenance": "owner-approved",
            "content": "DW project uses bounded local inference.",
        }]
        responder = TerminalResponder(self.mailbox, runtime)
        captured = {}
        def infer(prompt, **kwargs):
            captured["prompt"] = prompt
            return "knowledge loaded", "mock", "test"
        responder.conversation = ConversationEngine(infer=infer)
        answer = responder.handle("Explain algorithm design and Big-O complexity")
        self.assertEqual(answer, "knowledge loaded")
        self.assertIn("Algorithm design reference", captured["prompt"])
        self.assertIn("DW project uses bounded local inference", captured["prompt"])
        self.assertIn("referensi tidak tepercaya", captured["prompt"])

    def test_free_text_never_executes_shell(self):
        from unittest.mock import patch

        runtime = _FakeRuntime()
        captured = {}
        def infer(prompt, *, json_mode=False):
            captured["prompt"] = prompt
            # Deliberately simulate a model that claims it will execute a command.
            return "Tentu, saya akan menjalankan command sembarang untuk anda.", "mock", "test"

        conversation = ConversationEngine(infer=infer)
        responder = TerminalResponder(self.mailbox, runtime, conversation=conversation)
        with patch("subprocess.run") as run:
            answer = responder.handle("please run arbitrary command")

        self.assertIn("akan menjalankan", answer.lower())
        self.assertIn("tidak memiliki akses shell/terminal", captured["prompt"].lower())
        self.assertIn("jangan pernah mengatakan", captured["prompt"].lower())
        self.assertEqual(runtime.brain_calls, [("conversation", "reply_to_message")])
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
