#!/usr/bin/env python3
"""Owner-only GitHub issue-comment bridge to the authenticated DW Terminal API."""
from __future__ import annotations
import argparse, hashlib, hmac, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request, uuid
from pathlib import Path
from typing import Any

REPOSITORY = "denzumaru9/dw"
MAILBOX_ISSUE = 227
OWNER_ACCOUNT_ID = 91170423
MAX_COMMENT_BYTES = 8192
MAX_REQUEST_BYTES = 3500
ENVELOPE_PREFIX = "DW-BRIDGE/1\n"
KEY_ID = "installation-v1"
WORKER_HOST = "dw-memory-worker.denzumaru.workers.dev"
ALLOWED_KEYS = {"request_id", "conversation_id", "text"}
USER_AGENT = "DW-Phase10-GitHub-Bridge/1.0"
SENSITIVE_OUTPUT_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,}", re.IGNORECASE),
    re.compile(r"\b(?:api[_-]?key|access[_-]?token|client[_-]?secret)\s*[:=]\s*[\"']?[A-Za-z0-9._~+/=-]{16,}", re.IGNORECASE),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
)


class IngressRejected(ValueError):
    pass


class BridgeFailure(RuntimeError):
    pass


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
    if not isinstance(event, dict) or event.get("action") != "created":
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
    if not isinstance(envelope, dict) or set(envelope) != ALLOWED_KEYS:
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
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", text):
        raise IngressRejected("request_has_control_characters")
    return {"comment_id": str(comment_id), "request_id": request_id,
            "conversation_id": conversation_id, "text": text}


def gateway_base_url(raw: str) -> str:
    if not isinstance(raw, str) or len(raw) > 512:
        raise BridgeFailure("gateway_url_invalid")
    parsed = urllib.parse.urlsplit(raw)
    if (parsed.scheme != "https" or parsed.hostname != WORKER_HOST
        or parsed.username is not None or parsed.password is not None
        or parsed.port not in (None, 443) or parsed.query or parsed.fragment
        or parsed.path not in ("", "/")):
        raise BridgeFailure("gateway_url_not_allowlisted")
    return "https://" + WORKER_HOST


def signed_worker_request(base: str, installation_id: str, token: str,
                          method: str, path_and_query: str,
                          payload: dict[str, Any] | None = None) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", installation_id):
        raise BridgeFailure("installation_id_invalid")
    if not re.fullmatch(r"[A-Za-z0-9._~+/=-]{32,4096}", token):
        raise BridgeFailure("installation_token_invalid")
    body = b"" if payload is None else json.dumps(
        payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode("utf-8")
    timestamp, nonce = str(int(time.time())), str(uuid.uuid4())
    digest = hashlib.sha256(body).hexdigest()
    canonical = "\n".join((method.upper(), path_and_query, timestamp, nonce,
                             digest, installation_id, KEY_ID)).encode("utf-8")
    signature = hmac.new(token.encode("utf-8"), canonical, hashlib.sha256).hexdigest()
    headers = {
        "Authorization": "Bearer " + token,
        "X-DW-Installation-ID": installation_id,
        "X-DW-Gateway-Timestamp": timestamp,
        "X-DW-Gateway-Nonce": nonce,
        "X-DW-Body-SHA256": digest,
        "X-DW-Gateway-Key-ID": KEY_ID,
        "X-DW-Gateway-Signature": signature,
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(base + path_and_query,
        data=body if payload is not None else None, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read(1_100_000)
            if len(raw) > 1_048_576:
                raise BridgeFailure("worker_response_too_large")
            result = json.loads(raw.decode("utf-8"))
            if not isinstance(result, dict):
                raise BridgeFailure("worker_response_invalid")
            return result
    except urllib.error.HTTPError as exc:
        raise BridgeFailure("worker_http_" + str(exc.code)) from None
    except (urllib.error.URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise BridgeFailure("worker_request_failed") from None


def github_api(method: str, url: str, token: str, payload: dict[str, Any] | None = None) -> Any:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": USER_AGENT}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read(1_100_000)
            if len(raw) > 1_048_576:
                raise BridgeFailure("github_response_too_large")
            return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise BridgeFailure("github_api_http_" + str(exc.code)) from None
    except (urllib.error.URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise BridgeFailure("github_api_request_failed") from None


def publish_reply(comment_id: str, request_id: str, reply_text: str, github_token: str) -> None:
    if any(pattern.search(reply_text) for pattern in SENSITIVE_OUTPUT_PATTERNS):
        raise BridgeFailure("dw_reply_sensitive_output_blocked")
    marker = f"<!-- DW-BRIDGE-REPLY:{comment_id}:{request_id} -->"
    base_url = f"https://api.github.com/repos/{REPOSITORY}/issues/{MAILBOX_ISSUE}/comments"
    # Search every page before publishing. If the bounded scan cannot prove that
    # the marker is absent, fail closed rather than risk a duplicate public reply.
    for page in range(1, 101):
        existing = github_api(
            "GET", base_url + "?" + urllib.parse.urlencode({
                "per_page": 100, "sort": "created", "direction": "desc", "page": page,
            }), github_token)
        if not isinstance(existing, list):
            raise BridgeFailure("github_comments_response_invalid")
        if any(isinstance(item, dict) and marker in str(item.get("body", "")) for item in existing):
            return
        if len(existing) < 100:
            break
    else:
        raise BridgeFailure("github_comment_history_too_large")

    # DW output is untrusted text. Render it as escaped literal text, not Markdown
    # or HTML, so a model reply cannot inject links, images, mentions, or markup.
    safe_reply = html.escape(reply_text[:12000].replace("@", "@\u200b"))
    body = (f"**DW reply**\n\n<pre>{safe_reply}</pre>\n\n{marker}\n\n"
            f"_Request correlation: {request_id} · source comment {comment_id}._")
    github_api("POST", base_url, github_token, {"body": body})

def run_bridge(event: dict[str, Any]) -> int:
    details = validate_event(event)
    base = gateway_base_url(os.environ.get("DW_TERMINAL_GATEWAY_URL", ""))
    installation_id = os.environ.get("DW_TERMINAL_INSTALLATION_ID", "")
    installation_token = os.environ.get("DW_TERMINAL_INSTALLATION_TOKEN", "")
    github_token = os.environ.get("GITHUB_TOKEN", "")
    if not github_token or len(github_token) < 20:
        raise BridgeFailure("github_token_missing")
    comment_id, request_id = details["comment_id"], details["request_id"]
    message_id = "gh-comment-" + comment_id + "-" + details["conversation_id"]
    accepted = signed_worker_request(base, installation_id, installation_token, "POST",
        "/v1/terminal/messages", {"message_id": message_id, "text": details["text"]})
    message = accepted.get("message")
    if not isinstance(message, dict) or message.get("client_message_id") != message_id:
        raise BridgeFailure("worker_acceptance_invalid")
    owner_id = message.get("id")
    if isinstance(owner_id, bool) or not isinstance(owner_id, int) or owner_id < 1:
        raise BridgeFailure("worker_message_id_invalid")

    deadline = time.monotonic() + 900
    reply, owner_status = None, None
    while time.monotonic() < deadline:
        query = urllib.parse.urlencode({"after": max(0, owner_id - 1), "limit": 50})
        history = signed_worker_request(base, installation_id, installation_token, "GET",
                                        "/v1/terminal/history?" + query)
        rows = history.get("messages")
        if not isinstance(rows, list):
            raise BridgeFailure("worker_history_invalid")
        owner = next((row for row in rows if isinstance(row, dict)
            and row.get("id") == owner_id and row.get("direction") == "owner_to_dw"
            and row.get("client_message_id") == message_id), None)
        if owner is not None:
            owner_status = owner.get("status")
        reply = next((row for row in rows if isinstance(row, dict)
            and row.get("direction") == "dw_to_owner"
            and row.get("client_message_id") == "reply:" + str(owner_id)), None)
        if owner_status == "processed" and reply is not None and reply.get("status") == "delivered":
            break
        time.sleep(10)
    if reply is None or owner_status != "processed" or reply.get("status") != "delivered":
        raise BridgeFailure("dw_reply_timeout_or_not_processed")
    reply_text = reply.get("text")
    if not isinstance(reply_text, str) or not reply_text.strip():
        raise BridgeFailure("dw_reply_empty")
    publish_reply(comment_id, request_id, reply_text, github_token)
    print(json.dumps({"status": "reply_published", "comment_id": comment_id,
        "request_id": request_id, "owner_message_id": owner_id,
        "reply_message_id": reply.get("id")}, sort_keys=True))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--validate-only", action="store_true")
    mode.add_argument("--relay", action="store_true")
    args = parser.parse_args()
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if not event_path:
        print("missing_event_path", file=sys.stderr)
        return 2
    try:
        event = json.loads(Path(event_path).read_text(encoding="utf-8"))
        if args.validate_only:
            result = validate_event(event)
            result.pop("text", None)
            print(json.dumps({"status": "validated_only", **result}, sort_keys=True))
            return 0
        return run_bridge(event)
    except (OSError, json.JSONDecodeError):
        print("invalid_event_payload", file=sys.stderr)
        return 1
    except (IngressRejected, BridgeFailure) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
