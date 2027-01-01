#!/usr/bin/env python3
"""Live multi-turn recall acceptance through DW Terminal queue, Brain, and local model."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dw_engine.conversation import ConversationEngine
from dw_engine.runtime import Runtime, RuntimeConfig
from dw_engine.terminal import TerminalMailbox, TerminalResponder
from llm_provider import ProviderError, generate_text, local_runtime_status


def main() -> int:
    expected_model = os.getenv(
        "DW_MULTITURN_EXPECTED_MODEL",
        os.getenv("DW_LOCAL_MODEL", "qwen2.5-coder-1.5b-instruct-q4_k_m"),
    ).strip()
    runtime_status = local_runtime_status()
    if runtime_status.get("configured") is not True:
        print(json.dumps({
            "status": "BLOCKED",
            "reason": "local_model_not_configured",
            "inference": runtime_status,
        }, ensure_ascii=False, indent=2))
        return 2

    marker = "DW-ORBIT-7319"
    observed: dict[str, object] = {"calls": 0, "prompts": [], "inferences": []}

    def observed_local_inference(prompt: str, **kwargs):
        observed["calls"] = int(observed["calls"]) + 1
        prompts = observed["prompts"]
        assert isinstance(prompts, list)
        prompts.append(prompt)
        try:
            with redirect_stdout(io.StringIO()):
                answer, backend, model = generate_text(prompt, **kwargs)
        except ProviderError as exc:
            observed["error_kind"] = type(exc).__name__
            observed["error_status"] = exc.status
            raise
        observed["backend"] = backend
        observed["model"] = model
        inferences = observed["inferences"]
        assert isinstance(inferences, list)
        inferences.append({"backend": backend, "model": model})
        return answer, backend, model

    with tempfile.TemporaryDirectory(prefix="dw-multiturn-") as directory:
        base = Path(directory)
        repository = base / "repository"
        state = base / "state"
        repository.mkdir(mode=0o700)
        state.mkdir(mode=0o700)
        runtime = Runtime(RuntimeConfig(
            repository,
            state / "engineering-memory.sqlite3",
        ))
        mailbox = TerminalMailbox(state / "terminal.sqlite3")
        conversation = ConversationEngine(infer=observed_local_inference)
        responder = TerminalResponder(mailbox, runtime, conversation=conversation)

        first = (
            f"Untuk percakapan ini, ID pengingatnya adalah {marker}. "
            "Balas dengan menyalin ID itu persis, tanpa tambahan kata."
        )
        first_message = mailbox.send_from_owner("multiturn-1", first)
        first_processed = responder.process_pending()
        first_record = mailbox.existing_reply(first_message["id"])
        if first_processed != 1 or first_record is None:
            raise SystemExit("FAIL: pesan giliran pertama tidak diproses melalui antrean Terminal.")
        first_reply = first_record["text"]

        second = "Lihat pesan User pertama pada RIWAYAT PERCAKAPAN. ID apa yang tertulis di sana? Balas hanya ID tersebut."
        second_message = mailbox.send_from_owner("multiturn-2", second)
        second_processed = responder.process_pending()
        second_record = mailbox.existing_reply(second_message["id"])
        if second_processed != 1 or second_record is None:
            raise SystemExit("FAIL: pesan giliran kedua tidak diproses melalui antrean Terminal.")
        second_reply = second_record["text"]

        third = (
            "Jelaskan kemampuanmu saat ini. Sebutkan kemampuan yang sudah tersedia, "
            "batasan yang masih ada, dan bedakan kemampuan DW-native dengan kemampuan "
            "yang bergantung pada model inference."
        )
        third_message = mailbox.send_from_owner("multiturn-3-self-model", third)
        third_processed = responder.process_pending()
        third_record = mailbox.existing_reply(third_message["id"])
        if third_processed != 1 or third_record is None:
            raise SystemExit("FAIL: uji deskripsi kemampuan tidak diproses melalui antrean Terminal.")
        third_reply = third_record["text"]

        prompts = observed["prompts"]
        second_prompt = prompts[1] if isinstance(prompts, list) and len(prompts) > 1 else ""
        third_prompt = prompts[2] if isinstance(prompts, list) and len(prompts) > 2 else ""
        recalled = marker.casefold() in second_reply.casefold()
        prompt_has_context = marker in second_prompt and first_reply in second_prompt
        self_model_context_present = all(
            field in third_prompt
            for field in ('"dw_native"', '"model_assisted"', '"known_limits"')
        )
        self_model_rendered_from_runtime = all(
            marker in third_reply
            for marker in ("Deterministic Worker", "Arsitektur", "DW-native", "model-assisted", "Batasan")
        ) and "Data Warehouse" not in third_reply
        inferences = observed["inferences"]
        # The two conversational recall turns must use the selected local model.
        # The third, self-description turn is deterministic and must not invoke inference.
        actual_local_model = (
            isinstance(inferences, list)
            and len(inferences) == 2
            and all(
                isinstance(call, dict)
                and call.get("backend") == "local"
                and call.get("model") == expected_model
                for call in inferences
            )
            and observed.get("calls") == 2
        )
        history = mailbox.list_history(limit=100)
        history_rows = len(history)
        processed_rows = sum(
            row.get("status") == "processed"
            for row in history
            if row.get("direction") == "owner_to_dw"
        )
        instruction_following = first_reply.strip() == marker
        memory_acceptance = (
            recalled and prompt_has_context and actual_local_model
            and bool(first_reply.strip()) and bool(second_reply.strip())
            and second_reply.strip() != second and history_rows == 6
            and processed_rows == 3
            and first_record.get("status") == "delivered"
            and second_record.get("status") == "delivered"
            and third_record.get("status") == "delivered"
        )
        third_lower = third_reply.casefold()
        native_distinction = any(
            term in third_lower for term in ("dw-native", "dw native", "dw_native")
        )
        model_assisted_distinction = any(
            term in third_lower for term in ("model-assisted", "model assisted", "model_assisted", "inference")
        )
        limitations_reported = any(
            term in third_lower for term in ("batasan", "keterbatasan", "known limits", "known_limits", "terbatas")
        )
        meaningful_lines = [
            line.strip().casefold()
            for line in third_reply.splitlines()
            if len(line.strip()) >= 24
        ]
        non_repetitive = len(meaningful_lines) == len(set(meaningful_lines))
        self_description_acceptance = (
            self_model_rendered_from_runtime and native_distinction
            and model_assisted_distinction and limitations_reported
            and bool(third_reply.strip()) and non_repetitive
        )
        report = {
            "status": "PASS" if memory_acceptance and self_description_acceptance else "FAIL",
            "memory_acceptance": "PASS" if memory_acceptance else "FAIL",
            "self_description_acceptance": "PASS" if self_description_acceptance else "FAIL",
            "self_description": {
                "self_model_context_present": self_model_context_present,
                "self_model_rendered_from_runtime": self_model_rendered_from_runtime,
                "dw_native_distinction": native_distinction,
                "model_assisted_distinction": model_assisted_distinction,
                "limitations_reported": limitations_reported,
                "non_repetitive": non_repetitive,
                "reply_nonempty": bool(third_reply.strip()),
                "reply_excerpt": third_reply[:240],
            },
            "instruction_following": {
                "status": "PASS" if instruction_following else "FAIL",
                "first_turn_exact_marker": instruction_following,
                "note": (
                    "The first response did not follow the exact-copy request; "
                    "this is recorded separately from multi-turn memory acceptance."
                    if not instruction_following else "Exact-copy request followed."
                ),
            },
            "backend": observed.get("backend"),
            "model": observed.get("model"),
            "inference_calls": observed.get("calls"),
            "turns_processed": 3,
            "history_rows": history_rows,
            "owner_messages_processed": processed_rows,
            "replies_delivered": all(
                record.get("status") == "delivered"
                for record in (first_record, second_record, third_record)
            ),
            "context_marker_in_second_prompt": marker in second_prompt,
            "previous_reply_in_second_prompt": bool(first_reply) and first_reply in second_prompt,
            "self_model_context_in_third_prompt": self_model_context_present,
            "self_model_answer_from_runtime": self_model_rendered_from_runtime,
            "first_reply_contains_marker": marker.casefold() in first_reply.casefold(),
            "context_marker_recalled": recalled,
            "first_reply_excerpt": first_reply[:120],
            "second_reply_excerpt": second_reply[:120],
            "reply_nonempty": bool(second_reply.strip()),
            "second_reply_not_question_echo": second_reply.strip() != second,
            "external_fallback": False,
            "error_kind": observed.get("error_kind"),
            "http_status": observed.get("error_status"),
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
