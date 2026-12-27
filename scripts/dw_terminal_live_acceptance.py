#!/usr/bin/env python3
"""Live acceptance test for the running DW Terminal API and local Brain inference."""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from llm_provider import local_runtime_status


def _request(base: str, token: str, path: str, *, payload: dict | None = None) -> dict:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        base + path,
        data=body,
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="GET" if payload is None else "POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not isinstance(result, dict):
        raise RuntimeError("Terminal API returned a non-object response.")
    return result


def main() -> int:
    base = os.getenv("DW_TERMINAL_BASE_URL", "http://127.0.0.1:8765").rstrip("/")
    parsed = urllib.parse.urlparse(base)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        print(json.dumps({
            "status": "BLOCKED",
            "reason": "acceptance_test_requires_loopback_http",
        }, indent=2))
        return 2

    token_file = Path(os.getenv(
        "DW_TERMINAL_OWNER_TOKEN_FILE",
        str(Path.home() / ".dw" / "terminal-owner-token"),
    )).expanduser()
    if not token_file.is_file():
        print(json.dumps({"status": "BLOCKED", "reason": "owner_token_file_missing"}, indent=2))
        return 2
    token = token_file.read_text(encoding="utf-8").strip()
    if len(token.encode("utf-8")) < 32:
        print(json.dumps({"status": "BLOCKED", "reason": "owner_token_invalid"}, indent=2))
        return 2

    inference = local_runtime_status()
    if inference.get("configured") is not True or inference.get("external_fallback") is not False:
        print(json.dumps({
            "status": "BLOCKED",
            "reason": "local_inference_not_configured",
            "inference": inference,
        }, ensure_ascii=False, indent=2))
        return 2

    marker = "DW_E2E_OK"
    message_id = "dw-e2e-" + uuid.uuid4().hex
    message = "Balas tepat satu baris dengan teks ini saja: " + marker
    try:
        accepted = _request(base, token, "/v1/terminal/messages", payload={
            "message_id": message_id,
            "text": message,
        })
        owner_message = accepted.get("message")
        if not isinstance(owner_message, dict) or owner_message.get("client_message_id") != message_id:
            raise RuntimeError("Terminal API did not acknowledge the submitted owner message.")
        owner_id = owner_message.get("id")
        if isinstance(owner_id, bool) or not isinstance(owner_id, int) or owner_id < 1:
            raise RuntimeError("Terminal API returned an invalid owner message id.")

        timeout = max(10, min(600, int(os.getenv("DW_TERMINAL_E2E_TIMEOUT_SECONDS", "180"))))
        deadline = time.monotonic() + timeout
        reply = None
        last_status = None
        while time.monotonic() < deadline:
            query = urllib.parse.urlencode({"after": max(0, owner_id - 1), "limit": 10})
            history = _request(base, token, "/v1/terminal/history?" + query)
            messages = history.get("messages", [])
            if not isinstance(messages, list):
                raise RuntimeError("Terminal history response has an invalid messages field.")
            owner_row = next((
                item for item in messages
                if isinstance(item, dict)
                and item.get("direction") == "owner_to_dw"
                and item.get("client_message_id") == message_id
            ), None)
            if owner_row is not None:
                last_status = owner_row.get("status")
            reply = next((
                item for item in messages
                if isinstance(item, dict)
                and item.get("direction") == "dw_to_owner"
                and item.get("client_message_id") == "reply:" + str(owner_id)
            ), None)
            if reply is not None:
                break
            # The API is rate-limited to 60 authenticated requests per minute.
            time.sleep(2)

        if reply is None:
            print(json.dumps({
                "status": "FAIL",
                "reason": "reply_timeout",
                "owner_message_id": owner_id,
                "owner_message_status": last_status,
                "timeout_seconds": timeout,
                "backend": inference.get("backend"),
                "external_fallback": inference.get("external_fallback"),
            }, ensure_ascii=False, indent=2))
            return 1

        reply_text = reply.get("text")
        reply_text = reply_text if isinstance(reply_text, str) else ""
        owner_processed = last_status == "processed"
        reply_delivered = reply.get("status") == "delivered"
        marker_present = marker in reply_text
        report = {
            "status": "PASS" if owner_processed and reply_delivered and marker_present else "FAIL",
            "backend": inference.get("backend"),
            "external_fallback": inference.get("external_fallback"),
            "owner_message_id": owner_id,
            "owner_message_status": last_status,
            "reply_message_id": reply.get("id"),
            "reply_client_message_id": reply.get("client_message_id"),
            "reply_status": reply.get("status"),
            "marker_present": marker_present,
            "reply_excerpt": reply_text[:200],
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["status"] == "PASS" else 1
    except (OSError, ValueError, urllib.error.URLError, json.JSONDecodeError, RuntimeError) as exc:
        print(json.dumps({
            "status": "FAIL",
            "reason": type(exc).__name__,
            "detail": str(exc)[:200],
        }, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
