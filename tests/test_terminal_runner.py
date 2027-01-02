from __future__ import annotations

import io
import time
import unittest
import urllib.error
from unittest.mock import patch

from dw_engine.terminal_runner import _ResponderDeadlineExceeded, _handle_stream_with_timeout, _handle_with_timeout, _request



class CrossSessionMemoryRetrievalTests(unittest.TestCase):
    def test_retrieves_relevant_completed_turns_from_prior_session(self):
        from dw_engine.terminal_runner import _cross_session_memory_context

        rows = [
            {"id": 1, "session_id": "old-session", "direction": "owner_to_dw",
             "client_message_id": "owner-1", "text": "Keputusan arsitektur DW memakai Cloudflare D1",
             "created_at": "2026-12-30"},
            {"id": 2, "session_id": "old-session", "direction": "dw_to_owner",
             "client_message_id": "reply:1", "text": "D1 menyimpan metadata dan riwayat Terminal.",
             "created_at": "2026-12-30"},
            {"id": 3, "session_id": "active-session", "direction": "owner_to_dw",
             "client_message_id": "owner-3", "text": "Apa keputusan arsitektur DW?"},
        ]
        context = _cross_session_memory_context(
            rows, "active-session", "Apa keputusan arsitektur DW?"
        )
        self.assertIn("old-session", context)
        self.assertIn("Cloudflare D1", context)
        self.assertIn("D1 menyimpan metadata", context)

    def test_excludes_active_session_and_unanswered_old_messages(self):
        from dw_engine.terminal_runner import _cross_session_memory_context

        rows = [
            {"id": 1, "session_id": "active-session", "direction": "owner_to_dw",
             "client_message_id": "owner-1", "text": "Arsitektur DW memakai D1"},
            {"id": 2, "session_id": "old-session", "direction": "owner_to_dw",
             "client_message_id": "owner-2", "text": "Arsitektur DW memakai D1"},
        ]
        self.assertEqual("", _cross_session_memory_context(
            rows, "active-session", "Bagaimana arsitektur DW memakai D1?"
        ))


    def test_never_pairs_owner_question_with_reply_from_another_session(self):
        from dw_engine.terminal_runner import _retrieve_cross_session_memory

        rows = [
            {"id": 10, "session_id": "session-owner", "direction": "owner_to_dw",
             "client_message_id": "owner-10", "text": "Keputusan arsitektur DW menggunakan Cloudflare D1."},
            {"id": 11, "session_id": "session-other", "direction": "dw_to_owner",
             "client_message_id": "reply:10", "text": "Jawaban dari sesi lain yang tidak terkait."},
        ]
        result = _retrieve_cross_session_memory(
            rows, "active-session", "Apa keputusan arsitektur DW?"
        )
        self.assertEqual(result["retrieved_count"], 0)
        self.assertEqual(result["selected_count"], 0)
        self.assertEqual(result["selected_evidence"], [])

    def test_completed_turn_from_active_session_is_never_cross_session_memory(self):
        from dw_engine.terminal_runner import _retrieve_cross_session_memory

        rows = [
            {"id": 10, "session_id": "active-session", "direction": "owner_to_dw",
             "client_message_id": "owner-10", "text": "Keputusan arsitektur DW menggunakan Cloudflare D1."},
            {"id": 11, "session_id": "active-session", "direction": "dw_to_owner",
             "client_message_id": "reply:10", "text": "D1 menyimpan metadata dan riwayat Terminal."},
        ]
        result = _retrieve_cross_session_memory(
            rows, "active-session", "Apa keputusan arsitektur DW?"
        )
        self.assertEqual(result["retrieved_count"], 0)
        self.assertEqual(result["selected_count"], 0)
        self.assertEqual(result["retrieval_mode"], "none")

    def test_finds_paraphrased_memory_by_hybrid_concept_similarity(self):
        from dw_engine.terminal_runner import _cross_session_memory_context

        rows = [
            {"id": 10, "session_id": "prior-session", "direction": "owner_to_dw",
             "client_message_id": "owner-10",
             "text": "Proses uji dari terkirim hingga jawaban memakan waktu 43 detik.",
             "created_at": "2026-12-31"},
            {"id": 11, "session_id": "prior-session", "direction": "dw_to_owner",
             "client_message_id": "reply:10",
             "text": "Waktu dari pesan dikirim sampai respons diterima adalah 43 detik.",
             "created_at": "2026-12-31"},
        ]
        context = _cross_session_memory_context(
            rows, "active-session", "Berapa durasi sampai balasan diterima?"
        )
        self.assertIn("prior-session", context)
        self.assertIn("43 detik", context)
        self.assertIn("subword=", context)

    def test_deduplicates_identical_memory_records_across_sessions(self):
        from dw_engine.terminal_runner import _retrieve_cross_session_memory

        rows = []
        for offset, sid in ((1, "older-session"), (3, "newer-session")):
            rows.extend([
                {"id": offset, "session_id": sid, "direction": "owner_to_dw",
                 "client_message_id": f"owner-{offset}",
                 "text": "Keputusan proyek DW menggunakan Cloudflare D1."},
                {"id": offset + 1, "session_id": sid, "direction": "dw_to_owner",
                 "client_message_id": f"reply:{offset}",
                 "text": "D1 menyimpan metadata dan riwayat Terminal."},
            ])
        result = _retrieve_cross_session_memory(
            rows, "active-session", "Apa keputusan proyek DW terkait Cloudflare D1?"
        )
        self.assertEqual(result["retrieved_count"], 1)
        self.assertEqual(result["selected_count"], 1)
        self.assertIn("newer-session", result["context"])
        self.assertNotIn("older-session", result["context"])

    def test_surfaces_conflicting_answers_instead_of_silently_selecting_one(self):
        from dw_engine.terminal_runner import _retrieve_cross_session_memory

        rows = [
            {"id": 1, "session_id": "session-a", "direction": "owner_to_dw",
             "client_message_id": "owner-1", "text": "Apa batas waktu proses DW?"},
            {"id": 2, "session_id": "session-a", "direction": "dw_to_owner",
             "client_message_id": "reply:1", "text": "Proses berlangsung 20 detik."},
            {"id": 3, "session_id": "session-b", "direction": "owner_to_dw",
             "client_message_id": "owner-3", "text": "Apa batas waktu proses DW?"},
            {"id": 4, "session_id": "session-b", "direction": "dw_to_owner",
             "client_message_id": "reply:3", "text": "Proses berlangsung 43 detik."},
        ]
        result = _retrieve_cross_session_memory(
            rows, "active-session", "Berapa durasi proses DW?"
        )
        self.assertEqual(result["conflict_groups"], 1)
        self.assertIn("konflik: jawaban berbeda", result["context"])
        self.assertIn("20 detik", result["context"])
        self.assertIn("43 detik", result["context"])

    def test_optional_neural_embeddings_can_retrieve_paraphrases(self):
        from dw_engine.terminal_runner import _retrieve_cross_session_memory

        class FakeEmbedder:
            def score_candidates(self, query, candidates):
                self.query = query
                self.candidates = candidates
                return [0.92]

        rows = [
            {"id": 10, "session_id": "prior-session", "direction": "owner_to_dw",
             "client_message_id": "owner-10", "text": "DW stores conversation history in the D1 database."},
            {"id": 11, "session_id": "prior-session", "direction": "dw_to_owner",
             "client_message_id": "reply:10", "text": "Cloudflare D1 keeps Terminal metadata and history."},
        ]
        embedder = FakeEmbedder()
        with patch("dw_engine.terminal_runner.load_local_semantic_embedder", return_value=embedder):
            result = _retrieve_cross_session_memory(
                rows, "active-session", "Where is the previous chat transcript persisted?"
            )
        self.assertEqual(embedder.query, "Where is the previous chat transcript persisted?")
        self.assertEqual(len(embedder.candidates), 1)
        self.assertIn("prior-session", result["context"])
        self.assertIn("neural=", result["context"])

    def test_neural_embedding_failure_preserves_deterministic_retrieval(self):
        from dw_engine.terminal_runner import _retrieve_cross_session_memory

        class BrokenEmbedder:
            def score_candidates(self, query, candidates):
                raise RuntimeError("local model unavailable")

        rows = [
            {"id": 10, "session_id": "prior-session", "direction": "owner_to_dw",
             "client_message_id": "owner-10", "text": "Keputusan arsitektur DW memakai Cloudflare D1"},
            {"id": 11, "session_id": "prior-session", "direction": "dw_to_owner",
             "client_message_id": "reply:10", "text": "D1 menyimpan metadata dan riwayat Terminal."},
        ]
        with patch("dw_engine.terminal_runner.load_local_semantic_embedder", return_value=BrokenEmbedder()):
            result = _retrieve_cross_session_memory(
                rows, "active-session", "Apa keputusan arsitektur DW?"
            )
        self.assertIn("prior-session", result["context"])
        self.assertNotIn("neural=", result["context"])

    def test_retrieval_respects_max_turn_bounds(self):
        from dw_engine.terminal_runner import _retrieve_cross_session_memory

        rows = []
        for index in range(1, 5):
            rows.extend([
                {"id": index * 2, "session_id": f"session-{index}", "direction": "owner_to_dw",
                 "client_message_id": f"owner-{index}",
                 "text": f"DW memory decision number {index} uses Cloudflare D1."},
                {"id": index * 2 + 1, "session_id": f"session-{index}", "direction": "dw_to_owner",
                 "client_message_id": f"reply:{index * 2}",
                 "text": f"Cloudflare D1 stores terminal memory record {index}."},
            ])
        result = _retrieve_cross_session_memory(
            rows, "active-session", "What is the DW memory decision with Cloudflare D1?", max_turns=2
        )
        self.assertEqual(result["selected_count"], 2)
        self.assertEqual(result["context"].count("[Sesi "), 2)

    def test_ignores_unrelated_history(self):
        from dw_engine.terminal_runner import _cross_session_memory_context

        rows = [
            {"id": 1, "session_id": "old-session", "direction": "owner_to_dw",
             "client_message_id": "owner-1", "text": "Jadwal kegiatan sekolah"},
            {"id": 2, "session_id": "old-session", "direction": "dw_to_owner",
             "client_message_id": "reply:1", "text": "Kegiatan berlangsung hari Senin."},
        ]
        self.assertEqual("", _cross_session_memory_context(
            rows, "active-session", "Apa keputusan arsitektur DW?"
        ))


    def test_model_is_not_loaded_when_no_completed_memory_pair_exists(self):
        from dw_engine.terminal_runner import _retrieve_cross_session_memory

        rows = [{
            "id": 1, "session_id": "old-session", "direction": "owner_to_dw",
            "client_message_id": "owner-1", "text": "DW architecture uses D1",
        }]
        with patch.dict("os.environ", {"DW_SEMANTIC_EMBEDDINGS_ENABLED": "true"}):
            with patch("dw_engine.terminal_runner.load_local_semantic_embedder") as loader:
                result = _retrieve_cross_session_memory(
                    rows, "active-session", "What is DW architecture?"
                )
        loader.assert_not_called()
        self.assertEqual(result["retrieval_mode"], "none")
        self.assertEqual(result["selected_evidence"], [])

    def test_deterministic_retrieval_exposes_bounded_provenance_metadata(self):
        from dw_engine.terminal_runner import _retrieve_cross_session_memory

        rows = [
            {"id": 1, "session_id": "old-session", "direction": "owner_to_dw",
             "client_message_id": "owner-1", "text": "DW architecture uses Cloudflare D1"},
            {"id": 2, "session_id": "old-session", "direction": "dw_to_owner",
             "client_message_id": "reply:1", "text": "D1 stores Terminal metadata and history"},
        ]
        with patch.dict("os.environ", {"DW_SEMANTIC_EMBEDDINGS_ENABLED": "false"}):
            result = _retrieve_cross_session_memory(
                rows, "active-session", "What is DW architecture using Cloudflare D1?"
            )
        self.assertEqual(result["retrieval_mode"], "deterministic")
        self.assertEqual(result["neural_status"], "disabled")
        self.assertEqual(result["selected_count"], 1)
        self.assertEqual(len(result["selected_evidence"]), 1)
        self.assertEqual(result["selected_evidence"][0]["session_id"], "old-session")
        self.assertNotIn("text", result["selected_evidence"][0])

    def test_invalid_neural_score_falls_back_without_losing_deterministic_result(self):
        from dw_engine.terminal_runner import _retrieve_cross_session_memory

        class InvalidEmbedder:
            def score_candidates(self, query, candidates):
                return [float("nan")] * len(candidates)

        rows = [
            {"id": 10, "session_id": "prior-session", "direction": "owner_to_dw",
             "client_message_id": "owner-10", "text": "DW architecture uses Cloudflare D1"},
            {"id": 11, "session_id": "prior-session", "direction": "dw_to_owner",
             "client_message_id": "reply:10", "text": "D1 stores Terminal metadata and history"},
        ]
        with (
            patch.dict("os.environ", {"DW_SEMANTIC_EMBEDDINGS_ENABLED": "true"}),
            patch("dw_engine.terminal_runner.load_local_semantic_embedder", return_value=InvalidEmbedder()),
        ):
            result = _retrieve_cross_session_memory(
                rows, "active-session", "What is DW architecture using Cloudflare D1?"
            )
        self.assertIn("prior-session", result["context"])
        self.assertEqual(result["retrieval_mode"], "deterministic")
        self.assertEqual(result["neural_status"], "failed_fallback")
        self.assertEqual(result["fallback_reason"], "ValueError")
        self.assertEqual(result["selected_count"], 1)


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
                return {"messages": [{"id": 1001, "client_message_id": "owner-1001", "text": "hello"}]}
            if path == "/v1/terminal/history?before=9007199254740991&limit=100":
                return {"messages": [
                    {"id": index, "direction": "owner_to_dw",
                     "client_message_id": f"owner-{index}", "text": f"message {index}"}
                    for index in range(901, 1001)
                ], "next_cursor": 901}
            if path == "/v1/terminal/history?before=901&limit=100":
                return {"messages": [], "next_cursor": 901}
            if path == "/v1/terminal/runner/reply":
                return {"message": {"id": 1002}}
            if path == "/v1/terminal/runner/traces":
                return {"accepted": len((payload or {}).get("events", []))}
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
            ["/v1/terminal/history?before=9007199254740991&limit=100",
             "/v1/terminal/history?before=901&limit=100"],
            [call[1] for call in history_calls],
        )
        self.assertEqual(102, mailbox.return_value.send_from_owner.call_count +
                         mailbox.return_value.send_from_dw.call_count)
        replayed = mailbox.return_value.send_from_owner.call_args_list
        self.assertEqual("owner-901", replayed[0].args[0])
        self.assertEqual("owner-1001", replayed[-1].args[0])
        reply = next(call for call in calls if call[1] == "/v1/terminal/runner/reply")
        self.assertEqual({"message_id": 1001, "text": "hello back"}, reply[2])

    def test_runner_stops_after_partial_100_row_history_page(self):
        from tempfile import TemporaryDirectory
        from dw_engine import terminal_runner

        history_paths = []

        def fake_request(base, installation, token, method, path, payload=None):
            if path == "/v1/terminal/runner/claim":
                return {"messages": [{"id": 76, "client_message_id": "owner-76", "text": "current"}]}
            if path.startswith("/v1/terminal/history?before="):
                history_paths.append(path)
                return {
                    "messages": [
                        {"id": index, "direction": "owner_to_dw",
                         "client_message_id": f"owner-{index}", "text": f"message {index}"}
                        for index in range(1, 76)
                    ],
                    "next_cursor": 1,
                }
            if path == "/v1/terminal/runner/reply":
                return {"message": {"id": 77}}
            if path == "/v1/terminal/runner/traces":
                return {"accepted": len((payload or {}).get("events", []))}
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
                responder.return_value.handle.return_value = "reply"
                self.assertEqual(0, terminal_runner.main())

        self.assertEqual(1, len(history_paths))
        self.assertEqual(
            "/v1/terminal/history?before=9007199254740991&limit=100",
            history_paths[0],
        )


    def test_runner_caps_reverse_rehydration_at_newest_500_rows(self):
        from tempfile import TemporaryDirectory
        from dw_engine import terminal_runner

        history_paths = []

        def fake_request(base, installation, token, method, path, payload=None):
            if path == "/v1/terminal/runner/claim":
                return {"messages": [{"id": 600, "client_message_id": "owner-600", "text": "current"}]}
            if path.startswith("/v1/terminal/history?before="):
                history_paths.append(path)
                cursor = int(path.split("before=", 1)[1].split("&", 1)[0])
                upper = 599 if cursor == 9_007_199_254_740_991 else cursor - 1
                lower = upper - 99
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
            if path == "/v1/terminal/runner/traces":
                return {"accepted": len((payload or {}).get("events", []))}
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

        self.assertEqual(5, len(history_paths))
        self.assertEqual(501, mailbox.return_value.send_from_owner.call_count)
        replayed = mailbox.return_value.send_from_owner.call_args_list
        self.assertEqual("owner-100", replayed[0].args[0])
        self.assertEqual("owner-600", replayed[-1].args[0])

    def test_runner_rejects_non_advancing_history_cursor_before_reply(self):
        from tempfile import TemporaryDirectory
        from dw_engine import terminal_runner

        def fake_request(base, installation, token, method, path, payload=None):
            if path == "/v1/terminal/runner/claim":
                return {"messages": [{"id": 7, "client_message_id": "owner-7", "text": "hello"}]}
            if path == "/v1/terminal/history?before=9007199254740991&limit=100":
                return {
                    "messages": [{"id": 1, "direction": "owner_to_dw",
                                  "client_message_id": "owner-1", "text": "hello"}],
                    "next_cursor": 9007199254740991,
                }
            if path == "/v1/terminal/runner/traces":
                return {"accepted": len((payload or {}).get("events", []))}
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

        self.assertEqual(2, request.call_count)
        self.assertEqual("/v1/terminal/runner/traces", request.call_args_list[-1].args[4])
        runtime.assert_not_called()
        mailbox.assert_not_called()

    def test_runner_rejects_malformed_claim_instead_of_reporting_success(self):
        from tempfile import TemporaryDirectory
        from dw_engine import terminal_runner

        malformed_messages = [
            {"id": True, "client_message_id": "owner-bad", "text": "hello"},
            {"id": 7, "client_message_id": "owner-7", "text": ""},
            {"id": 7, "client_message_id": "owner-7", "text": "x" * 4001},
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
                return {"messages": [{"id": 7, "client_message_id": "owner-7", "text": "hello"}]}
            if path == "/v1/terminal/history?before=9007199254740991&limit=100":
                return {"messages": [], "next_cursor": 9007199254740991}
            if path == "/v1/terminal/runner/traces":
                return {"accepted": len((payload or {}).get("events", []))}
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
                patch("dw_engine.terminal_runner._handle_stream_with_timeout",
                      side_effect=_ResponderDeadlineExceeded("deadline")),
            ):
                with self.assertRaisesRegex(SystemExit, "runner stopped safely"):
                    terminal_runner.main()

        self.assertEqual(3, request.call_count)
        self.assertEqual("/v1/terminal/runner/traces", request.call_args_list[-1].args[4])
        responder.return_value.handle.assert_not_called()

    def test_responder_is_interrupted_when_it_exceeds_deadline(self):
        class StalledResponder:
            def handle(self, _message):
                time.sleep(1)

        started = time.monotonic()
        with self.assertRaisesRegex(_ResponderDeadlineExceeded, "execution deadline"):
            _handle_with_timeout(StalledResponder(), "test", timeout_seconds=0.05)
        self.assertLess(time.monotonic() - started, 0.5)



    def test_runner_keeps_phase10_conversation_history_isolated(self):
        from tempfile import TemporaryDirectory
        from dw_engine import terminal_runner
        from dw_engine.terminal import TerminalMailbox as RealTerminalMailbox

        conversation_a = "a5d2d5b3-8c87-4a3b-8b5d-0c1d8f73d4a1"
        conversation_b = "b5d2d5b3-8c87-4a3b-8b5d-0c1d8f73d4a2"
        current_client_id = f"gh-comment-2001-{conversation_b}"
        history_rows = [
            {"id": 50, "direction": "owner_to_dw",
             "client_message_id": f"gh-comment-1000-{conversation_a}", "text": "private session A prompt"},
            {"id": 51, "direction": "dw_to_owner", "client_message_id": "reply:50",
             "text": "private session A reply"},
            {"id": 52, "direction": "owner_to_dw",
             "client_message_id": f"gh-comment-2000-{conversation_b}", "text": "session B prior prompt"},
            {"id": 53, "direction": "dw_to_owner", "client_message_id": "reply:52",
             "text": "session B prior reply"},
            {"id": 54, "direction": "owner_to_dw",
             "client_message_id": f"gh-comment-1001-{conversation_a}", "text": "another session A prompt"},
            {"id": 55, "direction": "owner_to_dw",
             "client_message_id": current_client_id, "text": "current session B prompt"},
            {"id": 56, "direction": "owner_to_dw",
             "client_message_id": f"gh-comment-1002-{conversation_a}", "text": "latest session A prompt"},
        ]
        calls = []

        def fake_request(base, installation, token, method, path, payload=None):
            calls.append((method, path, payload))
            if path == "/v1/terminal/runner/claim":
                return {"messages": [{
                    "id": 55, "client_message_id": current_client_id,
                    "text": "current session B prompt",
                }]}
            if path == "/v1/terminal/history?before=9007199254740991&limit=100":
                return {"messages": history_rows, "next_cursor": 50}
            if path == "/v1/terminal/history?before=50&limit=100":
                return {"messages": [], "next_cursor": 50}
            if path == "/v1/terminal/runner/reply":
                return {"message": {"id": 57}}
            if path == "/v1/terminal/runner/traces":
                return {"accepted": len((payload or {}).get("events", []))}
            self.fail(f"Unexpected gateway path: {path}")

        mailboxes = []
        class FakeResponder:
            def __init__(self, mailbox, runtime, conversation=None):
                self.mailbox = mailbox
            def handle(self, message):
                return "reply for session B"

        def make_mailbox(path):
            mailbox = RealTerminalMailbox(path)
            mailboxes.append(mailbox)
            return mailbox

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
                patch("dw_engine.terminal_runner.TerminalMailbox", side_effect=make_mailbox),
                patch("dw_engine.terminal_runner.TerminalResponder", side_effect=FakeResponder),
            ):
                self.assertEqual(0, terminal_runner.main())
            local_history = mailboxes[0].list_history()

        self.assertEqual(1, len(mailboxes))
        local_client_ids = [row["client_message_id"] for row in local_history]
        self.assertIn(f"gh-comment-2000-{conversation_b}", local_client_ids)
        self.assertIn(current_client_id, local_client_ids)
        self.assertIn("reply:52", local_client_ids)
        self.assertIn("reply:55", local_client_ids)
        self.assertFalse(any(conversation_a in value for value in local_client_ids))
        reply_call = next(call for call in calls if call[1] == "/v1/terminal/runner/reply")
        self.assertEqual({"message_id": 55, "text": "reply for session B"}, reply_call[2])

    def test_terminal_session_context_isolated_from_other_sessions(self):
        from dw_engine.terminal_runner import _conversation_context_rows

        session_a = "b5d2d5b3-8c87-4a3b-8b5d-0c1d8f73d4a2"
        session_b = "c6e3e6c4-9d98-4b4c-9c6e-1d2e9f84e5b3"
        history = [
            {"id": 10, "session_id": session_a, "direction": "owner_to_dw", "client_message_id": "web-a", "text": "A1"},
            {"id": 11, "session_id": session_a, "direction": "dw_to_owner", "client_message_id": "reply:10", "text": "A1 reply"},
            {"id": 12, "session_id": session_b, "direction": "owner_to_dw", "client_message_id": "web-b", "text": "B1"},
            {"id": 13, "session_id": session_b, "direction": "dw_to_owner", "client_message_id": "reply:12", "text": "B1 reply"},
        ]
        scoped = _conversation_context_rows(history, None, session_a)
        self.assertEqual([10, 11], [row["id"] for row in scoped])
        self.assertFalse(any(row["session_id"] == session_b for row in scoped))

    def test_bridge_message_id_rejects_malformed_conversation_uuid(self):
        from dw_engine.terminal_runner import _bridge_conversation_id
        self.assertIsNone(_bridge_conversation_id("android-message-123"))
        self.assertEqual(
            "b5d2d5b3-8c87-4a3b-8b5d-0c1d8f73d4a2",
            _bridge_conversation_id("gh-comment-2001-b5d2d5b3-8c87-4a3b-8b5d-0c1d8f73d4a2"),
        )
        with self.assertRaisesRegex(SystemExit, "Invalid Phase 10 conversation identifier"):
            _bridge_conversation_id("gh-comment-2001-not-a-uuid")



if __name__ == "__main__":
    unittest.main()


class TerminalRunnerStreamingTests(unittest.TestCase):
    def test_streaming_responder_chunks_are_assembled_in_order(self):
        class StreamResponder:
            def stream_handle(self, _message):
                yield "Halo"
                yield ", "
                yield "dunia"

            def handle(self, _message):
                raise AssertionError("stream path should be preferred")

        self.assertEqual("Halo, dunia", _handle_stream_with_timeout(StreamResponder(), "test"))

    def test_legacy_responder_keeps_compatible_handle_path(self):
        class LegacyResponder:
            def handle(self, _message):
                return "legacy reply"

        self.assertEqual("legacy reply", _handle_stream_with_timeout(LegacyResponder(), "test"))

    def test_streaming_output_is_bounded_to_terminal_message_limit(self):
        class LargeResponder:
            def stream_handle(self, _message):
                yield "x" * 5000

        self.assertEqual(4000, len(_handle_stream_with_timeout(LargeResponder(), "test")))
