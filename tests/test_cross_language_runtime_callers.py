"""Source-resolved caller checks across Python Runner, TypeScript Worker and Kotlin Terminal.

These checks prove declared call/route relationships and are not claimed as
production distributed tracing. Worker and Android runtime acceptance run separately.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CrossLanguageRuntimeCallerTests(unittest.TestCase):
    def read(self, path: str) -> str:
        return (ROOT / path).read_text(encoding="utf-8")

    def test_python_runner_to_brain_to_conversation_engine_call_chain(self):
        runner = self.read("dw_engine/terminal_runner.py")
        terminal = self.read("dw_engine/terminal.py")
        brain = self.read("dw_engine/brain/controller.py")
        governance = self.read("dw_engine/brain/governance.py")
        conversation = self.read("dw_engine/conversation.py")
        self.assertIn("ConversationEngine(", runner)
        self.assertIn("TerminalResponder(", runner)
        self.assertIn("scoped_mailbox,", runner)
        self.assertIn("inference_observer=record_inference_start", runner)
        self.assertIn("context_inference_activity[scope_key]", runner)
        self.assertIn("_conversation_context_rows(history_rows, conversation_id, session_id)", runner)
        self.assertIn('self.runtime.brain.invoke(', terminal)
        self.assertIn('"conversation"', terminal)
        self.assertIn('"reply_to_message"', terminal)
        self.assertIn('("conversation", "reply_to_message"): self._reply_to_conversation', brain)
        self.assertIn('"reply_to_message"', governance)
        self.assertIn("memory_context=self.memory_context", terminal)
        self.assertIn('"memory_context": memory_context', brain)
        self.assertIn("else engine.reply(", brain)
        self.assertIn("_format_self_model_answer(routed_value)", brain)
        self.assertIn("self_model_answer is not None", brain)
        self.assertIn("self._infer(prompt, json_mode=False)", conversation)

    def test_android_calls_and_worker_routes_resolve_to_same_terminal_contract(self):
        activity = self.read("android/app/src/main/java/id/dw/terminal/MainActivity.kt")
        api = self.read("android/app/src/main/java/id/dw/terminal/TerminalApi.kt")
        worker = self.read("services/dw-memory-gateway/src/worker.ts")
        self.assertIn("TerminalApi(serverUrl, ownerToken)", activity)
        for method in ("inbox(", "connect(", "send("):
            self.assertIn("." + method, activity)
        for route in (
            "/v1/terminal/messages", "/v1/terminal/history",
            "/v1/terminal/stream",
        ):
            self.assertIn(route, api)
        self.assertIn("/v1/terminal/runner/claim", api)
        self.assertIn("/v1/terminal/runner/reply", api)
        dispatch = (
            'if (routeName === "terminal_send") return await terminalSend',
            'if (routeName === "terminal_history") return await terminalHistory',
            'if (routeName === "terminal_claim") return await terminalClaim',
            'if (routeName === "terminal_reply") return await terminalReply',
            'if (routeName === "terminal_stream") return await terminalStream',
        )
        for edge in dispatch:
            self.assertIn(edge, worker)

    def test_worker_entrypoint_has_no_hosted_inference_path(self):
        worker = self.read("services/dw-memory-gateway/src/worker.ts")
        config = self.read("services/dw-memory-gateway/cloudflare.config.ts")
        python_inference = self.read("dw_engine/inference.py")
        self.assertIn("fetch(request: Request, env: Env", worker)
        self.assertIn("return handleMemoryRequest(request, env, executionCtx)", worker)
        self.assertIn('routeName.startsWith("terminal_")', worker)
        self.assertNotIn('"/v1/terminal/inference"', worker)
        self.assertNotIn("terminal_inference", worker)
        self.assertNotIn("env.AI.run", worker)
        self.assertNotIn("bindings.ai()", config)
        self.assertNotIn("CloudflareWorkersAIEngine", python_inference)
        self.assertNotIn("DW_WORKERS_AI_FALLBACK_ENABLED", python_inference)



if __name__ == "__main__":
    unittest.main()
