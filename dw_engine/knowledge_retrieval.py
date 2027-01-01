"""Read-only retrieval of owner-approved technical knowledge for coding prompts."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time
from pathlib import Path

from .domain_knowledge import expand_knowledge_query, retrieve_domain_knowledge
from .knowledge_paths import checked_knowledge_path

_STOPWORDS = {
    "apa", "yang", "dan", "atau", "dari", "untuk", "dengan", "bagaimana",
    "kenapa", "kapan", "dimana", "adalah", "the", "what", "how", "why",
    "when", "where", "and", "or", "to", "of", "is", "are", "do", "does",
    "can", "please", "implement", "write", "create", "fix", "buat", "buatkan",
    "tolong", "tambahkan", "perbaiki", "ubah",
}



_MEMORY_SYNONYMS = {
    "waktu": {"durasi", "lama", "time", "duration"},
    "durasi": {"waktu", "lama", "time", "duration"},
    "lama": {"waktu", "durasi", "long", "duration"},
    "time": {"waktu", "durasi", "lama", "duration"},
    "duration": {"waktu", "durasi", "lama", "time"},
    "proses": {"alur", "workflow", "process", "flow"},
    "alur": {"proses", "workflow", "process", "flow"},
    "workflow": {"proses", "alur", "process", "flow"},
    "jawaban": {"respons", "response", "reply", "answer", "balasan"},
    "respons": {"jawaban", "response", "reply", "answer", "balasan"},
    "response": {"jawaban", "respons", "reply", "answer", "balasan"},
    "balasan": {"jawaban", "respons", "response", "reply", "answer"},
    "reply": {"jawaban", "respons", "response", "answer"},
    "answer": {"jawaban", "respons", "response", "reply"},
    "memori": {"memory", "riwayat", "history", "recall"},
    "memory": {"memori", "riwayat", "history", "recall"},
    "riwayat": {"memori", "memory", "history", "recall"},
    "history": {"memori", "memory", "riwayat", "recall"},
    "proyek": {"project", "repo", "repository"},
    "project": {"proyek", "repo", "repository"},
    "fungsi": {"kegunaan", "tujuan", "function", "purpose"},
    "kegunaan": {"fungsi", "tujuan", "function", "purpose"},
    "tujuan": {"fungsi", "kegunaan", "purpose", "function"},
    "function": {"fungsi", "kegunaan", "tujuan", "purpose"},
    "model": {"llm", "inference", "model"},
    "inference": {"model", "llm", "pemrosesan"},
    "pemrosesan": {"inference", "proses", "processing"},
}


def _memory_tokens(value: str) -> set[str]:
    return {
        token for token in re.findall(r"[a-z0-9_]{2,}", value.casefold())
        if token not in _STOPWORDS
    }


def _expand_memory_tokens(tokens: set[str]) -> set[str]:
    expanded = set(tokens)
    for token in tokens:
        expanded.update(_MEMORY_SYNONYMS.get(token, ()))
    return expanded


def _character_ngrams(value: str) -> dict[str, int]:
    compact = " ".join(sorted(_memory_tokens(value)))
    padded = f"  {compact}  "
    counts: dict[str, int] = {}
    for size in (2, 3, 4):
        for index in range(max(0, len(padded) - size + 1)):
            gram = padded[index:index + size]
            counts[gram] = counts.get(gram, 0) + 1
    return counts


def hybrid_relevance_score(query: str, candidate: str) -> dict[str, float]:
    """Offline hybrid lexical/concept/character similarity; no model or network call.

    The semantic component is a deterministic subword similarity proxy, not a
    neural embedding or calibrated probability.
    """
    if not isinstance(query, str) or not isinstance(candidate, str):
        return {"score": 0.0, "lexical": 0.0, "semantic": 0.0, "phrase": 0.0}
    query_tokens = _memory_tokens(query)
    candidate_tokens = _memory_tokens(candidate)
    if not query_tokens or not candidate_tokens:
        return {"score": 0.0, "lexical": 0.0, "semantic": 0.0, "phrase": 0.0}
    expanded_query = _expand_memory_tokens(query_tokens)
    expanded_candidate = _expand_memory_tokens(candidate_tokens)
    lexical = len(expanded_query & expanded_candidate) / max(1, min(len(expanded_query), 8))
    lexical = min(1.0, lexical)

    left = _character_ngrams(query)
    right = _character_ngrams(candidate)
    common = set(left) & set(right)
    dot = sum(left[key] * right[key] for key in common)
    left_norm = sum(value * value for value in left.values()) ** 0.5
    right_norm = sum(value * value for value in right.values()) ** 0.5
    semantic = dot / (left_norm * right_norm) if left_norm and right_norm else 0.0

    normalized_query = " ".join(query.casefold().split())
    normalized_candidate = " ".join(candidate.casefold().split())
    phrase = 1.0 if (
        len(normalized_query) >= 8 and normalized_query in normalized_candidate
    ) else 0.0
    score = min(1.0, 0.58 * lexical + 0.32 * semantic + 0.10 * phrase)
    return {
        "score": round(score, 6),
        "lexical": round(lexical, 6),
        "semantic": round(semantic, 6),
        "phrase": phrase,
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

    try:
        path = checked_knowledge_path(Path(
            db_path
            or os.getenv("DW_KNOWLEDGE_DB", str(Path.home() / ".dw" / "knowledge.sqlite3"))
        ))
    except (OSError, ValueError):
        return built_in()
    owner_scope = os.getenv("DW_KNOWLEDGE_OWNER_SCOPE", "local-owner")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", owner_scope):
        return built_in()
    if not path.is_file():
        return built_in()
    from .knowledge_crypto import KnowledgeCipher, KnowledgeCipherError

    try:
        # Recheck immediately before opening; every ancestor must remain a
        # real directory/file component rather than a symlink.
        path = checked_knowledge_path(path)
        if path.stat().st_mode & 0o077 or path.parent.stat().st_mode & 0o077:
            return built_in()

        # Private knowledge is encrypted at rest. Without the configured key,
        # retrieval must not inspect plaintext legacy rows or treat ciphertext
        # as searchable text.
        cipher = KnowledgeCipher.from_config()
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

        uri = path.as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=2) as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(knowledge_items)")}
            required = {
                "id", "content", "content_sha256", "created_at", "expires_at",
                "owner_scope", "owner_consented", "metadata_enc",
            }
            if not required.issubset(columns):
                return built_in()
            rows = db.execute(
                "SELECT id, content, metadata_enc, content_sha256, created_at FROM knowledge_items "
                "WHERE owner_scope=? AND owner_consented=1 "
                "AND (expires_at IS NULL OR expires_at > ?) "
                "ORDER BY created_at DESC LIMIT ?",
                [owner_scope, time.time(), 5000],
            ).fetchall()
    except (OSError, sqlite3.Error, ValueError):
        return built_in()

    # Search only authenticated plaintext in memory. SQLite never performs
    # token matching against ciphertext, and invalid rows are excluded.
    usable_rows = []
    for row in rows:
        item_id, stored_content, stored_metadata, digest, created_at = row
        try:
            content = cipher.decrypt(item_id, stored_content)
            metadata = json.loads(cipher.decrypt_metadata(item_id, stored_metadata))
        except (KnowledgeCipherError, TypeError, ValueError):
            continue
        if not isinstance(digest, str) or hashlib.sha256(content.encode("utf-8")).hexdigest() != digest:
            continue
        if not isinstance(metadata, dict) or set(metadata) != {
            "category", "tags", "provenance", "source_id", "source_version", "confidence"
        }:
            continue
        category = metadata["category"]
        tags = metadata["tags"]
        provenance = metadata["provenance"]
        source_id = metadata["source_id"]
        source_version = metadata["source_version"]
        confidence = metadata["confidence"]
        if not isinstance(tags, list) or any(not isinstance(tag, str) for tag in tags):
            continue
        if not all(isinstance(value, str) for value in (category, provenance, source_id, source_version)):
            continue
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0.0 <= confidence <= 1.0:
            continue
        if isinstance(created_at, bool) or not isinstance(created_at, (int, float)):
            continue
        haystack = " ".join((content, category, " ".join(tags), provenance))
        relevance = hybrid_relevance_score(expanded_query, haystack)["score"]
        if relevance >= 0.12:
            usable_rows.append((
                relevance, created_at, category, content, provenance,
                source_id, source_version, confidence, digest,
            ))
    usable_rows.sort(key=lambda item: (-item[0], -item[1]))

    # Surface conflicting revisions for the same declared source identity.
    # Different source IDs are not guessed to be the same underlying source.
    source_digests: dict[str, set[str]] = {}
    source_versions: dict[str, set[str]] = {}
    for item in usable_rows:
        source_id, source_version, digest = item[5], item[6], item[8]
        source_digests.setdefault(source_id, set()).add(digest)
        source_versions.setdefault(source_id, set()).add(source_version)
    conflicting_sources = {
        source_id: sorted(source_versions[source_id])
        for source_id, digests in source_digests.items()
        if len(digests) > 1
    }

    # Identical content can arrive through repeated imports or multiple source
    # records. Keep the best-ranked/newest instance without hiding version
    # conflicts whose content digests differ.
    deduplicated_rows = []
    seen_digests = set()
    for item in usable_rows:
        digest = item[8]
        if digest in seen_digests:
            continue
        seen_digests.add(digest)
        deduplicated_rows.append(item)
    usable_rows = deduplicated_rows[:limit]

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
    for relevance, _created_at, category, content, provenance, source_id, source_version, confidence, content_sha256 in usable_rows:
        conflict_note = ""
        if source_id in conflicting_sources:
            versions = ", ".join(conflicting_sources[source_id])
            conflict_note = (
                f"; POTENTIAL SOURCE CONFLICT: source {source_id} has different content "
                f"across versions [{versions}]; compare evidence before relying on either"
            )
        block = (
            f"\n[OWNER KNOWLEDGE: {category}; relevance={relevance}; source={source_id}; version={source_version}; confidence={confidence:.3f}; provenance={provenance}{conflict_note}]\n"
            f"{content.strip()}\n"
        )
        remaining = local_budget - used
        if remaining <= 0:
            break
        blocks.append(block[:remaining])
        used += min(len(block), remaining)

    local_context = "".join(blocks)
    return (built_in_context + local_context)[:max_chars]
