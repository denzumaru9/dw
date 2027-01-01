"""Integrated multi-turn conversation acceptance through the real DW Brain facade."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dw_engine.conversation import ConversationEngine
from dw_engine.runtime import Runtime, RuntimeConfig
from dw_engine.terminal import TerminalMailbox, TerminalResponder


class BrainConversationAcceptanceTests(unittest.TestCase):
    def test_self_modification_inspection_fails_closed_outside_dw_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "isolated-runtime"
            root.mkdir()
            state = Path(directory) / "state"
            state.mkdir(mode=0o700)
            runtime = Runtime(RuntimeConfig(root, state / "engineering-memory.sqlite3"))
            result = runtime.brain.invoke("native_engineering", "inspect")
            self.assertTrue(result.success, result.reason)
            self.assertEqual(result.output["status"], "blocked")
            self.assertFalse(result.output["repository_detected"])
            self.assertFalse(result.output["owner_roadmap_grant"])
            self.assertFalse(result.output["path_allowlist_available"])
            self.assertFalse(result.output["brain_policy_enabled"])
            self.assertFalse(result.output["execution_connected"])

    def test_provider_unavailable_does_not_block_unrelated_brain_control(self):
        from llm_provider import ProviderError
        from dw_engine.brain.contracts import BrainStatus
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            state = Path(directory) / "state"
            state.mkdir(mode=0o700)
            runtime = Runtime(RuntimeConfig(root, state / "engineering-memory.sqlite3"))
            mailbox = TerminalMailbox(state / "terminal.sqlite3")

            def unavailable(_prompt, *, json_mode=False):
                raise ProviderError("fixture", "local inference is not configured")

            responder = TerminalResponder(
                mailbox, runtime, conversation=ConversationEngine(infer=unavailable)
            )
            mailbox.send_from_owner("provider-down", "Tolong jelaskan status aplikasi.")
            answer = responder.handle("Tolong jelaskan status aplikasi.")
            self.assertIn("Runtime inferensi DW yang dipilih tidak tersedia atau gagal", answer)
            self.assertIn("Tidak ada fallback otomatis ke provider lain", answer)
            self.assertNotEqual(runtime.brain.status, BrainStatus.BLOCKED)
            failures = [
                event for event in runtime.memory.events(limit=50)
                if event.get("kind") == "conversation_turn_failed"
            ]
            self.assertEqual(len(failures), 1)
            self.assertNotIn("message", failures[0].get("payload", {}))

    def test_natural_language_capability_phrases_route_to_self_model(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            runtime = Runtime(RuntimeConfig(root, Path(directory) / "memory.sqlite3"))
            messages = (
                "Jelaskan kemampuanmu saat ini. Sebutkan kemampuan yang sudah tersedia, "
                "batasan yang masih ada, dan bedakan kemampuan DW-native dengan kemampuan "
                "yang bergantung pada model inference.",
                "Sebutkan kemampuan yang tersedia dan batasan DW.",
                "Apa kemampuan DW sekarang?",
            )
            for message in messages:
                with self.subTest(message=message):
                    route = runtime.brain.select_capability_route(message)
                    self.assertEqual(route["status"], "selected")
                    self.assertEqual(route["capability"], "self_awareness")
                    self.assertEqual(route["operation"], "describe_self")

    def test_self_model_context_is_supplied_to_model_for_capability_question(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            state = Path(directory) / "state"
            state.mkdir(mode=0o700)
            runtime = Runtime(RuntimeConfig(root, state / "memory.sqlite3"))
            mailbox = TerminalMailbox(state / "terminal.sqlite3")
            prompts = []

            def infer(prompt, *, json_mode=False):
                self.assertFalse(json_mode)
                prompts.append(prompt)
                return (
                    "DW-native menjalankan operasi deterministik yang terdaftar. "
                    "Dialog terbuka bergantung pada model inference.",
                    "local",
                    "fixture-qwen",
                )

            responder = TerminalResponder(
                mailbox, runtime, conversation=ConversationEngine(infer=infer)
            )
            message = (
                "Jelaskan kemampuanmu saat ini. Sebutkan kemampuan yang sudah tersedia, "
                "batasan yang masih ada, dan bedakan kemampuan DW-native dengan kemampuan "
                "yang bergantung pada model inference."
            )
            answer = responder.handle(message)
            self.assertTrue(answer.strip())
            self.assertEqual(len(prompts), 1)
            self.assertIn('"dw_native"', prompts[0])
            self.assertIn('"model_assisted"', prompts[0])
            self.assertIn('"known_limits"', prompts[0])

    def test_multiturn_context_correction_and_restart_flow_through_brain(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            (root / "README.md").write_text("# conversation acceptance\n", encoding="utf-8")
            state = Path(directory) / "state"
            state.mkdir(mode=0o700)
            mailbox = TerminalMailbox(state / "terminal.sqlite3")
            prompts = []

            def infer(prompt, *, json_mode=False):
                self.assertFalse(json_mode)
                prompts.append(prompt)
                if "Apa batasan utama yang tadi saya tekankan" in prompt:
                    answer = "Batasan utamanya: aplikasi tetap offline, transaksi konsisten, dan data bertahan setelah restart."
                elif "Bukan sekadar menyimpan data lokal" in prompt:
                    answer = "Baik, saya koreksi: konsistensi transaksi dan pemulihan setelah aplikasi dibuka kembali juga wajib dijaga."
                elif "Apa yang harus terjadi ketika internet terputus" in prompt:
                    answer = "Transaksi harus tetap tercatat secara lokal dan konsisten; sinkronisasi dapat menunggu jaringan pulih."
                else:
                    answer = "Saya memahami konteks aplikasi kasir offline dan akan mempertahankan konteks itu dalam percakapan."
                return answer, "test", "deterministic-fixture"

            engine = ConversationEngine(infer=infer)
            runtime = Runtime(RuntimeConfig(root, state / "engineering-memory.sqlite3"))
            responder = TerminalResponder(mailbox, runtime, conversation=engine)

            turns = [
                ("turn-1", "Saya sedang membuat aplikasi kasir offline. Aplikasi harus tetap bisa digunakan tanpa internet."),
                ("turn-2", "Apa yang harus terjadi ketika internet terputus saat transaksi berlangsung?"),
                ("turn-3", "Bukan sekadar menyimpan data lokal. Data harus konsisten dan tetap ada setelah aplikasi ditutup lalu dibuka kembali."),
            ]
            replies = []
            for client_id, message in turns:
                mailbox.send_from_owner(client_id, message)
                reply = responder.handle(message)
                self.assertTrue(reply.strip())
                mailbox.send_from_dw("reply:" + client_id, reply)
                replies.append(reply)

            self.assertIn("offline", prompts[1].lower())
            self.assertIn(replies[0], prompts[1])
            self.assertIn("konsisten", replies[2].lower())
            self.assertIn("Bukan sekadar menyimpan data lokal", prompts[2])
            self.assertIn(replies[1], prompts[2])

            # Restart Runtime and responder while keeping the durable mailbox.
            restarted = Runtime(RuntimeConfig(root, state / "engineering-memory.sqlite3"))
            restarted_responder = TerminalResponder(mailbox, restarted, conversation=engine)
            mailbox.send_from_owner("turn-4", "Apa batasan utama yang tadi saya tekankan?")
            final_reply = restarted_responder.handle("Apa batasan utama yang tadi saya tekankan?")
            self.assertIn("offline", final_reply.lower())
            self.assertIn("restart", final_reply.lower())
            self.assertIn("Apa batasan utama", prompts[-1])
            self.assertIn(replies[2], prompts[-1])

            events = restarted.memory.events(limit=100)
            completed = [item for item in events if item.get("kind") == "conversation_turn_completed"]
            self.assertEqual(4, len(completed))
            self.assertTrue(all("input_sha256" in item.get("payload", {}) for item in completed))
            self.assertTrue(all("output_sha256" in item.get("payload", {}) for item in completed))
            self.assertTrue(all("content" not in item.get("payload", {}) for item in completed))
            self.assertTrue(all("message" not in item.get("payload", {}) for item in completed))


if __name__ == "__main__":
    unittest.main()
