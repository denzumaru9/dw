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
        "research_available": bool(configured),
        "backend": "dw_memory_gateway" if configured else "unavailable",
        "external_fallback": False,
        "detail": "Authenticated public research gateway configured." if configured
                  else "DW research gateway credentials are not configured.",
    }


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
