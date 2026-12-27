"""Consent-gated local knowledge store with authenticated encryption.

Knowledge content and descriptive metadata are encrypted in a private SQLite
database, separate from the append-only engineering journal. The journal stores
only item identifiers, owner-scope/consent/retention facts, and content digests.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time
import uuid
from pathlib import Path

from .knowledge_paths import checked_knowledge_path

from .knowledge_crypto import KnowledgeCipher, KnowledgeCipherError


class KnowledgeError(RuntimeError):
    """Knowledge storage or policy failure."""


_SECRET_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", re.I),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,})\b"),
    re.compile(r"\b(?:password|passwd|api[_-]?key|access[_-]?token)\s*[:=]\s*\S+", re.I),
)


class KnowledgeStore:
    """Bounded local knowledge with explicit consent, provenance and retention."""

    def __init__(self, path: Path, journal, *, max_items: int = 5000, encryption_key: bytes | str | None = None, owner_scope: str | None = None):
        self._cipher = KnowledgeCipher.from_config(encryption_key)
        try:
            self.path = checked_knowledge_path(Path(path), allow_missing=True)
        except (OSError, ValueError) as exc:
            raise KnowledgeError("Knowledge database path cannot contain symlink components or unsafe traversal.") from exc
        self.journal = journal
        self.max_items = max_items
        configured_scope = os.getenv("DW_KNOWLEDGE_OWNER_SCOPE", "local-owner") if owner_scope is None else owner_scope
        self.owner_scope = self._validate_text(configured_scope, "Owner scope", 128)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", self.owner_scope):
            raise ValueError("Owner scope must use 1..128 safe identifier characters.")
        if isinstance(max_items, bool) or not isinstance(max_items, int) or not 1 <= max_items <= 50000:
            raise ValueError("Knowledge capacity must be 1..50000 items.")
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            self.path = checked_knowledge_path(self.path, allow_missing=True)
        except (OSError, ValueError) as exc:
            raise KnowledgeError("Knowledge database path cannot contain symlink components or unsafe traversal.") from exc
        if self.path.parent.stat().st_mode & 0o077:
            raise KnowledgeError("Knowledge database directory must be private (0700 or stricter).")
        with self._connect(allow_missing=True) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS knowledge_items(
                    id TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags_json TEXT NOT NULL,
                    provenance TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL,
                    source_id TEXT NOT NULL DEFAULT '',
                    source_version TEXT NOT NULL DEFAULT 'legacy',
                    confidence REAL NOT NULL DEFAULT 0.5,
                    owner_scope TEXT NOT NULL DEFAULT 'local-owner',
                    owner_consented INTEGER NOT NULL DEFAULT 0,
                    metadata_enc TEXT NOT NULL DEFAULT ''
                )
            """)
            columns = {row[1] for row in db.execute("PRAGMA table_info(knowledge_items)")}
            had_owner_scope = "owner_scope" in columns
            had_owner_consented = "owner_consented" in columns
            for name, declaration in (
                ("source_id", "TEXT NOT NULL DEFAULT ''"),
                ("source_version", "TEXT NOT NULL DEFAULT 'legacy'"),
                ("confidence", "REAL NOT NULL DEFAULT 0.5"),
                ("owner_scope", "TEXT NOT NULL DEFAULT 'local-owner'"),
                ("owner_consented", "INTEGER NOT NULL DEFAULT 0"),
                ("metadata_enc", "TEXT NOT NULL DEFAULT ''"),
            ):
                if name not in columns:
                    db.execute(f"ALTER TABLE knowledge_items ADD COLUMN {name} {declaration}")
            if not had_owner_scope:
                db.execute("UPDATE knowledge_items SET owner_scope=?", (self.owner_scope,))
            if not had_owner_consented:
                # The legacy remember API required explicit owner consent before insert.
                db.execute("UPDATE knowledge_items SET owner_consented=1")
            db.execute("UPDATE knowledge_items SET source_id='legacy:' || substr(content_sha256,1,16) WHERE source_id=''")
            db.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_expiry ON knowledge_items(expires_at)")
            db.execute("DROP INDEX IF EXISTS idx_knowledge_category")
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_knowledge_scope_expiry "
                "ON knowledge_items(owner_scope,owner_consented,expires_at)"
            )
            db.commit()
            db.execute("BEGIN IMMEDIATE")
            migrated = False
            rows = db.execute(
                "SELECT id,category,content,tags_json,provenance,content_sha256,source_id,source_version,confidence,metadata_enc "
                "FROM knowledge_items"
            ).fetchall()
            for item_id, category, stored_content, tags_json, provenance, stored_digest, source_id, source_version, confidence, stored_metadata in rows:
                if self._cipher.is_encrypted(stored_content):
                    try:
                        plaintext = self._cipher.decrypt(item_id, stored_content)
                    except KnowledgeCipherError as exc:
                        raise KnowledgeError("Encrypted knowledge cannot be opened with the configured key.") from exc
                    if hashlib.sha256(plaintext.encode("utf-8")).hexdigest() != stored_digest:
                        raise KnowledgeError("Encrypted knowledge content digest mismatch; migration stopped.")
                    # Upgrade authenticated v1 records to the HKDF/domain-separated v2 format.
                    encrypted_content = (
                        self._cipher.encrypt(item_id, plaintext)
                        if stored_content.startswith(self._cipher.LEGACY_PREFIX)
                        else stored_content
                    )
                else:
                    if not isinstance(stored_content, str) or hashlib.sha256(stored_content.encode("utf-8")).hexdigest() != stored_digest:
                        raise KnowledgeError("Legacy knowledge integrity check failed; migration was not applied.")
                    plaintext = stored_content
                    encrypted_content = self._cipher.encrypt(item_id, plaintext)
                    migrated = True

                if stored_metadata and self._cipher.is_encrypted(stored_metadata):
                    metadata = self._decrypt_metadata(item_id, stored_metadata)
                    # Metadata uses an independent HKDF key and AAD domain.
                    encrypted_metadata = (
                        self._cipher.encrypt(
                            item_id + ":metadata",
                            json.dumps(metadata, ensure_ascii=False, sort_keys=True),
                            purpose="metadata",
                        )
                        if stored_metadata.startswith(self._cipher.LEGACY_PREFIX)
                        else stored_metadata
                    )
                else:
                    try:
                        tags = json.loads(tags_json)
                    except (TypeError, json.JSONDecodeError) as exc:
                        raise KnowledgeError("Legacy knowledge tag metadata is invalid; migration stopped.") from exc
                    metadata = {
                        "category": category,
                        "tags": tags,
                        "provenance": provenance,
                        "source_id": source_id,
                        "source_version": source_version,
                        "confidence": confidence,
                    }
                    self._validate_metadata(metadata)
                    encrypted_metadata = self._cipher.encrypt(
                        item_id + ":metadata",
                        json.dumps(metadata, ensure_ascii=False, sort_keys=True),
                        purpose="metadata",
                    )
                    migrated = True

                if encrypted_content != stored_content or encrypted_metadata != stored_metadata:
                    db.execute(
                        "UPDATE knowledge_items SET content=?,metadata_enc=?,category='',tags_json='[]',"
                        "provenance='',source_id='',source_version='',confidence=0.5 WHERE id=?",
                        (encrypted_content, encrypted_metadata, item_id),
                    )
        if migrated:
            with self._connect() as db:
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def _connect(self, *, allow_missing: bool = False):
        # Revalidate at every open, not only during construction: callers may
        # retain a store while its database path or an ancestor is replaced.
        try:
            self.path = checked_knowledge_path(self.path, allow_missing=allow_missing)
        except (OSError, ValueError) as exc:
            raise KnowledgeError(
                "Knowledge database path cannot contain symlink components or unsafe traversal."
            ) from exc
        db = sqlite3.connect(self.path, timeout=20)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA secure_delete=ON")
        try:
            os.chmod(self.path, 0o600)
            for suffix in ("-wal", "-shm"):
                sidecar = Path(str(self.path) + suffix)
                if sidecar.exists() and not sidecar.is_symlink():
                    os.chmod(sidecar, 0o600)
        except OSError:
            db.close()
            raise
        return db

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

    @staticmethod
    def _validate_metadata(metadata: object) -> dict:
        required = {"category", "tags", "provenance", "source_id", "source_version", "confidence"}
        if not isinstance(metadata, dict) or set(metadata) != required:
            raise KnowledgeError("Knowledge metadata schema is invalid.")
        try:
            category = KnowledgeStore._validate_text(metadata["category"], "Category", 64)
            provenance = KnowledgeStore._validate_text(metadata["provenance"], "Provenance", 300)
            source_id = KnowledgeStore._validate_text(metadata["source_id"], "Source ID", 160)
            source_version = KnowledgeStore._validate_text(metadata["source_version"], "Source version", 80)
        except (ValueError, PermissionError) as exc:
            raise KnowledgeError("Knowledge metadata validation failed.") from exc
        tags = metadata["tags"]
        if not isinstance(tags, list) or len(tags) > 20:
            raise KnowledgeError("Knowledge tag metadata is invalid.")
        clean_tags = []
        for tag in tags:
            try:
                clean_tags.append(KnowledgeStore._validate_text(tag, "Tag", 48).lower())
            except (ValueError, PermissionError) as exc:
                raise KnowledgeError("Knowledge tag metadata is invalid.") from exc
        confidence = metadata["confidence"]
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0.0 <= confidence <= 1.0:
            raise KnowledgeError("Knowledge confidence metadata is invalid.")
        return {
            "category": category,
            "tags": sorted(set(clean_tags)),
            "provenance": provenance,
            "source_id": source_id,
            "source_version": source_version,
            "confidence": float(confidence),
        }

    def _decrypt_metadata(self, item_id: str, stored_metadata: str) -> dict:
        try:
            plaintext = self._cipher.decrypt(item_id + ":metadata", stored_metadata, purpose="metadata")
            metadata = json.loads(plaintext)
        except (KnowledgeCipherError, TypeError, json.JSONDecodeError) as exc:
            raise KnowledgeError("Knowledge metadata decryption or integrity check failed.") from exc
        return self._validate_metadata(metadata)

    def verify_integrity(self) -> int:
        """Verify SQLite structure and authenticated records in the current owner scope.

        Unlike retrieval, this audit includes expired and consent-revoked rows so
        retained records are checked before recovery, export, or key rotation.
        It is read-only and never returns knowledge content or metadata.
        """
        with self._connect() as db:
            structural_results = [
                row[0] for row in db.execute("PRAGMA integrity_check").fetchall()
            ]
            if structural_results != ["ok"]:
                raise KnowledgeError("Knowledge database structural integrity check failed.")
            rows = db.execute(
                "SELECT id,content,content_sha256,owner_consented,metadata_enc "
                "FROM knowledge_items WHERE owner_scope=? ORDER BY id",
                (self.owner_scope,),
            ).fetchall()

        for item_id, stored_content, stored_digest, consented, stored_metadata in rows:
            if consented not in (0, 1):
                raise KnowledgeError("Knowledge record consent integrity check failed.")
            try:
                plaintext = self._cipher.decrypt(item_id, stored_content)
            except KnowledgeCipherError as exc:
                raise KnowledgeError("Knowledge record content authentication failed.") from exc
            actual_digest = hashlib.sha256(plaintext.encode("utf-8")).hexdigest()
            if not isinstance(stored_digest, str) or actual_digest != stored_digest:
                raise KnowledgeError("Knowledge record content digest verification failed.")
            try:
                self._decrypt_metadata(item_id, stored_metadata)
            except (KnowledgeError, ValueError, TypeError, PermissionError) as exc:
                raise KnowledgeError("Knowledge record metadata authentication failed.") from exc
        return len(rows)

    def remember(
        self,
        content: str,
        *,
        category: str,
        provenance: str,
        tags: tuple[str, ...] | list[str] = (),
        owner_consented: bool = False,
        retention_days: int = 90,
        source_id: str | None = None,
        source_version: str = "1",
        confidence: float = 0.5,
    ) -> str:
        if owner_consented is not True:
            raise PermissionError("Explicit owner consent is required to store knowledge.")
        content = self._validate_text(content, "Knowledge content", 8000)
        category = self._validate_text(category, "Category", 64)
        provenance = self._validate_text(provenance, "Provenance", 300)
        source_id = self._validate_text(source_id or ("source:" + hashlib.sha256(provenance.encode("utf-8")).hexdigest()[:20]), "Source ID", 160)
        source_version = self._validate_text(source_version, "Source version", 80)
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0.0 <= confidence <= 1.0:
            raise ValueError("Confidence must be a number between 0 and 1.")
        confidence = float(confidence)
        if isinstance(retention_days, bool) or not isinstance(retention_days, int) or not 1 <= retention_days <= 365:
            raise ValueError("Retention must be between 1 and 365 days.")
        if not isinstance(tags, (tuple, list)) or len(tags) > 20:
            raise ValueError("At most 20 knowledge tags are allowed.")
        clean_tags = sorted({self._validate_text(tag, "Tag", 48).lower() for tag in tags})
        now = time.time()
        expires = now + retention_days * 86400
        item_id = str(uuid.uuid4())
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        metadata = {
            "category": category,
            "tags": clean_tags,
            "provenance": provenance,
            "source_id": source_id,
            "source_version": source_version,
            "confidence": confidence,
        }
        encrypted_metadata = self._cipher.encrypt(
            item_id + ":metadata",
            json.dumps(metadata, ensure_ascii=False, sort_keys=True),
            purpose="metadata",
        )
        self.prune_expired()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            count = db.execute(
                "SELECT COUNT(*) FROM knowledge_items WHERE owner_scope=?",
                (self.owner_scope,),
            ).fetchone()[0]
            if count >= self.max_items:
                raise KnowledgeError("Knowledge capacity reached; delete items before storing more.")
            encrypted_content = self._cipher.encrypt(item_id, content)
            db.execute(
                "INSERT INTO knowledge_items (id,category,content,tags_json,provenance,content_sha256,created_at,expires_at,source_id,source_version,confidence,owner_scope,owner_consented,metadata_enc) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (item_id, "", encrypted_content, "[]", "", digest, now, expires, "", "", 0.5, self.owner_scope, 1, encrypted_metadata),
            )
        try:
            # The journal stores identifiers and lifecycle facts only; descriptive metadata stays encrypted.
            self.journal.append("knowledge_item_saved", {
                "item_id": item_id, "owner_scope": self.owner_scope,
                "content_sha256": digest, "owner_consented": True,
                "retention_days": retention_days,
            })
        except Exception:
            with self._connect() as db:
                db.execute("DELETE FROM knowledge_items WHERE id=?", (item_id,))
            with self._connect() as db:
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            raise
        return item_id

    def _row_to_item(self, row, *, include_relevance: bool = False) -> dict:
        if row[11] != self.owner_scope or row[12] != 1:
            raise KnowledgeError("Knowledge owner scope or consent check failed.")
        try:
            content = self._cipher.decrypt(row[0], row[2])
        except KnowledgeCipherError as exc:
            raise KnowledgeError("Knowledge decryption failed; the configured key or ciphertext is invalid.") from exc
        stored_digest = row[5]
        if not isinstance(content, str) or not isinstance(stored_digest, str):
            raise KnowledgeError("Knowledge content integrity metadata is invalid.")
        actual_digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if actual_digest != stored_digest:
            raise KnowledgeError("Knowledge content integrity check failed.")
        metadata = self._decrypt_metadata(row[0], row[13])
        item = {
            "id": row[0], "category": metadata["category"], "content": content,
            "tags": metadata["tags"], "provenance": metadata["provenance"],
            "content_sha256": stored_digest, "created_at": row[6], "expires_at": row[7],
            "source_id": metadata["source_id"], "source_version": metadata["source_version"],
            "confidence": metadata["confidence"],
            "owner_scope": row[11], "owner_consented": bool(row[12]),
        }
        if include_relevance:
            item["relevance"] = row[14]
        return item

    def search(self, query: str, *, category: str | None = None, limit: int = 10) -> list[dict]:
        query = self._validate_text(query, "Search query", 200)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
            raise ValueError("Search limit must be 1..50.")
        tokens = [token for token in re.findall(r"[\w-]{2,}", query.lower())[:8]]
        if not tokens:
            raise ValueError("Search query must contain at least one useful term.")
        now = time.time()
        clauses = ["owner_scope = ?", "owner_consented = 1", "(expires_at IS NULL OR expires_at > ?)"]
        params: list[object] = [self.owner_scope, now]
        if category is not None:
            category = self._validate_text(category, "Category", 64)
        with self._connect() as db:
            rows = db.execute(
                "SELECT id,category,content,tags_json,provenance,content_sha256,created_at,expires_at,source_id,source_version,confidence,owner_scope,owner_consented,metadata_enc "
                "FROM knowledge_items WHERE " + " AND ".join(clauses) +
                " ORDER BY created_at DESC LIMIT ?",
                params + [self.max_items],
            ).fetchall()
        results = []
        for row in rows:
            item = self._row_to_item(row)
            if category is not None and item["category"] != category:
                continue
            haystack = " ".join((item["content"], item["category"], " ".join(item["tags"]), item["provenance"])).lower()
            if all(token in haystack for token in tokens):
                results.append(item)
                if len(results) >= limit:
                    break
        return results

    def search_relevant(self, query: str, *, category: str | None = None, limit: int = 10) -> list[dict]:
        """Bounded lexical relevance ranking over decrypted, authenticated records."""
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
        clauses = ["owner_scope = ?", "owner_consented = 1", "(expires_at IS NULL OR expires_at > ?)"]
        params: list[object] = [self.owner_scope, now]
        if category is not None:
            category = self._validate_text(category, "Category", 64)
        with self._connect() as db:
            rows = db.execute(
                "SELECT id,category,content,tags_json,provenance,content_sha256,created_at,expires_at,source_id,source_version,confidence,owner_scope,owner_consented,metadata_enc "
                "FROM knowledge_items WHERE " + " AND ".join(clauses) +
                " ORDER BY created_at DESC LIMIT ?",
                params + [self.max_items],
            ).fetchall()
        ranked = []
        for row in rows:
            item = self._row_to_item(row)
            if category is not None and item["category"] != category:
                continue
            haystack = " ".join((item["content"], item["category"], " ".join(item["tags"]), item["provenance"])).lower()
            score = sum(1 for token in tokens if token in haystack)
            if score:
                item["relevance"] = score
                ranked.append(item)
        ranked.sort(key=lambda item: (-item["relevance"], -item["created_at"]))
        return ranked[:limit]

    def rotate_encryption_key(self, new_key: bytes | str) -> int:
        """Re-encrypt all local knowledge under a new key in one transaction.

        Stop every other DW process using this database before rotation. After
        success, replace the runtime secret with the new key before restarting.
        """
        new_cipher = KnowledgeCipher.from_config(new_key)
        replacements = []
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute(
                "SELECT id,content,content_sha256,metadata_enc FROM knowledge_items ORDER BY id"
            ).fetchall()
            for item_id, stored_content, stored_digest, stored_metadata in rows:
                try:
                    plaintext = self._cipher.decrypt(item_id, stored_content)
                except KnowledgeCipherError as exc:
                    raise KnowledgeError(
                        "Knowledge key rotation stopped: existing ciphertext cannot be authenticated."
                    ) from exc
                actual_digest = hashlib.sha256(plaintext.encode("utf-8")).hexdigest()
                if actual_digest != stored_digest:
                    raise KnowledgeError(
                        "Knowledge key rotation stopped: content integrity check failed."
                    )
                metadata = self._decrypt_metadata(item_id, stored_metadata)
                replacements.append((
                    new_cipher.encrypt(item_id, plaintext),
                    new_cipher.encrypt(
                        item_id + ":metadata",
                        json.dumps(metadata, ensure_ascii=False, sort_keys=True),
                        purpose="metadata",
                    ),
                    item_id,
                ))
            # Audit records contain only a count; never include keys or plaintext.
            self.journal.append("knowledge_encryption_key_rotation_started", {
                "record_count": len(replacements),
            })
            db.executemany(
                "UPDATE knowledge_items SET content=?,metadata_enc=? WHERE id=?",
                replacements,
            )
        # The database commit is complete. Keep this instance on the new key
        # even if the completion audit append fails.
        self._cipher = new_cipher
        try:
            self.journal.append("knowledge_encryption_key_rotated", {
                "record_count": len(replacements),
            })
        except Exception as exc:
            raise KnowledgeError(
                "Knowledge key rotation committed, but the completion audit append failed. "
                "The runtime must use the new encryption key."
            ) from exc
        return len(replacements)

    def delete(self, item_id: str) -> bool:
        try:
            item_id = str(uuid.UUID(item_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("A valid knowledge item id is required.") from exc
        with self._connect() as db:
            row = db.execute(
                "SELECT content_sha256 FROM knowledge_items WHERE id=? AND owner_scope=?",
                (item_id, self.owner_scope),
            ).fetchone()
        if row is None:
            return False
        self.journal.append("knowledge_item_delete_requested", {
            "item_id": item_id, "content_sha256": row[0], "owner_scope": self.owner_scope,
        })
        with self._connect() as db:
            db.execute(
                "DELETE FROM knowledge_items WHERE id=? AND owner_scope=?",
                (item_id, self.owner_scope),
            )
        # This truncates the local WAL; it cannot erase external snapshots or flash remanence.
        with self._connect() as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        try:
            self.journal.append("knowledge_item_deleted", {
                "item_id": item_id, "content_sha256": row[0], "owner_scope": self.owner_scope,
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
                    "WHERE owner_scope=? AND expires_at IS NOT NULL AND expires_at <= ? ORDER BY created_at LIMIT 500",
                    (self.owner_scope, now),
                ).fetchall()
            if not rows:
                break
            # Record intent first, then completion after the bounded delete.
            # Journal payload contains identifiers/digests only, never content.
            batch = [{"item_id": row[0], "content_sha256": row[1]} for row in rows]
            self.journal.append("knowledge_retention_prune_started", {
                "owner_scope": self.owner_scope, "count": len(rows), "items": batch,
            })
            with self._connect() as db:
                db.executemany(
                    "DELETE FROM knowledge_items WHERE id=? AND owner_scope=?",
                    [(row[0], self.owner_scope) for row in rows],
                )
            with self._connect() as db:
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self.journal.append("knowledge_retention_pruned", {
                "owner_scope": self.owner_scope, "count": len(rows), "items": batch,
            })
            removed += len(rows)
        return removed

    def export(self, *, limit: int = 1000) -> list[dict]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("Export limit must be 1..1000.")
        with self._connect() as db:
            rows = db.execute(
                "SELECT id,category,content,tags_json,provenance,content_sha256,created_at,expires_at,source_id,source_version,confidence,owner_scope,owner_consented,metadata_enc "
                "FROM knowledge_items WHERE owner_scope=? AND owner_consented=1 AND (expires_at IS NULL OR expires_at > ?) "
                "ORDER BY created_at DESC LIMIT ?",
                (self.owner_scope, time.time(), limit),
            ).fetchall()
        return [self._row_to_item(row) for row in rows]


    def revoke_consent(self, item_id: str) -> bool:
        """Revoke retrieval/export consent for one item in the current owner scope.

        The encrypted record is retained for explicit owner-directed deletion or
        retention pruning; all normal retrieval paths exclude it immediately.
        """
        try:
            item_id = str(uuid.UUID(item_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("A valid knowledge item id is required.") from exc

        with self._connect() as db:
            row = db.execute(
                "SELECT content_sha256 FROM knowledge_items "
                "WHERE id=? AND owner_scope=? AND owner_consented=1",
                (item_id, self.owner_scope),
            ).fetchone()
        if row is None:
            return False

        audit = {
            "item_id": item_id,
            "content_sha256": row[0],
            "owner_scope": self.owner_scope,
        }
        self.journal.append("knowledge_consent_revocation_requested", audit)
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE knowledge_items SET owner_consented=0 "
                "WHERE id=? AND owner_scope=? AND owner_consented=1",
                (item_id, self.owner_scope),
            )
            if cursor.rowcount != 1:
                return False

        try:
            self.journal.append("knowledge_consent_revoked", audit)
        except Exception as exc:
            raise KnowledgeError(
                "Knowledge consent was revoked, but the completion journal write failed; "
                "the prior revocation-request event remains in the audit trail."
            ) from exc
        return True
