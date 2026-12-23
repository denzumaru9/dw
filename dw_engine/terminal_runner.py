"""One-shot GitHub Actions runner for the authenticated DW Terminal mailbox."""
from __future__ import annotations
import hashlib, hmac, json, os, signal, time, urllib.error, urllib.request, uuid
from pathlib import Path
from .runtime import Runtime, RuntimeConfig
from .terminal import TerminalMailbox, TerminalResponder

def _request(base_url: str, installation_id: str, token: str, method: str, path: str, payload: dict | None = None) -> dict:
    body = b"" if payload is None else json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    timestamp, nonce, key_id = str(int(time.time())), str(uuid.uuid4()), "installation-v1"
    digest = hashlib.sha256(body).hexdigest()
    canonical = "\n".join((method.upper(), path, timestamp, nonce, digest, installation_id, key_id))
    signature = hmac.new(token.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
    request = urllib.request.Request(base_url.rstrip("/") + path, data=body if method.upper() != "GET" else None, method=method.upper(), headers={
        "Authorization": "Bearer " + token, "Content-Type": "application/json", "Accept": "application/json",
        "User-Agent": "DW-Terminal-Runner/1.0",
        "X-DW-Installation-Id": installation_id, "X-DW-Gateway-Timestamp": timestamp,
        "X-DW-Gateway-Nonce": nonce, "X-DW-Body-Sha256": digest,
        "X-DW-Gateway-Key-Id": key_id, "X-DW-Gateway-Signature": signature,
    })
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read(65537)
            if len(raw) > 65536: raise RuntimeError("DW gateway response exceeded the size limit.")
            result = json.loads(raw.decode("utf-8"))
            if not isinstance(result, dict): raise RuntimeError("Invalid DW gateway response.")
            return result
    except urllib.error.HTTPError as exc:
        # Log only allowlisted response metadata; never print response bodies or credentials.
        headers = exc.headers
        content_type = (headers.get("content-type", "unknown") if headers else "unknown").split(";", 1)[0].strip().lower()
        content_type = content_type if content_type in {"application/json", "text/html", "text/plain"} else "other"
        server = (headers.get("server", "unknown") if headers else "unknown").lower()
        server = server if server in {"cloudflare", "nginx", "envoy"} else "other"
        edge_ray = headers.get("cf-ray", "unavailable") if headers else "unavailable"
        edge_ray = edge_ray[:80] if edge_ray and edge_ray.replace("-", "").replace("_", "").isalnum() else "unavailable"
        request_id = headers.get("x-request-id", "unavailable") if headers else "unavailable"
        gateway_code = "unavailable"
        upstream_code = "unavailable"
        response_bytes = 0
        body_fingerprint = "unavailable"
        json_shape = "unavailable"
        json_keys = "unavailable"
        error_type = "unavailable"
        errors_type = "unavailable"
        first_error_type = "unavailable"
        first_error_keys = "unavailable"
        try:
            raw_error = exc.read(4096)
            response_bytes = len(raw_error)
            body_fingerprint = hashlib.sha256(raw_error).hexdigest()[:16]
            error_payload = json.loads(raw_error.decode("utf-8"))
            json_shape = "object" if isinstance(error_payload, dict) else "array" if isinstance(error_payload, list) else type(error_payload).__name__
            if isinstance(error_payload, dict):
                safe_keys = {"success", "errors", "messages", "error", "request_id", "result", "status", "code", "message", "detail", "title", "type", "ray_id"}
                json_keys = ",".join(sorted(key for key in error_payload if key in safe_keys)) or "other"
                error_type = type(error_payload.get("error")).__name__
                errors = error_payload.get("errors")
                errors_type = type(errors).__name__
                # Cloudflare-generated errors commonly use {success, errors, messages},
                # while the DW Worker uses {error, request_id}. Never log provider text.
                if isinstance(errors, list) and errors:
                    first_error = errors[0]
                    first_error_type = type(first_error).__name__
                    if isinstance(first_error, dict):
                        first_error_keys = ",".join(sorted(key for key in first_error if key in safe_keys)) or "other"
                        numeric_code = first_error.get("code")
                        if isinstance(numeric_code, int) and not isinstance(numeric_code, bool) and 0 <= numeric_code <= 999999:
                            upstream_code = str(numeric_code)
                            gateway_code = f"cloudflare_error_{numeric_code}"
                if gateway_code == "unavailable":
                    candidate = error_payload.get("error")
                    if isinstance(candidate, str) and candidate.replace("_", "").isalnum() and len(candidate) <= 64:
                        gateway_code = candidate
                    elif error_payload.get("success") is False and isinstance(errors, list):
                        gateway_code = "cloudflare_error_envelope"
                candidate_id = error_payload.get("request_id")
                if isinstance(candidate_id, str) and len(candidate_id) <= 64 and all(ch.isalnum() or ch in "-_" for ch in candidate_id):
                    request_id = candidate_id
        except (OSError, UnicodeDecodeError, ValueError):
            if content_type == "text/html":
                gateway_code = "edge_html_response"
            elif content_type == "text/plain":
                gateway_code = "edge_text_response"
            else:
                gateway_code = "non_json_gateway_response"
        if request_id == "unavailable" and edge_ray != "unavailable":
            request_id = edge_ray
        raise RuntimeError(
            f"DW gateway returned HTTP {exc.code}; code={gateway_code}; "
            f"upstream_code={upstream_code}; content_type={content_type}; "
            f"server={server}; response_bytes={response_bytes}; "
            f"json_shape={json_shape}; json_keys={json_keys}; "
            f"error_type={error_type}; errors_type={errors_type}; "
            f"first_error_type={first_error_type}; first_error_keys={first_error_keys}; "
            f"body_fingerprint={body_fingerprint}; request_id={request_id}."
        ) from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise RuntimeError(f"DW gateway request failed ({type(exc).__name__}).") from None

class _ResponderDeadlineExceeded(BaseException):
    """Uncatchable by ordinary application exception handlers; abort the run."""


def _handle_with_timeout(responder: TerminalResponder, message: str, timeout_seconds: int = 45) -> str:
    """Run one response with a hard wall-clock deadline on the hosted Linux runner."""
    if timeout_seconds <= 0:
        raise ValueError("Responder timeout must be positive.")
    if not hasattr(signal, "setitimer") or not hasattr(signal, "ITIMER_REAL"):
        raise RuntimeError("DW runner requires a platform with interruptible wall-clock timers.")
    previous_handler = signal.getsignal(signal.SIGALRM)

    def expired(_signum, _frame):
        raise _ResponderDeadlineExceeded("DW responder exceeded its execution deadline.")

    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, timeout_seconds)
    try:
        return responder.handle(message)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)

def _validate_reply_response(response: dict, source_message_id: int, reply: str) -> None:
    message = response.get("message")
    if not isinstance(message, dict):
        raise SystemExit("Invalid reply response.")
    reply_id = message.get("id")
    if (isinstance(reply_id, bool) or not isinstance(reply_id, int) or reply_id <= 0
            or message.get("direction") != "dw_to_owner"
            or message.get("client_message_id") != f"reply:{source_message_id}"
            or message.get("text") != reply):
        raise SystemExit("Invalid reply response correlation.")


def main() -> int:
    base = os.environ.get("DW_TERMINAL_GATEWAY_URL", "").strip()
    installation = os.environ.get("DW_TERMINAL_INSTALLATION_ID", "").strip()
    token = os.environ.get("DW_TERMINAL_INSTALLATION_TOKEN", "")
    if not base.startswith("https://") or not installation or len(token.encode()) < 32:
        raise SystemExit("DW Terminal gateway configuration is incomplete.")
    batch = _request(base, installation, token, "POST", "/v1/terminal/runner/claim", {"limit": 1})
    messages = batch.get("messages", [])
    if not isinstance(messages, list) or len(messages) > 1:
        raise SystemExit("Invalid queue batch.")
    # Never silently skip a claimed row: that would report a successful run
    # while leaving the message leased until the gateway claim timeout.
    if messages:
        claimed = messages[0]
        if not isinstance(claimed, dict):
            raise SystemExit("Invalid claimed message.")
        message_id = claimed.get("id")
        message_text = claimed.get("text")
        if (isinstance(message_id, bool) or not isinstance(message_id, int)
                or message_id <= 0 or not isinstance(message_text, str)
                or not message_text or len(message_text) > 4000):
            raise SystemExit("Invalid claimed message.")
    if not messages:
        print("DW Terminal runner completed; processed=0")
        return 0
    temp = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "dw-terminal"
    temp.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(temp, 0o700)
    # Never point the hosted responder at the checked-out DW engine repository.
    # Its runtime context is an isolated, ephemeral directory under RUNNER_TEMP.
    root = Path(os.environ.get("DW_TERMINAL_RUNTIME_ROOT", temp / "runtime-context")).resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    runtime = Runtime(RuntimeConfig(root, temp / "dw-terminal-runtime.sqlite3"))
    mailbox = TerminalMailbox(temp / "dw-terminal-mailbox.sqlite3")
    responder = TerminalResponder(mailbox, runtime)
    # Rehydrate a bounded authenticated history window for multi-turn context.
    history_cursor = 0
    history_count = 0
    # Rehydrate a bounded latest-window-sized history in ascending cursor pages.
    for _ in range(10):
        history = _request(
            base, installation, token, "GET",
            f"/v1/terminal/history?after={history_cursor}&limit=50",
        )
        history_messages = history.get("messages", [])
        if not isinstance(history_messages, list) or len(history_messages) > 50:
            raise SystemExit("Invalid conversation history response.")
        if not history_messages:
            next_cursor = history.get("next_cursor")
            if isinstance(next_cursor, bool) or not isinstance(next_cursor, int) or next_cursor != history_cursor:
                raise SystemExit("Invalid conversation history cursor.")
            break
        previous_cursor = history_cursor
        for prior in history_messages:
            if not isinstance(prior, dict):
                raise SystemExit("Invalid conversation history row.")
            message_id = prior.get("id")
            if (isinstance(message_id, bool) or not isinstance(message_id, int)
                    or message_id <= history_cursor):
                raise SystemExit("Invalid conversation history row id.")
            history_cursor = message_id
            direction = prior.get("direction")
            client_id = prior.get("client_message_id")
            prior_text = prior.get("text")
            if not isinstance(client_id, str) or not isinstance(prior_text, str):
                raise SystemExit("Invalid conversation history row.")
            if direction == "owner_to_dw":
                mailbox.send_from_owner(client_id, prior_text)
            elif direction == "dw_to_owner":
                mailbox.send_from_dw(client_id, prior_text)
            else:
                raise SystemExit("Invalid conversation history direction.")
        next_cursor = history.get("next_cursor")
        if (isinstance(next_cursor, bool) or not isinstance(next_cursor, int)
                or next_cursor != history_cursor or history_cursor <= previous_cursor):
            raise SystemExit("Invalid conversation history cursor.")
        history_count += len(history_messages)
        if len(history_messages) < 50 or history_count >= 500:
            break
    for item in messages:
        message = item["text"]
        try:
            reply = _handle_with_timeout(responder, message)
        except _ResponderDeadlineExceeded:
            # Abort the whole run without replying; the claim lease allows a later retry.
            raise SystemExit("DW responder exceeded the 45-second deadline; runner stopped safely.") from None
        except Exception as exc:
            # Keep the owner-visible failure actionable without echoing exception
            # contents, user text, paths, or provider/server response bodies.
            reply = (
                f"DW pemrosesan internal gagal ({type(exc).__name__}). "
                "Tidak ada tugas yang dijalankan. Periksa /status dan coba lagi setelah kendala diperbaiki."
            )
        reply_text = reply[:4000]
        reply_response = _request(
            base, installation, token, "POST", "/v1/terminal/runner/reply",
            {"message_id": item["id"], "text": reply_text},
        )
        _validate_reply_response(reply_response, item["id"], reply_text)
    print(f"DW Terminal runner completed; processed={len(messages)}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
