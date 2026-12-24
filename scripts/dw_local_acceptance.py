#!/usr/bin/env python3
"""Owner-run, zero-cost acceptance check for DW's real local runtime.

This intentionally performs one real loopback-model conversation. It never
installs/downloads a model, contacts a hosted provider, or starts a server.
Durability checks use private temporary SQLite databases and leave user state
untouched.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import tempfile
import uuid
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dw_engine.conversation import ConversationEngine
from dw_engine.memory import EngineeringMemory
from dw_engine.task_ledger import TaskLedger
from dw_engine.terminal import TerminalMailbox, TerminalResponder
from llm_provider import generate_text, local_runtime_status


def emit(status: str, **details) -> int:
    print(json.dumps({"status": status, **details}, indent=2, ensure_ascii=False))
    return 0 if status == "PASS" else 2


def main() -> int:
    runtime_status = local_runtime_status()
    if runtime_status.get("configured") is not True:
        return emit(
            "BLOCKED",
            reason="local_model_not_configured",
            inference=runtime_status,
            external_fallback=False,
            next_step="Configure an already-installed loopback OpenAI-compatible model; this script does not download models.",
        )

    with tempfile.TemporaryDirectory(prefix="dw-local-acceptance-") as temp:
        state = Path(temp) / "state"
        state.mkdir(mode=0o700)

        # Durable append-only engineering memory: write, close, reopen, verify.
        memory_path = state / "engineering-memory.sqlite3"
        memory = EngineeringMemory(memory_path)
        marker = uuid.uuid4().hex
        memory.append("local_acceptance", {"marker": marker, "purpose": "runtime durability check"})
        first_count = memory.verify()
        reopened_memory = EngineeringMemory(memory_path)
        memory_count = reopened_memory.verify()
        events = reopened_memory.events_page(after_seq=0, limit=10)
        if memory_count != first_count or not any(
            item["kind"] == "local_acceptance" and item["payload"].get("marker") == marker
            for item in events
        ):
            return emit("FAIL", component="engineering_memory", reason="persisted_event_or_hash_chain_mismatch")

        # Durable task ledger: persist a running lease, recover it as interrupted,
        # retry within budget, then complete with immutable evidence.
        ledger_path = state / "task-ledger.sqlite3"
        ledger = TaskLedger(ledger_path)
        ledger.register("acceptance-task", "acceptance-idempotency", max_attempts=2)
        ledger.start("acceptance-task")
        future = datetime.now(timezone.utc) + timedelta(hours=1)
        recovered = ledger.recover_stale_running(stale_after_seconds=60, now=future)
        reopened_ledger = TaskLedger(ledger_path)
        recovered_task = reopened_ledger.get("acceptance-task")
        if (len(recovered) != 1 or recovered_task is None
                or recovered_task["status"] != "failed"
                or recovered_task["last_error_kind"] != "worker_interrupted"):
            return emit("FAIL", component="task_ledger", reason="stale_task_recovery_not_persisted")
        reopened_ledger.retry("acceptance-task")
        reopened_ledger.start("acceptance-task")
        reopened_ledger.complete("acceptance-task", "sha256:" + hashlib.sha256(marker.encode()).hexdigest())
        final_task = TaskLedger(ledger_path).get("acceptance-task")
        if final_task is None or final_task["status"] != "completed":
            return emit("FAIL", component="task_ledger", reason="completion_not_persisted")

        # Real terminal round-trip: mailbox -> actual local model -> persisted reply.
        mailbox_path = state / "terminal-mailbox.sqlite3"
        mailbox = TerminalMailbox(mailbox_path)
        observed: dict[str, str] = {"calls": 0}

        def real_local_inference(prompt: str, **kwargs):
            observed["calls"] += 1
            with redirect_stdout(io.StringIO()):
                answer, backend, model = generate_text(prompt, **kwargs)
            observed["backend"] = backend
            observed["model"] = model
            return answer, backend, model

        runtime_stub = SimpleNamespace(recall_relevant=lambda _query, limit=3: [])
        responder = TerminalResponder(mailbox, runtime_stub)
        responder.conversation = ConversationEngine(infer=real_local_inference)

        request_id = "acceptance-" + uuid.uuid4().hex
        mailbox.send_from_owner(
            request_id,
            "Balas tepat dengan kata SIAP dan tanpa penjelasan tambahan.",
        )
        processed = responder.process_pending()
        persisted_mailbox = TerminalMailbox(mailbox_path)
        history = persisted_mailbox.list_history(after=0, limit=10)
        owner_message = next((item for item in history if item["client_message_id"] == request_id), None)
        reply_message = next((item for item in history if item["client_message_id"] == "reply:" + str(owner_message["id"])), None) if owner_message else None

        if not observed.get("backend"):
            return emit("BLOCKED", component="real_local_request_response", reason="loopback_endpoint_unreachable_or_inference_failed", external_fallback=False)
        if (processed != 1 or observed.get("backend") != "local"
                or not observed.get("model") or owner_message is None
                or owner_message["status"] != "processed"
                or reply_message is None or not reply_message["text"].strip()):
            return emit(
                "FAIL",
                component="real_local_request_response",
                backend=observed.get("backend"),
                model=observed.get("model"),
                processed=processed,
                owner_message_persisted=owner_message is not None,
                reply_persisted=reply_message is not None,
            )

        # Simulate a crash after reply persistence but before source acknowledgement.
        # Recovery must reuse the reply and must not call the model a second time.
        recovery_id = "recovery-" + uuid.uuid4().hex
        interrupted = persisted_mailbox.send_from_owner(recovery_id, "fixture for reply-recovery check")
        persisted_mailbox.send_from_dw("reply:" + str(interrupted["id"]), "persisted recovery reply")
        inference_calls_before = observed["calls"]
        recovery_processed = responder.process_pending()
        recovered_history = TerminalMailbox(mailbox_path).list_history(after=0, limit=20)
        recovered_owner = next(item for item in recovered_history if item["client_message_id"] == recovery_id)
        if (recovery_processed != 1 or recovered_owner["status"] != "processed"
                or observed["calls"] != inference_calls_before):
            return emit("FAIL", component="terminal_reply_recovery", reason="reply_was_not_reused_idempotently")

        return emit(
            "PASS",
            repository_commit=os.environ.get("GITHUB_SHA", "not-provided"),
            inference={"backend": observed["backend"], "model": observed["model"], "external_fallback": False},
            request_response={
                "request_persisted": True,
                "reply_persisted": True,
                "reply_characters": len(reply_message["text"]),
                "reply_sha256": hashlib.sha256(reply_message["text"].encode("utf-8")).hexdigest(),
            },
            memory={"persisted_after_reopen": True, "verified_events": memory_count},
            task_ledger={
                "stale_recovery": recovered_task["status"],
                "retry_and_completion": final_task["status"],
                "persisted_after_reopen": True,
            },
            terminal_recovery={"existing_reply_reused": True, "duplicate_inference": False},
            note="SQLite checks use isolated temporary databases; no existing owner data was read or modified.",
        )


if __name__ == "__main__":
    raise SystemExit(main())
