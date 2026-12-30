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


def read_public_github(repository: str, *, path: str | None = None, ref: str = "HEAD") -> dict:
    if not isinstance(repository, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}", repository):
        raise ValueError("Repository harus menggunakan format owner/repo.")
    if not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z0-9._/-]{1,120}", ref) or ".." in ref.split("/"):
        raise ValueError("Git ref tidak valid.")
    if path is not None:
        if (not isinstance(path, str) or not 1 <= len(path) <= 240
                or path.startswith("/") or "\\\\" in path
                or any(part in {"", ".", ".."} for part in path.split("/"))):
            raise ValueError("Path file tidak valid.")
        endpoint = "https://api.github.com/repos/" + repository + "/contents/" + quote(path, safe="/") + "?ref=" + quote(ref, safe="")
    else:
        endpoint = "https://api.github.com/repos/" + repository
    request = Request(endpoint, method="GET", headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "DW-Terminal-Public-Reader/1.0",
    })
    try:
        with build_opener(_NoRedirect()).open(request, timeout=8) as response:
            raw = response.read(65537)
            if len(raw) > 65536:
                raise RuntimeError("GitHub response melebihi batas 64 KiB.")
    except HTTPError as exc:
        raise RuntimeError("GitHub mengembalikan HTTP " + str(exc.code) + ".") from None
    except (URLError, TimeoutError, OSError) as exc:
        raise RuntimeError("GitHub tidak dapat dijangkau (" + type(exc).__name__ + ").") from None
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError("Respons GitHub bukan JSON UTF-8 yang valid.") from None
    if path is None:
        if not isinstance(payload, dict) or payload.get("private") is not False:
            raise RuntimeError("Hanya repository publik yang dapat dibaca.")
        return {
            "kind": "repository", "full_name": str(payload.get("full_name", repository))[:140],
            "default_branch": str(payload.get("default_branch", "unknown"))[:120],
            "description": str(payload.get("description") or "")[:300],
            "url": "https://github.com/" + repository,
        }
    if not isinstance(payload, dict) or payload.get("type") != "file" or payload.get("encoding") != "base64":
        raise RuntimeError("Path tidak menunjuk ke file publik yang didukung.")
    encoded = payload.get("content")
    if not isinstance(encoded, str) or len(encoded) > 90000:
        raise RuntimeError("Konten file tidak valid atau terlalu besar.")
    try:
        content = base64.b64decode(encoded, validate=False).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        raise RuntimeError("File bukan teks UTF-8 yang didukung.")
    return {
        "kind": "file", "full_name": repository, "path": path, "ref": ref,
        "url": "https://github.com/" + repository + "/blob/" + quote(ref, safe="") + "/" + quote(path, safe="/"),
        "content": content[:2800],
    }
