"""Consent-gated local knowledge store with provenance and physical deletion.

Knowledge content is stored in a private SQLite database, separate from the
append-only engineering journal. The journal records only metadata and content
digests so deleting a knowledge item does not leave its text in the journal.
This is local-at-rest access control, not encryption; do not store secrets or
highly sensitive personal data until an encrypted storage adapter is approved.
"""
from __future__ import annotations

from contextlib import contextmanager

import hashlib
import json
import os
import re
import sqlite3
import time
import uuid
from pathlib import Path


class KnowledgeError(RuntimeError):
    """Knowledge storage or policy failure."""


_SECRET_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", re.I),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,})\b"),
    re.compile(r"\b(?:password|passwd|api[_-]?key|access[_-]?token)\s*[:=]\s*\S+", re.I),
)


class KnowledgeStore:
    """Bounded local knowledge with explicit consent, provenance and retention."""

    def __init__(self, path: Path, journal, *, max_items: int = 5000):
        self.path = Path(path).expanduser()
        self.journal = journal
        self.max_items = max_items
        if isinstance(max_items, bool) or not isinstance(max_items, int) or not 1 <= max_items <= 50000:
            raise ValueError("Knowledge capacity must be 1..50000 items.")
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.parent.is_symlink() or self.path.is_symlink():
            raise KnowledgeError("Knowledge database path cannot be a symlink.")
        if self.path.parent.stat().st_mode & 0o077:
            raise KnowledgeError("Knowledge database directory must be private (0700 or stricter).")
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS knowledge_items(
                    id TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags_json TEXT NOT NULL,
                    provenance TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_expiry ON knowledge_items(expires_at)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_category ON knowledge_items(category)")

    @contextmanager
    def _connect(self):
        """Yield one transaction-scoped connection and always close it."""
        db = sqlite3.connect(self.path, timeout=20)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA secure_delete=ON")
            os.chmod(self.path, 0o600)
            for suffix in ("-wal", "-shm"):
                sidecar = Path(str(self.path) + suffix)
                if sidecar.exists() and not sidecar.is_symlink():
                    os.chmod(sidecar, 0o600)
            try:
                yield db
            except BaseException:
                db.rollback()
                raise
            else:
                db.commit()
        finally:
            db.close()

    @staticmethod
    def _validate_text(value: str, label: str, maximum: int) -> str:
        if not isinstance(value, str):
            raise ValueError(f"{label} must be text.")
        value = value.strip()
        if not value or len(value) > maximum:
            raise ValueError(f"{label} must contain 1..{maximum} characters.")
        if any(pattern.search(value) for pattern in _SECRET_PATTERNS):
            raise PermissionError("Secret-like content is not eligible for knowledge storage.")
        return value

    def remember(
        self,
        content: str,
        *,
        category: str,
        provenance: str,
        tags: tuple[str, ...] | list[str] = (),
        owner_consented: bool = False,
        retention_days: int = 90,
    ) -> str:
        if owner_consented is not True:
            raise PermissionError("Explicit owner consent is required to store knowledge.")
        content = self._validate_text(content, "Knowledge content", 8000)
        category = self._validate_text(category, "Category", 64)
        provenance = self._validate_text(provenance, "Provenance", 300)
        if isinstance(retention_days, bool) or not isinstance(retention_days, int) or not 1 <= retention_days <= 365:
            raise ValueError("Retention must be between 1 and 365 days.")
        if not isinstance(tags, (tuple, list)) or len(tags) > 20:
            raise ValueError("At most 20 knowledge tags are allowed.")
        clean_tags = sorted({self._validate_text(tag, "Tag", 48).lower() for tag in tags})
        now = time.time()
        expires = now + retention_days * 86400
        item_id = str(uuid.uuid4())
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        self.prune_expired()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            count = db.execute("SELECT COUNT(*) FROM knowledge_items").fetchone()[0]
            if count >= self.max_items:
                raise KnowledgeError("Knowledge capacity reached; delete items before storing more.")
            db.execute(
                "INSERT INTO knowledge_items VALUES(?,?,?,?,?,?,?,?)",
                (item_id, category, content, json.dumps(clean_tags, ensure_ascii=False), provenance, digest, now, expires),
            )
        try:
            # Only metadata and a digest enter the append-only journal, never content.
            self.journal.append("knowledge_item_saved", {
                "item_id": item_id, "category": category, "tags": clean_tags,
                "provenance": provenance, "content_sha256": digest,
                "retention_days": retention_days,
            })
        except Exception:
            with self._connect() as db:
                db.execute("DELETE FROM knowledge_items WHERE id=?", (item_id,))
            with self._connect() as db:
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            raise
        return item_id

    def search(self, query: str, *, category: str | None = None, limit: int = 10) -> list[dict]:
        query = self._validate_text(query, "Search query", 200)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
            raise ValueError("Search limit must be 1..50.")
        now = time.time()
        clauses = ["expires_at IS NULL OR expires_at > ?"]
        params: list[object] = [now]
        if category is not None:
            category = self._validate_text(category, "Category", 64)
            clauses.append("category = ?")
            params.append(category)
        # instr() performs literal substring matching; query text cannot add SQL wildcards.
        tokens = [token for token in re.findall(r"[\w-]{2,}", query.lower())[:8]]
        if not tokens:
            raise ValueError("Search query must contain at least one useful term.")
        for token in tokens:
            clauses.append("instr(lower(content || ' ' || category || ' ' || tags_json || ' ' || provenance), ?) > 0")
            params.append(token)
        params.append(limit)
        with self._connect() as db:
            rows = db.execute(
                "SELECT id,category,content,tags_json,provenance,content_sha256,created_at,expires_at "
                "FROM knowledge_items WHERE " + " AND ".join(f"({clause})" for clause in clauses) +
                " ORDER BY created_at DESC LIMIT ?",
                params,
            ).fetchall()
        return [{
            "id": row[0], "category": row[1], "content": row[2],
            "tags": json.loads(row[3]), "provenance": row[4],
            "content_sha256": row[5], "created_at": row[6], "expires_at": row[7],
        } for row in rows]

    def search_relevant(self, query: str, *, category: str | None = None, limit: int = 10) -> list[dict]:
        """Bounded lexical relevance ranking; all terms are data, never SQL syntax."""
        query = self._validate_text(query, "Search query", 2000)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
            raise ValueError("Relevance limit must be 1..20.")
        stopwords = {
            "apa", "yang", "dan", "atau", "dari", "untuk", "dengan", "bagaimana",
            "kenapa", "kapan", "dimana", "adalah", "the", "what", "how", "why",
            "when", "where", "and", "or", "to", "of", "is", "are", "do", "does",
            "can", "please",
        }
        tokens = list(dict.fromkeys(
            token for token in re.findall(r"[\w-]{2,}", query.lower())
            if (len(token) >= 3 or token in {"ai", "dw", "api", "db", "ui"})
            and token not in stopwords
        ))[:12]
        if not tokens:
            return []
        now = time.time()
        where = ["(expires_at IS NULL OR expires_at > ?)"]
        where_params: list[object] = [now]
        if category is not None:
            category = self._validate_text(category, "Category", 64)
            where.append("category = ?")
            where_params.append(category)
        where.append("(" + " OR ".join("instr(lower(content || ' ' || category || ' ' || tags_json || ' ' || provenance), ?) > 0" for _ in tokens) + ")")
        where_params.extend(tokens)
        score = " + ".join("CASE WHEN instr(lower(content || ' ' || category || ' ' || tags_json || ' ' || provenance), ?) > 0 THEN 1 ELSE 0 END" for _ in tokens)
        # SELECT score placeholders occur before WHERE placeholders in SQL order.
        params: list[object] = list(tokens) + where_params + [limit]
        with self._connect() as db:
            rows = db.execute(
                "SELECT id,category,content,tags_json,provenance,content_sha256,created_at,expires_at,("
                + score + ") AS relevance FROM knowledge_items WHERE "
                + " AND ".join(where) + " ORDER BY relevance DESC,created_at DESC LIMIT ?",
                params,
            ).fetchall()
        return [{
            "id": row[0], "category": row[1], "content": row[2],
            "tags": json.loads(row[3]), "provenance": row[4],
            "content_sha256": row[5], "created_at": row[6], "expires_at": row[7],
            "relevance": row[8],
        } for row in rows]

    def delete(self, item_id: str) -> bool:
        try:
            item_id = str(uuid.UUID(item_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("A valid knowledge item id is required.") from exc
        with self._connect() as db:
            row = db.execute(
                "SELECT content_sha256, category FROM knowledge_items WHERE id=?",
                (item_id,),
            ).fetchone()
        if row is None:
            return False
        self.journal.append("knowledge_item_delete_requested", {
            "item_id": item_id, "content_sha256": row[0], "category": row[1],
        })
        with self._connect() as db:
            db.execute("DELETE FROM knowledge_items WHERE id=?", (item_id,))
        # This truncates the local WAL; it cannot erase external snapshots or flash remanence.
        with self._connect() as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        try:
            self.journal.append("knowledge_item_deleted", {
                "item_id": item_id, "content_sha256": row[0],
            })
        except Exception as exc:
            # Deletion is already committed; be explicit about partial audit
            # failure instead of reporting that the item was not deleted.
            raise KnowledgeError(
                "Knowledge item was deleted from active storage, but the completion journal write failed; "
                "the prior delete-request event remains in the audit trail."
            ) from exc
        return True

    def prune_expired(self) -> int:
        now = time.time()
        removed = 0
        while True:
            with self._connect() as db:
                rows = db.execute(
                    "SELECT id,content_sha256 FROM knowledge_items "
                    "WHERE expires_at IS NOT NULL AND expires_at <= ? ORDER BY created_at LIMIT 500",
                    (now,),
                ).fetchall()
            if not rows:
                break
            # Record intent first, then completion after the bounded delete.
            # Journal payload contains identifiers/digests only, never content.
            batch = [{"item_id": row[0], "content_sha256": row[1]} for row in rows]
            self.journal.append("knowledge_retention_prune_started", {
                "count": len(rows), "items": batch,
            })
            with self._connect() as db:
                db.executemany("DELETE FROM knowledge_items WHERE id=?", [(row[0],) for row in rows])
            with self._connect() as db:
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self.journal.append("knowledge_retention_pruned", {
                "count": len(rows), "items": batch,
            })
            removed += len(rows)
        return removed

    def export(self, *, limit: int = 1000) -> list[dict]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("Export limit must be 1..1000.")
        with self._connect() as db:
            rows = db.execute(
                "SELECT id,category,content,tags_json,provenance,content_sha256,created_at,expires_at "
                "FROM knowledge_items WHERE expires_at IS NULL OR expires_at > ? "
                "ORDER BY created_at DESC LIMIT ?",
                (time.time(), limit),
            ).fetchall()
        return [{
            "id": row[0], "category": row[1], "content": row[2],
            "tags": json.loads(row[3]), "provenance": row[4],
            "content_sha256": row[5], "created_at": row[6], "expires_at": row[7],
        } for row in rows]
