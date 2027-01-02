#!/usr/bin/env python3
"""Bounded live Inferway smoke and optional DW self-coding lifecycle acceptance."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dw_engine.conversation import ConversationEngine, ConversationUnavailable
from dw_engine.self_coding_acceptance import evaluate_self_coding_acceptance
from llm_provider import ProviderError

if not os.environ.get("INFERWAY_API_KEY"):
    raise SystemExit("INFERWAY_API_KEY is not configured; no API request was sent.")
if os.environ.get("DW_CODING_PROVIDER") != "inferway":
    raise SystemExit("DW_CODING_PROVIDER must explicitly be inferway.")

self_coding_result = None
report = {
    "provider": "inferway", "model": os.environ.get("DW_INFERWAY_MODEL"),
    "auth": "configured", "fallback": False, "non_streaming": "not_run",
    "streaming": "not_run", "response_chars": 0, "stream_chars": 0,
    "stream_chunks": 0, "self_coding": "not_requested", "passed": False,
}


def export_self_coding_evidence(result=None, error=None):
    runner_temp = Path(os.environ.get("RUNNER_TEMP", tempfile.gettempdir())).resolve()
    artifact_dir = runner_temp / "dw-inferway-self-coding-evidence"
    artifact_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    payload = {
        "schema": 1, "provider": "inferway", "model": os.environ.get("DW_INFERWAY_MODEL"),
        "status": result.get("status") if isinstance(result, dict) else "error",
        "task_id": result.get("task_id") if isinstance(result, dict) else None,
        "evidence_ref": ((result.get("evidence_ref") or result.get("failure_evidence_ref"))
                         if isinstance(result, dict) else None),
        "failure_kind": result.get("error_kind") if isinstance(result, dict) else type(error).__name__ if error else None,
        "ledger_status": (result.get("ledger") or {}).get("status") if isinstance(result, dict) else None,
        "block_reason": (result.get("ledger") or {}).get("last_error_kind") if isinstance(result, dict) else None,
        "error": str(error)[:500] if error else result.get("error_message") if isinstance(result, dict) else None,
        "repair_attempts": (result.get("generated") or {}).get("repair_attempts") if isinstance(result, dict) else None,
        "changed_paths": [], "diff_sha256": None, "diff_bytes": 0,
        "persisted_evidence": [], "passed": False,
    }
    root = Path.cwd()
    diff = subprocess.run(["git", "diff", "--binary", "HEAD", "--"], cwd=root,
                          capture_output=True, check=False).stdout
    changed = subprocess.run(["git", "diff", "--name-only", "HEAD", "--"], cwd=root,
                             capture_output=True, text=True, check=False).stdout.splitlines()
    if diff:
        (artifact_dir / "self-coding.patch").write_bytes(diff)
        payload["diff_sha256"] = hashlib.sha256(diff).hexdigest()
        payload["diff_bytes"] = len(diff)
    payload["changed_paths"] = sorted(set(changed))
    persisted_evidence_payloads = []
    digest_verified_evidence_payloads = []
    if isinstance(result, dict):
        generated = result.get("generated") or {}
        expected = generated.get("diff_sha256")
        if expected and payload["diff_sha256"] and expected != payload["diff_sha256"]:
            payload["error"] = "Lifecycle diff digest differs from final working-tree diff."
        evidence_ref = result.get("evidence_ref")
        evidence_dir = Path(os.environ.get("DW_INFERWAY_STATE_DIR", "")) / "evidence"
        if evidence_dir.is_dir() and not evidence_dir.is_symlink():
            for source in sorted(evidence_dir.glob("*.json")):
                if source.is_file() and not source.is_symlink():
                    destination = artifact_dir / source.name
                    shutil.copyfile(source, destination)
                    payload["persisted_evidence"].append(destination.name)
                    evidence_payload = None
                    try:
                        evidence_payload = json.loads(destination.read_text(encoding="utf-8"))
                        if isinstance(evidence_payload, dict):
                            persisted_evidence_payloads.append(evidence_payload)
                        else:
                            evidence_payload = None
                    except (OSError, ValueError):
                        pass
                    if evidence_ref and evidence_ref.startswith("sha256:"):
                        actual = "sha256:" + hashlib.sha256(destination.read_bytes()).hexdigest()
                        if actual == evidence_ref:
                            payload["evidence_digest_verified"] = True
                            if isinstance(evidence_payload, dict):
                                digest_verified_evidence_payloads.append(evidence_payload)
    acceptance = evaluate_self_coding_acceptance(
        result=result if isinstance(result, dict) else None,
        changed_paths=payload["changed_paths"],
        persisted_evidence=digest_verified_evidence_payloads,
        evidence_digest_verified=payload.get("evidence_digest_verified") is True,
    )
    payload.update(acceptance)
    payload["passed"] = bool(
        acceptance["passed"]
        and payload["changed_paths"] and payload["diff_sha256"]
        and payload["persisted_evidence"]
        and payload.get("error") is None
    )
    (artifact_dir / "self-coding-report.json").write_text(
        json.dumps(payload, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    print("DW_INFERWAY_SELF_CODING_REPORT=" + str(artifact_dir / "self-coding-report.json"))
    return payload


try:
    class _EmptyMailbox:
        def list_history(self, after=0, limit=100):
            return []

    engine = ConversationEngine()
    mailbox = _EmptyMailbox()
    answer = engine.reply(mailbox, "Reply briefly with a confirmation.")
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError("DW Core non-streaming response was empty.")
    report["response_chars"] = len(answer.strip())
    report["non_streaming"] = "passed"

    chunks = [chunk for chunk in engine.stream_reply(
        mailbox, "Reply briefly with a streaming confirmation."
    ) if isinstance(chunk, str)]
    streamed_text = "".join(chunks).strip()
    if not streamed_text:
        raise RuntimeError("DW Core streaming response was empty.")
    report["stream_chars"] = len(streamed_text)
    report["stream_chunks"] = len(chunks)
    report["streaming"] = "passed"

    if os.environ.get("DW_INFERWAY_SELF_CODING_ACCEPTANCE") == "1":
        # Smoke tests stay token-bounded. The coding lifecycle receives a bounded
        # budget; HTTP 402 remains a hard stop with no paid fallback.
        os.environ["DW_MAX_OUTPUT_TOKENS"] = "4096"
        os.environ["DW_INFERWAY_TIMEOUT_SECONDS"] = "180"
        state_dir = Path(tempfile.mkdtemp(
            prefix="dw-inferway-self-coding-",
            dir=os.environ.get("RUNNER_TEMP") or tempfile.gettempdir(),
        ))
        os.chmod(state_dir, 0o700)
        os.environ["DW_INFERWAY_STATE_DIR"] = str(state_dir)
        from dw_engine.workflow import run_lifecycle
        self_coding_result = run_lifecycle(Path.cwd(), state_dir / "memory.sqlite")
        self_coding = export_self_coding_evidence(result=self_coding_result)
        report["self_coding"] = self_coding
        if not self_coding["passed"]:
            raise RuntimeError("DW self-coding lifecycle did not reach verified completion.")
    report["passed"] = True
except ConversationUnavailable as exc:
    cause = exc.__cause__
    report["error"] = str(cause)[:180] if isinstance(cause, ProviderError) else type(exc).__name__
except ProviderError as exc:
    report["error"] = str(exc)[:180]
except Exception as exc:
    report["error"] = type(exc).__name__
    if os.environ.get("DW_INFERWAY_SELF_CODING_ACCEPTANCE") == "1":
        try:
            export_self_coding_evidence(result=self_coding_result, error=exc)
        except Exception:
            report["evidence_error"] = "evidence_export_failed"

print(json.dumps(report, sort_keys=True))
if not report["passed"]:
    sys.exit(1)
