#!/usr/bin/env python3
"""Owner-run, zero-cost acceptance check for DW's real local runtime.

Uses isolated temporary SQLite databases and, when configured, sends exactly
one real request to the explicitly configured loopback model. It never installs
models, contacts hosted providers, or starts DW Terminal Runner.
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
from dw_engine.runtime import Runtime, RuntimeConfig
from dw_engine.task_ledger import TaskLedger
from dw_engine.terminal import TerminalMailbox, TerminalResponder
from llm_provider import ProviderError, generate_text, local_runtime_status


def emit(status: str, **details) -> int:
    print(json.dumps({"status": status, **details}, indent=2, ensure_ascii=False))
    return 0 if status == "PASS" else 2


def main() -> int:
    runtime_status = local_runtime_status()

    with tempfile.TemporaryDirectory(prefix="dw-local-acceptance-") as temp:
        state = Path(temp) / "state"
        state.mkdir(mode=0o700)

        # Engineering Memory: append, close/reopen, retrieve, verify full hash chain.
        memory_path = state / "engineering-memory.sqlite3"
        marker = uuid.uuid4().hex
        memory = EngineeringMemory(memory_path)
        memory.append("local_acceptance", {"marker": marker, "purpose": "runtime durability check"})
        initial_memory_count = memory.verify()
        reopened_memory = EngineeringMemory(memory_path)
        memory_count = reopened_memory.verify()
        events = reopened_memory.events_page(after_seq=0, limit=10)
        memory_ok = memory_count == initial_memory_count and any(
            item["kind"] == "local_acceptance" and item["payload"].get("marker") == marker
            for item in events
        )
        if not memory_ok:
            return emit("FAIL", component="engineering_memory", reason="persisted_event_or_hash_chain_mismatch")

        # Task Ledger: persist a running lease, recover it as interrupted, retry,
        # and complete with immutable evidence after reopening the database.
        ledger_path = state / "task-ledger.sqlite3"
        ledger = TaskLedger(ledger_path)
        ledger.register("acceptance-task", "acceptance-idempotency", max_attempts=2)
        ledger.start("acceptance-task")
        recovered = ledger.recover_stale_running(
            stale_after_seconds=60,
            now=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        reopened_ledger = TaskLedger(ledger_path)
        recovered_task = reopened_ledger.get("acceptance-task")
        if (len(recovered) != 1 or recovered_task is None
                or recovered_task["status"] != "failed"
                or recovered_task["last_error_kind"] != "worker_interrupted"):
            return emit("FAIL", component="task_ledger", reason="stale_task_recovery_not_persisted")
        reopened_ledger.retry("acceptance-task")
        reopened_ledger.start("acceptance-task")
        reopened_ledger.complete(
            "acceptance-task",
            "sha256:" + hashlib.sha256(marker.encode()).hexdigest(),
        )
        final_task = TaskLedger(ledger_path).get("acceptance-task")
        if final_task is None or final_task["status"] != "completed":
            return emit("FAIL", component="task_ledger", reason="completion_not_persisted")

        # Terminal mailbox recovery can be verified without inference: simulate
        # a crash after reply insertion but before the owner message is acknowledged.
        mailbox_path = state / "terminal-mailbox.sqlite3"
        mailbox = TerminalMailbox(mailbox_path)
        runtime_stub = SimpleNamespace(
            brain=SimpleNamespace(),
            recall_relevant=lambda _query, limit=3: [],
        )
        responder = TerminalResponder(mailbox, runtime_stub)
        recovery_id = "recovery-" + uuid.uuid4().hex
        interrupted = mailbox.send_from_owner(recovery_id, "fixture for reply-recovery check")
        mailbox.send_from_dw("reply:" + str(interrupted["id"]), "persisted recovery reply")
        recovery_processed = responder.process_pending()
        recovered_history = TerminalMailbox(mailbox_path).list_history(after=0, limit=10)
        recovered_owner = next(
            (item for item in recovered_history if item["client_message_id"] == recovery_id),
            None,
        )
        recovered_reply = TerminalMailbox(mailbox_path).existing_reply(interrupted["id"])
        recovery_ok = (
            recovery_processed == 1
            and recovered_owner is not None
            and recovered_owner["status"] == "processed"
            and recovered_reply is not None
            and recovered_reply["text"] == "persisted recovery reply"
        )
        if not recovery_ok:
            return emit("FAIL", component="terminal_reply_recovery", reason="persisted_reply_was_not_reused")

        durable_results = {
            "memory": {"persisted_after_reopen": True, "hash_chain_verified": True, "events": memory_count},
            "task_ledger": {
                "stale_recovery": recovered_task["status"],
                "retry_and_completion": final_task["status"],
                "persisted_after_reopen": True,
            },
            "terminal_recovery": {"existing_reply_reused": True, "duplicate_inference": False},
        }

        # Run exactly one real conversation only when the local endpoint/model
        # is explicitly configured. No mock is substituted when it is absent.
        if runtime_status.get("configured") is not True:
            return emit(
                "BLOCKED",
                reason="local_model_not_configured",
                inference=runtime_status,
                durable_checks=durable_results,
                external_fallback=False,
                next_step="Configure an already-installed loopback OpenAI-compatible model; this script does not download models.",
            )

        observed: dict[str, object] = {"calls": 0}

        def real_local_inference(prompt: str, **kwargs):
            observed["calls"] = int(observed["calls"]) + 1
            # llm_provider emits a safe backend timing line; capture it so this
            # command's stdout remains one machine-readable JSON document.
            try:
                with redirect_stdout(io.StringIO()):
                    answer, backend, model = generate_text(prompt, **kwargs)
            except ProviderError as exc:
                # Record only bounded diagnostic metadata; never expose provider
                # response bodies, endpoint values, prompt text, or credentials.
                observed["error_kind"] = type(exc).__name__
                observed["error_status"] = exc.status
                observed["retryable"] = exc.retryable
                raise
            except Exception as exc:
                observed["error_kind"] = type(exc).__name__
                raise
            observed["backend"] = backend
            observed["model"] = model
            return answer, backend, model

        # Exercise the real Runtime + Unified Brain path, not the minimal
        # recovery-only stub used above. This verifies that the injected
        # ConversationEngine reaches the local inference adapter through Brain.
        runtime_root = state / "runtime-repository"
        runtime_root.mkdir(mode=0o700)
        runtime = Runtime(RuntimeConfig(
            runtime_root,
            state / "conversation-runtime.sqlite3",
        ))

        # Capture only safe Brain-boundary diagnostics. Never persist arbitrary
        # exception messages, prompts, provider bodies, paths, or credentials.
        observed["brain_invocation"] = {"attempted": False}

        def safe_brain_failure(reason: object) -> str:
            if reason == "No trusted handler is bound.":
                return "handler_not_bound"
            if reason == "Capability unavailable.":
                return "capability_unavailable"
            if reason == "Undeclared operation.":
                return "operation_not_declared"
            if reason == "Unknown operation is denied by the fail-closed policy.":
                return "operation_denied_by_policy"
            if isinstance(reason, str) and reason.startswith("Handler failed: "):
                return "handler_failed"
            return "brain_invocation_denied"

        brain = runtime.brain
        original_brain_invoke = brain.invoke

        def observed_brain_invoke(capability: str, operation: str, **kwargs):
            observed["brain_invocation"] = {
                "attempted": True,
                "capability": capability,
                "operation": operation,
            }
            try:
                result = original_brain_invoke(capability, operation, **kwargs)
            except Exception as exc:
                observed["brain_invocation"]["success"] = False
                observed["brain_invocation"]["failure_kind"] = type(exc).__name__
                raise
            observed["brain_invocation"]["success"] = bool(result.success)
            if not result.success:
                observed["brain_invocation"]["failure_kind"] = safe_brain_failure(result.reason)
            return result

        brain.invoke = observed_brain_invoke
        conversation_responder = TerminalResponder(
            mailbox,
            runtime,
            conversation=ConversationEngine(infer=real_local_inference),
        )
        request_id = "acceptance-" + uuid.uuid4().hex
        mailbox.send_from_owner(
            request_id,
            "Balas tepat dengan kata SIAP dan tanpa penjelasan tambahan.",
        )
        processed = conversation_responder.process_pending()
        persisted_mailbox = TerminalMailbox(mailbox_path)
        history = persisted_mailbox.list_history(after=0, limit=10)
        owner_message = next(
            (item for item in history if item["client_message_id"] == request_id),
            None,
        )
        reply_message = next(
            (
                item for item in history
                if owner_message is not None
                and item["client_message_id"] == "reply:" + str(owner_message["id"])
            ),
            None,
        )

        if not observed.get("backend"):
            return emit(
                "BLOCKED",
                reason="loopback_endpoint_unreachable_or_inference_failed",
                inference={
                    "configured": True,
                    "backend": "loopback_only",
                    "external_fallback": False,
                    "error_kind": observed.get("error_kind"),
                    "http_status": observed.get("error_status"),
                    "retryable": observed.get("retryable"),
                },
                brain_invocation=observed.get("brain_invocation"),
                inference_adapter_reached=observed["calls"] > 0,
                durable_checks=durable_results,
            )
        if (processed != 1 or observed.get("backend") != "local"
                or not observed.get("model") or owner_message is None
                or owner_message["status"] != "processed"
                or reply_message is None or not reply_message["text"].strip()
                or observed["calls"] != 1):
            return emit(
                "FAIL",
                component="real_local_request_response",
                backend=observed.get("backend"),
                model=observed.get("model"),
                inference_calls=observed["calls"],
                processed=processed,
                owner_message_persisted=owner_message is not None,
                reply_persisted=reply_message is not None,
            )

        return emit(
            "PASS",
            repository_commit=os.environ.get("GITHUB_SHA", "not-provided"),
            inference={
                "backend": observed["backend"],
                "model": observed["model"],
                "inference_calls": observed["calls"],
                "external_fallback": False,
            },
            request_response={
                "request_persisted": True,
                "reply_persisted": True,
                "reply_characters": len(reply_message["text"]),
                "reply_sha256": hashlib.sha256(reply_message["text"].encode("utf-8")).hexdigest(),
            },
            durable_checks=durable_results,
            note="SQLite checks use isolated temporary databases; no existing owner data was read or modified.",
        )


if __name__ == "__main__":
    raise SystemExit(main())
