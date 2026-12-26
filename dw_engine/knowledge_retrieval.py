"""Read-only retrieval of owner-approved technical knowledge for coding prompts."""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import time
from pathlib import Path

from .domain_knowledge import expand_knowledge_query, retrieve_domain_knowledge

_STOPWORDS = {
    "apa", "yang", "dan", "atau", "dari", "untuk", "dengan", "bagaimana",
    "kenapa", "kapan", "dimana", "adalah", "the", "what", "how", "why",
    "when", "where", "and", "or", "to", "of", "is", "are", "do", "does",
    "can", "please", "implement", "write", "create", "fix", "buat", "buatkan",
    "tolong", "tambahkan", "perbaiki", "ubah",
}


def retrieve_technical_knowledge(
    task: str,
    *,
    db_path: Path | None = None,
    limit: int = 5,
    max_chars: int = 5000,
) -> str:
    """Return bounded, relevance-ranked curated and private local knowledge."""
    if not isinstance(task, str) or not task.strip():
        return ""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 10:
        raise ValueError("limit must be between 1 and 10")
    if isinstance(max_chars, bool) or not isinstance(max_chars, int) or not 500 <= max_chars <= 12000:
        raise ValueError("max_chars must be between 500 and 12000")

    def built_in(budget: int = max_chars) -> str:
        return retrieve_domain_knowledge(task, max_chars=min(budget, 8000))

    path = Path(
        db_path
        or os.getenv("DW_KNOWLEDGE_DB", str(Path.home() / ".dw" / "knowledge.sqlite3"))
    ).expanduser()
    if path.is_symlink() or not path.is_file() or path.parent.is_symlink():
        return built_in()
    try:
        if path.stat().st_mode & 0o077 or path.parent.stat().st_mode & 0o077:
            return built_in()

        expanded_query = expand_knowledge_query(task)
        raw_tokens = [
            token for token in re.findall(r"[\w-]{2,}", expanded_query)
            if (len(token) >= 3 or token in {"ai", "dw", "api", "db"})
            and token not in _STOPWORDS
        ]
        language_aliases = {
            "c++": "cpp", "cpp": "cpp", "js": "javascript", "javascript": "javascript",
            "ts": "typescript", "typescript": "typescript", "py": "python", "python": "python",
            "golang": "go",
        }
        tokens = list(dict.fromkeys(raw_tokens))
        lowered = task.lower()
        tokens.extend(value for alias, value in language_aliases.items() if alias in lowered)
        tokens = list(dict.fromkeys(tokens))[:64]
        if not tokens:
            return built_in()

        uri = path.resolve().as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=2) as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(knowledge_items)")}
            required = {
                "id", "category", "content", "tags_json", "provenance",
                "content_sha256", "created_at", "expires_at",
            }
            if not required.issubset(columns):
                return built_in()
            # Older private stores are still readable before KnowledgeStore has
            # opened and migrated them. Preserve item-level attribution using
            # explicit legacy defaults instead of dropping to curated-only text.
            source_id_expr = "source_id" if "source_id" in columns else "'legacy:' || substr(content_sha256,1,16)"
            source_version_expr = "source_version" if "source_version" in columns else "'legacy'"
            confidence_expr = "confidence" if "confidence" in columns else "0.5"
            searchable = "lower(content || ' ' || category || ' ' || tags_json || ' ' || provenance)"
            clauses = " OR ".join(f"instr({searchable}, ?) > 0" for _ in tokens)
            score = " + ".join(
                f"CASE WHEN instr({searchable}, ?) > 0 THEN 1 ELSE 0 END"
                for _ in tokens
            )
            rows = db.execute(
                "SELECT category, content, provenance, " + source_id_expr + ", " + source_version_expr + ", " + confidence_expr + ", content_sha256, (" + score + ") AS relevance "
                "FROM knowledge_items WHERE (expires_at IS NULL OR expires_at > ?) "
                "AND (" + clauses + ") "
                "ORDER BY relevance DESC, created_at DESC LIMIT ?",
                [*tokens, time.time(), *tokens, limit],
            ).fetchall()
    except (OSError, sqlite3.Error, ValueError):
        return built_in()

    usable_rows = [
        row for row in rows
        if isinstance(row[1], str) and row[1].strip()
        and isinstance(row[6], str)
        and hashlib.sha256(row[1].encode("utf-8")).hexdigest() == row[6]
    ]
    if not usable_rows:
        return built_in()

    # Reserve space for local notes so a long curated domain pack cannot starve
    # owner knowledge. When no private store/result exists, the full built-in
    # budget remains available.
    local_budget = min(2500, max_chars // 2) if max_chars >= 1000 else 0
    if local_budget <= 0:
        return built_in()

    built_in_context = built_in(max_chars - local_budget)
    blocks = []
    used = 0
    for category, content, provenance, source_id, source_version, confidence, content_sha256, relevance in usable_rows:
        block = (
            f"\n[OWNER KNOWLEDGE: {category}; relevance={relevance}; source={source_id}; version={source_version}; confidence={confidence:.3f}; provenance={provenance}]\n"
            f"{content.strip()}\n"
        )
        remaining = local_budget - used
        if remaining <= 0:
            break
        blocks.append(block[:remaining])
        used += min(len(block), remaining)

    local_context = "".join(blocks)
    return (built_in_context + local_context)[:max_chars]
