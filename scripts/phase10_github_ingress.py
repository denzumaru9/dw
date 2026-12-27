#!/usr/bin/env python3
"""Fail-closed validator for the Phase 10 public GitHub comment mailbox."""
from __future__ import annotations
import argparse
import json
import os
import re
import sys
import uuid
from pathlib import Path
from typing import Any

REPOSITORY = "denzumaru9/dw"
MAILBOX_ISSUE = 227
OWNER_ACCOUNT_ID = 91170423
MAX_COMMENT_BYTES = 8192
MAX_REQUEST_BYTES = 3500
ENVELOPE_PREFIX = "DW-BRIDGE/1\\n"
_ALLOWED_KEYS = {"request_id", "conversation_id", "text"}


class IngressRejected(ValueError):
    """An event is outside the fixed owner mailbox contract."""


def _uuid(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise IngressRejected(f"invalid_{field}")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError):
        raise IngressRejected(f"invalid_{field}") from None
    if str(parsed) != value.lower():
        raise IngressRejected(f"invalid_{field}")
    return str(parsed)


def validate_event(event: dict[str, Any]) -> dict[str, str]:
    """Return safe correlation metadata; never return the request text."""
    if not isinstance(event, dict):
        raise IngressRejected("invalid_event")
    if event.get("action") != "created":
        raise IngressRejected("unsupported_action")
    repository = event.get("repository")
    if not isinstance(repository, dict) or repository.get("full_name") != REPOSITORY:
        raise IngressRejected("wrong_repository")
    issue = event.get("issue")
    if not isinstance(issue, dict) or issue.get("number") != MAILBOX_ISSUE:
        raise IngressRejected("wrong_issue")
    if issue.get("pull_request") is not None:
        raise IngressRejected("pull_request_comment")
    comment = event.get("comment")
    if not isinstance(comment, dict):
        raise IngressRejected("missing_comment")
    author = comment.get("user")
    if not isinstance(author, dict) or author.get("id") != OWNER_ACCOUNT_ID:
        raise IngressRejected("unauthorized_author")
    if author.get("type") == "Bot":
        raise IngressRejected("bot_author")
    comment_id = comment.get("id")
    if not isinstance(comment_id, int) or isinstance(comment_id, bool) or comment_id <= 0:
        raise IngressRejected("invalid_comment_id")
    body = comment.get("body")
    if not isinstance(body, str) or not body.startswith(ENVELOPE_PREFIX):
        raise IngressRejected("invalid_envelope")
    if len(body.encode("utf-8")) > MAX_COMMENT_BYTES:
        raise IngressRejected("comment_too_large")
    try:
        envelope = json.loads(body[len(ENVELOPE_PREFIX):])
    except (json.JSONDecodeError, TypeError):
        raise IngressRejected("invalid_envelope_json") from None
    if not isinstance(envelope, dict) or set(envelope) != _ALLOWED_KEYS:
        raise IngressRejected("invalid_envelope_fields")
    request_id = _uuid(envelope.get("request_id"), "request_id")
    conversation_id = _uuid(envelope.get("conversation_id"), "conversation_id")
    text = envelope.get("text")
    if not isinstance(text, str) or not text.strip():
        raise IngressRejected("empty_request")
    if len(text.encode("utf-8")) > MAX_REQUEST_BYTES:
        raise IngressRejected("request_too_large")
    if text != text.strip():
        raise IngressRejected("request_not_trimmed")
    if re.search(r"[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f]", text):
        raise IngressRejected("request_has_control_characters")
    return {
        "status": "validated_only",
        "comment_id": str(comment_id),
        "request_id": request_id,
        "conversation_id": conversation_id,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    if not args.validate_only:
        print("refusing_without_validate_only", file=sys.stderr)
        return 2
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if not event_path:
        print("missing_event_path", file=sys.stderr)
        return 2
    try:
        event = json.loads(Path(event_path).read_text(encoding="utf-8"))
        result = validate_event(event)
    except (OSError, json.JSONDecodeError):
        print("invalid_event_payload", file=sys.stderr)
        return 1
    except IngressRejected as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    print("relay_disabled: no TerminalHub request was sent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
