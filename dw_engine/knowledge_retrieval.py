"""Read-only retrieval of owner-approved technical knowledge for coding prompts."""
from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path

from .domain_knowledge import expand_knowledge_query, retrieve_domain_knowledge

_STOPWORDS = {
    "apa", "yang", "dan", "atau", "dari", "untuk", "dengan", "bagaimana",
    "kenapa", "kapan", "dimana", "adalah", "the", "what", "how", "why",
    "when", "where", "and", "or", "to", "of", "is", "are", "do", "does",
    "can", "please", "implement", "write", "create", "fix", "buat", "buatkan",
    "tolong", "tambahkan", "perbaiki", "ubah",
}

def retrieve_technical_knowledge(task: str, *, db_path: Path | None = None,
                                 limit: int = 5, max_chars: int = 5000) -> str:
    """Return bounded, relevance-ranked knowledge; missing/unavailable DB is non-fatal."""
    if not isinstance(task, str) or not task.strip():
        return ""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 10:
        raise ValueError("limit must be between 1 and 10")
    if isinstance(max_chars, bool) or not isinstance(max_chars, int) or not 500 <= max_chars <= 12000:
        raise ValueError("max_chars must be between 500 and 12000")
    built_in = retrieve_domain_knowledge(task, max_chars=min(max_chars, 8000))
    path = Path(db_path or os.getenv("DW_KNOWLEDGE_DB", str(Path.home() / ".dw" / "knowledge.sqlite3"))).expanduser()
    if path.is_symlink() or not path.is_file():
        return built_in
    try:
        if path.stat().st_mode & 0o077:
            return built_in
        expanded_query = expand_knowledge_query(task)
        raw_tokens = [
            token for token in re.findall(r"[\w-]{2,}", expanded_query)
            if (len(token) >= 3 or token in {"ai", "dw", "api", "db"})
            and token not in _STOPWORDS
        ]
        aliases = {
            "c++": "cpp", "cpp": "cpp", "js": "javascript", "javascript": "javascript",
            "ts": "typescript", "typescript": "typescript", "py": "python", "python": "python",
            "golang": "go",
        }
        expanded = list(raw_tokens)
        lowered = task.lower()
        expanded.extend(value for alias, value in aliases.items() if alias in lowered)
        tokens = list(dict.fromkeys(expanded))[:32]
        if not tokens:
            return built_in
        uri = path.resolve().as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=2) as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(knowledge_items)")}
            required = {"id", "category", "content", "tags_json", "provenance", "created_at", "expires_at"}
            if not required.issubset(columns):
                return built_in
            clauses = " OR ".join("instr(lower(content || ' ' || category || ' ' || tags_json || ' ' || provenance), ?) > 0" for _ in tokens)
            score = " + ".join("CASE WHEN instr(lower(content || ' ' || category || ' ' || tags_json || ' ' || provenance), ?) > 0 THEN 1 ELSE 0 END" for _ in tokens)
            rows = db.execute(
                "SELECT category, content, provenance, (" + score + ") AS relevance "
                "FROM knowledge_items WHERE (expires_at IS NULL OR expires_at > ?) AND (" + clauses + ") "
                "ORDER BY relevance DESC, created_at DESC LIMIT ?",
                [*list(tokens), __import__("time").time(), *tokens, limit],
            ).fetchall()
    except (OSError, sqlite3.Error, ValueError):
        return built_in
    blocks = []
    used = 0
    for category, content, provenance, relevance in rows:
        if not isinstance(content, str) or not content.strip():
            continue
        block = f"\n[{category}; relevance={relevance}; source={provenance}]\n{content.strip()}\n"
        if used + len(block) > max_chars:
            continue
        blocks.append(block)
        used += len(block)
    local_knowledge = "".join(blocks)
    return (built_in + local_knowledge)[:max_chars]

