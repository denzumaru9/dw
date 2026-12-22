"""One-shot GitHub Actions runner for the authenticated DW Terminal mailbox."""
from __future__ import annotations
import hashlib, hmac, json, os, time, urllib.error, urllib.request, uuid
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
        try:
            raw_error = exc.read(4096)
            error_payload = json.loads(raw_error.decode("utf-8"))
            if isinstance(error_payload, dict):
                candidate = error_payload.get("error")
                if isinstance(candidate, str) and candidate.replace("_", "").isalnum() and len(candidate) <= 64:
                    gateway_code = candidate
                # Cloudflare-generated errors use the standard {success, errors, messages}
                # envelope rather than the DW Worker's {error, request_id} response.
                errors = error_payload.get("errors")
                if gateway_code == "unavailable" and isinstance(errors, list) and errors:
                    first_error = errors[0]
                    if isinstance(first_error, dict):
                        numeric_code = first_error.get("code")
                        if isinstance(numeric_code, int) and not isinstance(numeric_code, bool) and 0 <= numeric_code <= 999999:
                            upstream_code = str(numeric_code)
                            gateway_code = f"cloudflare_error_{numeric_code}"
                    if gateway_code == "unavailable" and error_payload.get("success") is False:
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
            f"server={server}; request_id={request_id}."
        ) from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise RuntimeError(f"DW gateway request failed ({type(exc).__name__}).") from None

def main() -> int:
    base = os.environ.get("DW_TERMINAL_GATEWAY_URL", "").strip()
    installation = os.environ.get("DW_TERMINAL_INSTALLATION_ID", "").strip()
    token = os.environ.get("DW_TERMINAL_INSTALLATION_TOKEN", "")
    if not base.startswith("https://") or not installation or len(token.encode()) < 32:
        raise SystemExit("DW Terminal gateway configuration is incomplete.")
    batch = _request(base, installation, token, "POST", "/v1/terminal/runner/claim", {"limit": 10})
    messages = batch.get("messages", [])
    if not isinstance(messages, list) or len(messages) > 10: raise SystemExit("Invalid queue batch.")
    temp = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "dw-terminal"
    temp.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(temp, 0o700)
    # Never point the hosted responder at the checked-out DW engine repository.
    # Its runtime context is an isolated, ephemeral directory under RUNNER_TEMP.
    root = Path(os.environ.get("DW_TERMINAL_RUNTIME_ROOT", temp / "runtime-context")).resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    runtime = Runtime(RuntimeConfig(root, temp / "dw-terminal-runtime.sqlite3"))
    responder = TerminalResponder(TerminalMailbox(temp / "dw-terminal-mailbox.sqlite3"), runtime)
    for item in messages:
        if not isinstance(item, dict) or not isinstance(item.get("id"), int): continue
        message = item.get("text")
        try:
            reply = responder.handle(message) if isinstance(message, str) and len(message) <= 4000 else "DW menolak pesan dengan format tidak valid."
        except Exception:
            reply = "DW menerima pesan, tetapi pemrosesan internal gagal. Tidak ada tugas yang dijalankan."
        _request(base, installation, token, "POST", "/v1/terminal/runner/reply", {"message_id": item["id"], "text": reply[:4000]})
    print(f"DW Terminal runner completed; processed={len(messages)}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
