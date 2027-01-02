"""Strict unauthenticated GitHub public read adapter (GET only)."""
from __future__ import annotations

import base64
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _github_json(endpoint: str, *, stage: str) -> dict:
    request = Request(endpoint, method="GET", headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "DW-Terminal-Public-Reader/1.1",
    })
    try:
        with build_opener(_NoRedirect()).open(request, timeout=8) as response:
            raw = response.read(65537)
            if len(raw) > 65536:
                raise RuntimeError("GitHub response melebihi batas 64 KiB.")
    except HTTPError as exc:
        # GitHub uses 404 for both missing and inaccessible resources. Keep the
        # endpoint stage and GitHub's short public error message for diagnosis.
        detail = ""
        try:
            body = exc.read(4096).decode("utf-8", errors="replace")
            payload = json.loads(body)
            message = payload.get("message") if isinstance(payload, dict) else None
            if isinstance(message, str):
                safe_message = re.sub(r"[\\r\\n\\t]+", " ", message).strip()[:180]
                if safe_message:
                    detail = " (" + safe_message + ")"
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            pass
        raise RuntimeError(
            f"GitHub {stage} mengembalikan HTTP {exc.code}{detail}."
        ) from None
    except (URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"GitHub {stage} tidak dapat dijangkau ({type(exc).__name__}).") from None
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError(f"Respons GitHub {stage} bukan JSON UTF-8 yang valid.") from None
    if not isinstance(payload, dict):
        raise RuntimeError(f"Respons GitHub {stage} memiliki format tidak valid.")
    return payload


def read_public_github(repository: str, *, path: str | None = None, ref: str = "HEAD") -> dict:
    if not isinstance(repository, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}", repository):
        raise ValueError("Repository harus menggunakan format owner/repo.")
    if not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z0-9._/-]{1,120}", ref) or ".." in ref.split("/"):
        raise ValueError("Git ref tidak valid.")
    if path is not None:
        if (not isinstance(path, str) or not 1 <= len(path) <= 240
                or path.startswith("/") or "\\" in path
                or any(part in {"", ".", ".."} for part in path.split("/"))):
            raise ValueError("Path file tidak valid.")

    effective_ref = ref
    if path is not None and ref == "HEAD":
        metadata = _github_json(
            "https://api.github.com/repos/" + repository,
            stage="repository metadata",
        )
        if metadata.get("private") is not False:
            raise RuntimeError("Hanya repository publik yang dapat dibaca.")
        effective_ref = metadata.get("default_branch")
        if not isinstance(effective_ref, str) or not re.fullmatch(r"[A-Za-z0-9._/-]{1,120}", effective_ref):
            raise RuntimeError("Default branch repository tidak valid.")
        endpoint = (
            "https://api.github.com/repos/" + repository + "/contents/"
            + quote(path, safe="/") + "?ref=" + quote(effective_ref, safe="")
        )
    elif path is not None:
        # An explicit branch/tag/commit still needs the contents endpoint.
        endpoint = (
            "https://api.github.com/repos/" + repository + "/contents/"
            + quote(path, safe="/") + "?ref=" + quote(effective_ref, safe="")
        )
    else:
        endpoint = "https://api.github.com/repos/" + repository

    payload = _github_json(
        endpoint,
        stage="file contents" if path is not None else "repository metadata",
    )
    if path is None:
        if payload.get("private") is not False:
            raise RuntimeError("Hanya repository publik yang dapat dibaca.")
        return {
            "kind": "repository", "full_name": str(payload.get("full_name", repository))[:140],
            "default_branch": str(payload.get("default_branch", "unknown"))[:120],
            "description": str(payload.get("description") or "")[:300],
            "url": "https://github.com/" + repository,
        }
    if payload.get("type") != "file" or payload.get("encoding") != "base64":
        raise RuntimeError("Path tidak menunjuk ke file publik yang didukung.")
    encoded = payload.get("content")
    if not isinstance(encoded, str) or len(encoded) > 90000:
        raise RuntimeError("Konten file tidak valid atau terlalu besar.")
    try:
        content = base64.b64decode(encoded, validate=False).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        raise RuntimeError("File bukan teks UTF-8 yang didukung.")
    return {
        "kind": "file", "full_name": repository, "path": path, "ref": effective_ref,
        "url": "https://github.com/" + repository + "/blob/" + quote(effective_ref, safe="") + "/" + quote(path, safe="/"),
        "content": content[:2800],
    }
