"""Deterministic, read-only tools exposed in the live DW Terminal runner."""
from __future__ import annotations

import re
import time
from .github_public import read_public_github


_WEB_INTENT = re.compile(
    r"\b(?:web\s*search|search\s+(?:the\s+)?web|"
    r"cari\s+(?:informasi|berita|sumber)\s+.{0,60}\b(?:di\s+internet|di\s+web)|"
    r"cari\s+(?:di\s+internet|di\s+web)|"
    r"telusuri\s+(?:internet|web)|brows(?:e|ing)\s+(?:the\s+)?web|"
    r"latest\s+(?:news|information|updates)|informasi\s+terbaru\s+di\s+internet)\b",
    re.IGNORECASE,
)
_GITHUB_INTENT = re.compile(
    r"\b(?:github|repo(?:sitory)?)\b|^/github-(?:repo|file)\b",
    re.IGNORECASE,
)
_GITHUB_URL_REPO = re.compile(r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100})(?=[/?#\s]|$)", re.IGNORECASE)
_REPO = re.compile(r"(?<![A-Za-z0-9_.-])([A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100})(?![A-Za-z0-9_.-])")


def _search_query(message: str) -> str:
    query = message.strip()
    query = re.sub(r"^\s*(?:tolong\s+)?(?:cari|carikan|telusuri|search|web\s*search|browse)\s*", "", query, flags=re.I)
    query = re.sub(r"\s+(?:di\s+internet|di\s+web|menggunakan\s+web\s*search|gunakan\s+web\s*search|search\s+the\s+web)\s*[.!?]*$", "", query, flags=re.I)
    query = re.sub(r"^informasi\s+terbaru\s+(?:tentang|mengenai)\s+", "", query, flags=re.I)
    query = re.sub(r"^informasi\s+terbaru\s+di\s+internet\s+(?:tentang|mengenai)\s+", "", query, flags=re.I)
    return query.strip(" \t\r\n.,!?")[:160]


def _format_search(result: dict) -> str:
    rows = result.get("results", []) if isinstance(result, dict) else []
    if not rows:
        return "Web search selesai, tetapi tidak menemukan hasil yang dapat diverifikasi. Coba gunakan kata kunci yang lebih spesifik."
    lines = ["Hasil web search (sumber publik):"]
    for index, row in enumerate(rows[:5], 1):
        if not isinstance(row, dict):
            continue
        title = str(row.get("title", "Tanpa judul"))[:180]
        snippet = str(row.get("snippet", row.get("extract", "")))[:700]
        url = str(row.get("url", ""))[:500]
        lines.append(f"{index}. {title}\n{snippet}\nSumber: {url}")
    lines.append("Catatan: tanggal publikasi hanya dicantumkan jika tersedia dari sumber; relevansi dan tanggal perlu diperiksa pada halaman sumber.")
    return "\n\n".join(lines)[:3900]


def execute_terminal_tool(runtime, message: str, *, message_id: int | None = None) -> str | None:
    """Execute an explicitly requested read-only tool; None means normal chat."""
    text = str(message or "").strip()
    if _GITHUB_INTENT.search(text):
        command = re.match(r"^/github-(repo|file)\s+(\S+)(?:\s+(\S+))?\s*$", text, re.I)
        match = _GITHUB_URL_REPO.search(text) or _REPO.search(text)
        if command:
            mode, repository, path = command.group(1).lower(), command.group(2), command.group(3)
        elif match:
            repository = match.group(1)
            if repository.lower().endswith(".git"):
                repository = repository[:-4]
            path_match = re.search(r"\b(?:file|berkas)\s+([A-Za-z0-9_./-]{1,240})", text, re.I)
            path = path_match.group(1) if path_match else None
            mode = "file" if path else "repo"
        else:
            return "Format GitHub: /github-repo owner/repo atau /github-file owner/repo path/to/file."
        from .networking import record_tool_execution_trace
        capability = "github_public_read"
        operation = "read_public_file" if path else "read_public_repository"
        trace = {"capability": capability, "operation": operation, "source": "github_public"}
        if message_id is not None:
            trace["message_id"] = message_id
        started = time.monotonic()
        try:
            record_tool_execution_trace(event="tool_started", **trace)
            brain_result = runtime.brain.invoke(
                "github_public_read", "read_public_file" if path else "read_public_repository",
                repository=repository, **({"path": path} if path else {}),
            )
            if not brain_result.success:
                raise RuntimeError(brain_result.reason or "Brain blocked the GitHub read.")
            result = brain_result.output
            record_tool_execution_trace(event="tool_completed", outcome="success", duration_ms=min(180000, int((time.monotonic() - started) * 1000)), **trace)
        except (ValueError, RuntimeError) as exc:
            try:
                record_tool_execution_trace(event="tool_failed", outcome=type(exc).__name__, duration_ms=min(180000, int((time.monotonic() - started) * 1000)), **trace)
            except Exception:
                pass
            return f"Pembacaan GitHub publik gagal: {str(exc)[:180]}"
        if result["kind"] == "repository":
            return (f"Repository publik: {result['full_name']}\nDefault branch: {result.get('default_branch','unknown')}\n"
                    f"Deskripsi: {result.get('description') or '-'}\nURL: {result['url']}")
        return (f"File GitHub publik: {result['full_name']}/{result['path']}\n"
                f"Ref: {result['ref']}\nURL: {result['url']}\n\n{result['content']}")[:3900]
    if _WEB_INTENT.search(text):
        query = _search_query(text)
        if len(query) < 3:
            return "Permintaan web search belum memiliki kata kunci yang cukup."
        from .networking import NetworkingUnavailable, record_tool_execution_trace
        trace = {"capability": "internet_research", "operation": "search_public_information", "source": "web_search"}
        if message_id is not None:
            trace["message_id"] = message_id
        started = time.monotonic()
        try:
            record_tool_execution_trace(event="tool_started", **trace)
            brain_result = runtime.brain.invoke("internet_research", "search_public_information", query=query, limit=5)
            if not brain_result.success:
                raise NetworkingUnavailable(brain_result.reason or "Brain blocked the research request.")
            result = brain_result.output
            record_tool_execution_trace(event="tool_completed", outcome="success", duration_ms=min(180000, int((time.monotonic() - started) * 1000)), **trace)
            return _format_search(result)
        except (NetworkingUnavailable, OSError, RuntimeError, ValueError) as exc:
            try:
                record_tool_execution_trace(event="tool_failed", outcome=type(exc).__name__, duration_ms=min(180000, int((time.monotonic() - started) * 1000)), **trace)
            except Exception:
                pass
            detail = re.sub(r"\s+", " ", str(exc)).strip()[:160]
            return f"Web search tidak tersedia saat ini ({type(exc).__name__}): {detail or 'tanpa detail gateway'}. Tidak ada jawaban yang diklaim berasal dari internet."
    return None
