#!/usr/bin/env python3
"""One-request live acceptance test for the deployed DW Workers AI endpoint.

Credentials are read only from the existing GitHub Actions secrets. They are
never printed, persisted, or included in exception output.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sys
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

PATH = "/v1/terminal/inference"
KEY_ID = "installation-v1"
EXPECTED_MODEL = "@cf/zai-org/glm-4.7-flash"


def fail(message: str, code: int = 1) -> int:
    print(f"DW Workers AI acceptance: FAIL ({message})")
    return code


def main() -> int:
    base = os.environ.get("DW_ACCEPTANCE_GATEWAY_URL", "").strip().rstrip("/")
    installation_id = os.environ.get("DW_ACCEPTANCE_INSTALLATION_ID", "").strip()
    token = os.environ.get("DW_ACCEPTANCE_INSTALLATION_TOKEN", "")

    try:
        parsed = urlsplit(base)
    except ValueError:
        return fail("invalid_gateway_url")
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("", "/")
    ):
        return fail("invalid_gateway_url")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", installation_id):
        return fail("invalid_installation_id")
    if not re.fullmatch(r"[A-Za-z0-9._~+/=-]{32,4096}", token):
        return fail("missing_or_invalid_existing_secret")

    payload = {
        "prompt": "Jawab singkat dalam bahasa Indonesia: apakah inferensi DW Workers AI berhasil? Sebutkan bahwa ini uji koneksi.",
        "max_tokens": 96,
        "temperature": 0.0,
    }
    body = json.dumps(
        payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode("utf-8")
    timestamp = str(int(time.time()))
    nonce = str(uuid.uuid4())
    digest = hashlib.sha256(body).hexdigest()
    canonical = "\n".join(
        ("POST", PATH, timestamp, nonce, digest, installation_id, KEY_ID)
    )
    signature = hmac.new(
        token.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    request = Request(
        base + PATH,
        data=body,
        method="POST",
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "DW-Workers-AI-Acceptance/1.0",
            "X-DW-Installation-Id": installation_id,
            "X-DW-Gateway-Timestamp": timestamp,
            "X-DW-Gateway-Nonce": nonce,
            "X-DW-Body-Sha256": digest,
            "X-DW-Gateway-Key-Id": KEY_ID,
            "X-DW-Gateway-Signature": signature,
        },
    )

    try:
        with urlopen(request, timeout=45) as response:
            raw = response.read(65537)
            status = response.status
            content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
    except HTTPError as exc:
        safe_code = "unknown"
        try:
            error_payload = json.loads(exc.read(4096).decode("utf-8"))
            candidate = error_payload.get("error") if isinstance(error_payload, dict) else None
            if isinstance(candidate, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", candidate):
                safe_code = candidate
        except (OSError, UnicodeDecodeError, ValueError):
            pass
        return fail(f"http_{exc.code}:{safe_code}")
    except (URLError, TimeoutError, OSError):
        return fail("network_or_timeout")

    if status != 200:
        return fail(f"http_{status}")
    if content_type != "application/json" or len(raw) > 65536:
        return fail("invalid_response_type_or_size")
    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return fail("invalid_json")
    if not isinstance(result, dict):
        return fail("invalid_response_shape")
    model = result.get("model")
    answer = result.get("text")
    if model != EXPECTED_MODEL:
        return fail("unexpected_model")
    if not isinstance(answer, str) or not answer.strip():
        return fail("empty_inference_response")

    print("DW Workers AI acceptance: PASS")
    print(f"endpoint={PATH}")
    print(f"model={model}")
    print("http_status=200")
    print(f"answer={answer.strip()[:1000]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
