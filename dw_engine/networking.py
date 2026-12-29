"""Owner-authenticated, bounded public research through DW's gateway only."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
import uuid
from urllib.parse import urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.error import HTTPError, URLError


class NetworkingUnavailable(RuntimeError):
    """The configured DW research gateway cannot be used safely."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def networking_status(env=None) -> dict:
    env = os.environ if env is None else env
    base = str(env.get("DW_TERMINAL_GATEWAY_URL", "")).strip()
    installation = str(env.get("DW_TERMINAL_INSTALLATION_ID", "")).strip()
    token = str(env.get("DW_TERMINAL_INSTALLATION_TOKEN", ""))
    parsed = urlparse(base)
    configured = (
        parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username
        and not parsed.password and not parsed.query and not parsed.fragment
        and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,96}", installation))
        and len(token.encode("utf-8")) >= 32
    )
    return {
        "research_available": bool(configured),\n        "configured": bool(configured),\n        "process_health": "not_probed",
        "backend": "dw_memory_gateway" if configured else "unavailable",
        "external_fallback": False,
        "detail": "Authenticated public research gateway configured." if configured
                  else "DW research gateway credentials are not configured.",
    }


def _signed_request(method: str, path: str, payload: dict | None = None, env=None) -> dict:
    env = os.environ if env is None else env
    if not networking_status(env)["research_available"]:
        raise NetworkingUnavailable("DW gateway is not configured.")
    base = str(env["DW_TERMINAL_GATEWAY_URL"]).strip().rstrip("/")
    installation = str(env["DW_TERMINAL_INSTALLATION_ID"]).strip()
    token = str(env["DW_TERMINAL_INSTALLATION_TOKEN"])
    body = b"" if payload is None else json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    timestamp, nonce, key_id = str(int(time.time())), str(uuid.uuid4()), "installation-v1"
    digest = hashlib.sha256(body).hexdigest()
    canonical = "\\n".join((method, path, timestamp, nonce, digest, installation, key_id))
    signature = hmac.new(token.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
    headers = {
        "Authorization": "Bearer " + token, "Accept": "application/json",
        "User-Agent": "DW-Terminal-Research/1.0",
        "X-DW-Installation-ID": installation, "X-DW-Gateway-Timestamp": timestamp,
        "X-DW-Gateway-Nonce": nonce, "X-DW-Body-SHA256": digest,
        "X-DW-Gateway-Key-ID": key_id, "X-DW-Gateway-Signature": signature,
    }
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = Request(base + path, data=body if payload is not None else None, method=method, headers=headers)
    try:
        with build_opener(_NoRedirect()).open(request, timeout=10) as response:
            raw = response.read(128_001)
            if len(raw) > 128_000:
                raise NetworkingUnavailable("DW gateway response exceeded its size limit.")
    except HTTPError as exc:
        raise NetworkingUnavailable(f"DW gateway returned HTTP {exc.code}.") from None
    except (URLError, TimeoutError, OSError) as exc:
        raise NetworkingUnavailable(f"DW gateway unavailable ({type(exc).__name__}).") from None
    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise NetworkingUnavailable("DW gateway returned invalid JSON.") from None
    if not isinstance(result, dict):
        raise NetworkingUnavailable("DW gateway returned an invalid response.")
    return result


def record_conversation_feedback(message_id: int, rating: str, response_sha256: str, response_chars: int, env=None) -> dict:
    if isinstance(message_id, bool) or not isinstance(message_id, int) or message_id < 1:
        raise ValueError("Feedback message id is invalid.")
    if rating not in {"helpful", "too_long", "unclear", "incorrect", "irrelevant"}:
        raise ValueError("Feedback rating is invalid.")
    if not re.fullmatch(r"[a-f0-9]{64}", response_sha256):
        raise ValueError("Feedback response digest is invalid.")
    if isinstance(response_chars, bool) or not isinstance(response_chars, int) or not 1 <= response_chars <= 4000:
        raise ValueError("Feedback response length is invalid.")
    result = _signed_request("POST", "/v1/terminal/feedback", {
        "message_id": message_id, "rating": rating,
        "response_sha256": response_sha256, "response_chars": response_chars,
    }, env=env)
    if result.get("recorded") is not True:
        raise NetworkingUnavailable("DW gateway did not confirm feedback persistence.")
    return result


def conversation_feedback_context(env=None) -> str:
    try:
        result = _signed_request("GET", "/v1/terminal/feedback/summary", env=env)
    except NetworkingUnavailable:
        return ""
    ratings = result.get("ratings")
    if not isinstance(ratings, dict):
        return ""
    allowed = ("helpful", "too_long", "unclear", "incorrect", "irrelevant")
    counts = {key: max(0, min(1000, int(ratings.get(key, 0)))) for key in allowed
              if isinstance(ratings.get(key, 0), int) and not isinstance(ratings.get(key, 0), bool)}
    if not counts or not any(counts.values()):
        return ""
    guidance = {
        "too_long": "utamakan jawaban lebih singkat",
        "unclear": "gunakan penjelasan lebih jelas",
        "incorrect": "verifikasi fakta dan nyatakan ketidakpastian",
        "irrelevant": "tetap fokus pada pertanyaan",
    }
    hints = [guidance[key] for key in guidance if counts.get(key, 0)]
    return "Feedback 30 hari: " + ", ".join(f"{key}={counts.get(key, 0)}" for key in allowed) + ". " + "; ".join(hints)


def search_public_information(query: str, *, limit: int = 3, env=None) -> dict:
    env = os.environ if env is None else env
    if not isinstance(query, str) or not 3 <= len(query.strip()) <= 160:
        raise ValueError("Research query must contain 3..160 characters.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 3:
        raise ValueError("Research limit must be between 1 and 3.")
    status = networking_status(env)
    if not status["research_available"]:
        raise NetworkingUnavailable(status["detail"])
    base = str(env["DW_TERMINAL_GATEWAY_URL"]).strip().rstrip("/")
    installation = str(env["DW_TERMINAL_INSTALLATION_ID"]).strip()
    token = str(env["DW_TERMINAL_INSTALLATION_TOKEN"])
    path = "/v1/research/search?" + urlencode({"q": query.strip(), "limit": str(limit)})
    timestamp, nonce, key_id = str(int(time.time())), str(uuid.uuid4()), "installation-v1"
    digest = hashlib.sha256(b"").hexdigest()
    canonical = "\n".join(("GET", path, timestamp, nonce, digest, installation, key_id))
    signature = hmac.new(token.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
    request = Request(base + path, method="GET", headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/json",
        "User-Agent": "DW-Terminal-Research/1.0",
        "X-DW-Installation-ID": installation,
        "X-DW-Gateway-Timestamp": timestamp,
        "X-DW-Gateway-Nonce": nonce,
        "X-DW-Body-SHA256": digest,
        "X-DW-Gateway-Key-ID": key_id,
        "X-DW-Gateway-Signature": signature,
    })
    try:
        with build_opener(_NoRedirect()).open(request, timeout=10) as response:
            raw = response.read(128_001)
            if len(raw) > 128_000:
                raise NetworkingUnavailable("Research response exceeded its size limit.")
    except HTTPError as exc:
        raise NetworkingUnavailable(f"Research gateway returned HTTP {exc.code}.") from None
    except (URLError, TimeoutError, OSError) as exc:
        raise NetworkingUnavailable(f"Research gateway unavailable ({type(exc).__name__}).") from None
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise NetworkingUnavailable("Research gateway returned invalid JSON.") from None
    rows = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or len(rows) > limit:
        raise NetworkingUnavailable("Research gateway returned an invalid result set.")
    results = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = row.get("title")
        extract = row.get("extract")
        url = row.get("url")
        if not isinstance(title, str) or not isinstance(extract, str) or not isinstance(url, str):
            continue
        if not url.startswith("https://en.wikipedia.org/"):
            continue
        results.append({"title": title[:200], "extract": extract[:1200], "url": url, "source": "Wikipedia"})
    return {"query": query.strip(), "source": payload.get("source", "public_research"), "results": results}
