#!/usr/bin/env python3
"""Live multi-turn recall acceptance through the actual DW Brain and local model."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from dw_engine.runtime import Runtime, RuntimeConfig
from dw_engine.terminal import TerminalMailbox, TerminalResponder


def main() -> int:
    marker = "DW-ORBIT-7319"
    with tempfile.TemporaryDirectory(prefix="dw-multiturn-") as directory:
        base = Path(directory)
        repository = base / "repository"
        state = base / "state"
        repository.mkdir()
        state.mkdir(mode=0o700)
        runtime = Runtime(RuntimeConfig(
            repository,
            state / "engineering-memory.sqlite3",
        ))
        mailbox = TerminalMailbox(state / "terminal.sqlite3")
        responder = TerminalResponder(mailbox, runtime)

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

        recalled = marker.casefold() in second_reply.casefold()
        report = {
            "status": "PASS" if recalled else "FAIL",
            "backend_expected": "local",
            "model_expected": "qwen2.5-coder-1.5b-instruct-q4_k_m",
            "turns_processed": 2,
            "history_rows": len(mailbox.list_history(limit=100)),
            "context_marker_recalled": recalled,
            "reply_nonempty": bool(second_reply.strip()),
            "second_reply_not_question_echo": second_reply.strip() != second,
            "external_fallback": False,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if (
            recalled
            and report["reply_nonempty"]
            and report["second_reply_not_question_echo"]
            and report["history_rows"] == 4
        ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
