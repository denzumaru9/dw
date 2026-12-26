#!/usr/bin/env python3
"""Live multi-turn recall acceptance through DW Brain and the configured local model."""
from __future__ import annotations

import io
import json
import os
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

from dw_engine.conversation import ConversationEngine
from dw_engine.runtime import Runtime, RuntimeConfig
from dw_engine.terminal import TerminalMailbox, TerminalResponder
from llm_provider import ProviderError, generate_text, local_runtime_status


def main() -> int:
    expected_model = "qwen2.5-coder-1.5b-instruct-q4_k_m"
    runtime_status = local_runtime_status()
    if runtime_status.get("configured") is not True:
        print(json.dumps({
            "status": "BLOCKED",
            "reason": "local_model_not_configured",
            "inference": runtime_status,
        }, ensure_ascii=False, indent=2))
        return 2

    marker = "DW-ORBIT-7319"
    observed: dict[str, object] = {"calls": 0, "prompts": []}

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
            f"Simpan kode pengingat {marker} sebagai konteks percakapan ini. "
            "Balas singkat bahwa kode sudah dicatat."
        )
        mailbox.send_from_owner("multiturn-1", first)
        first_reply = responder.handle(first)
        if not first_reply.strip():
            raise SystemExit("FAIL: balasan giliran pertama kosong.")
        mailbox.send_from_dw("reply:multiturn-1", first_reply)

        second = "Apa kode pengingat yang saya berikan pada pesan sebelumnya? Jawab hanya kodenya."
        mailbox.send_from_owner("multiturn-2", second)
        second_reply = responder.handle(second)
        mailbox.send_from_dw("reply:multiturn-2", second_reply)

        prompts = observed["prompts"]
        second_prompt = prompts[1] if isinstance(prompts, list) and len(prompts) > 1 else ""
        recalled = marker.casefold() in second_reply.casefold()
        prompt_has_context = marker in second_prompt and first_reply in second_prompt
        actual_local_model = (
            observed.get("backend") == "local"
            and observed.get("model") == expected_model
            and observed.get("calls") == 2
        )
        history_rows = len(mailbox.list_history(limit=100))
        report = {
            "status": "PASS" if (
                recalled and prompt_has_context and actual_local_model
                and bool(second_reply.strip()) and second_reply.strip() != second
                and history_rows == 4
            ) else "FAIL",
            "backend": observed.get("backend"),
            "model": observed.get("model"),
            "inference_calls": observed.get("calls"),
            "turns_processed": 2,
            "history_rows": history_rows,
            "context_marker_in_second_prompt": marker in second_prompt,
            "previous_reply_in_second_prompt": bool(first_reply) and first_reply in second_prompt,
            "context_marker_recalled": recalled,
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
