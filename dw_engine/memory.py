"""Append-only hash-chained SQLite engineering journal."""
from __future__ import annotations
import hashlib, json, sqlite3, time, os, re
from collections import deque
from pathlib import Path


class MemoryIntegrityError(RuntimeError):
    pass


class EngineeringMemory:
    def __init__(self, path: Path):
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.is_symlink():
            raise MemoryIntegrityError("Memory database cannot be a symbolic link.")
        with self._connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS events("
                "seq INTEGER PRIMARY KEY AUTOINCREMENT,ts REAL NOT NULL,kind TEXT NOT NULL,"
                "payload TEXT NOT NULL,previous_hash TEXT NOT NULL,event_hash TEXT NOT NULL UNIQUE)"
            )

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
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

    def append(self, kind: str, payload: dict) -> str:
        if not kind or not isinstance(payload, dict):
            raise ValueError("Event requires kind and object payload.")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            previous = row[0] if row else "0" * 64
            ts = time.time()
            body = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            digest = hashlib.sha256(f"{previous}\n{ts:.6f}\n{kind}\n{body}".encode()).hexdigest()
            db.execute(
                "INSERT INTO events(ts,kind,payload,previous_hash,event_hash) VALUES(?,?,?,?,?)",
                (ts, kind, body, previous, digest),
            )
            return digest

    def contains_event_marker(self, kind: str, marker: str) -> bool:
        """Check the full append-only journal for a stable event marker."""
        if not kind or not marker:
            raise ValueError("Event kind and marker are required.")
        with self._connect() as db:
            return db.execute(
                "SELECT 1 FROM events WHERE kind=? AND instr(payload,?)>0 LIMIT 1",
                (kind, marker),
            ).fetchone() is not None

    def verify(self) -> int:
        """Verify the entire chain incrementally without loading the journal into RAM."""
        count = 0
        previous = "0" * 64
        with self._connect() as db:
            cursor = db.execute(
                "SELECT ts,kind,payload,previous_hash,event_hash FROM events ORDER BY seq"
            )
            for ts, kind, payload, prev, digest in cursor:
                expected = hashlib.sha256(
                    f"{previous}\n{ts:.6f}\n{kind}\n{payload}".encode()
                ).hexdigest()
                if prev != previous or digest != expected:
                    raise MemoryIntegrityError("Memory hash-chain integrity check failed.")
                previous = digest
                count += 1
        return count

    @staticmethod
    def _event(row) -> dict:
        return {
            "seq": row[0], "timestamp": row[1], "kind": row[2],
            "payload": json.loads(row[3]), "hash": row[4],
        }

    def events_page(self, *, after_seq: int = 0, limit: int = 1000) -> list[dict]:
        """Return a bounded ascending page after an exclusive sequence cursor."""
        if isinstance(after_seq, bool) or not isinstance(after_seq, int) or after_seq < 0:
            raise ValueError("Sequence cursor must be a non-negative integer.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("Page limit must be 1..1000.")
        with self._connect() as db:
            rows = db.execute(
                "SELECT seq,ts,kind,payload,event_hash FROM events "
                "WHERE seq>? ORDER BY seq ASC LIMIT ?",
                (after_seq, limit),
            ).fetchall()
        return [self._event(row) for row in rows]

    def events_before(self, *, before_seq: int | None = None, limit: int = 1000) -> list[dict]:
        """Return a bounded newest-first page, optionally before an exclusive cursor."""
        if before_seq is not None and (
            isinstance(before_seq, bool) or not isinstance(before_seq, int) or before_seq < 1
        ):
            raise ValueError("Sequence cursor must be a positive integer.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("Page limit must be 1..1000.")
        with self._connect() as db:
            if before_seq is None:
                rows = db.execute(
                    "SELECT seq,ts,kind,payload,event_hash FROM events ORDER BY seq DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT seq,ts,kind,payload,event_hash FROM events "
                    "WHERE seq<? ORDER BY seq DESC LIMIT ?",
                    (before_seq, limit),
                ).fetchall()
        return [self._event(row) for row in rows]

    def events(self, limit: int = 100) -> list[dict]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("Limit must be 1..1000.")
        return list(reversed(self.events_before(limit=limit)))

    def search_verified_repair_patterns(self, query: str, *, limit: int = 5, max_chars: int = 1800) -> str:
        """Rank downloaded Cloudflare repair metadata against the current coding task."""
        if not isinstance(query, str) or not query.strip():
            return ""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 10:
            raise ValueError("Repair retrieval limit must be between 1 and 10.")
        if isinstance(max_chars, bool) or not isinstance(max_chars, int) or not 300 <= max_chars <= 6000:
            raise ValueError("Repair retrieval character bound is invalid.")
        from .memory_sync_contracts import validate_event_envelope
        tokens = set(re.findall(r"[\w-]{3,}", query.lower()))
        language_aliases = {
            "c++": "cpp", "cpp": "cpp", "javascript": "javascript", "js": "javascript",
            "typescript": "typescript", "ts": "typescript", "python": "python", "py": "python",
            "html": "html", "css": "css", "java": "java", "kotlin": "kotlin",
            "go": "go", "golang": "go", "rust": "rust",
        }
        languages = {value for alias, value in language_aliases.items() if alias in query.lower()}
        try:
            with self._connect() as db:
                table = db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sync_inbox'"
                ).fetchone()
                rows = db.execute(
                    "SELECT envelope FROM sync_inbox ORDER BY server_sequence DESC LIMIT 500"
                ).fetchall() if table else []
        except sqlite3.Error:
            return ""
        ranked = []
        for (encoded,) in rows:
            try:
                envelope = json.loads(encoded)
                validate_event_envelope(envelope)
            except (ValueError, TypeError, KeyError):
                continue
            if envelope.get("event_type") != "verified_repair_pattern":
                continue
            payload = envelope.get("payload", {})
            if payload.get("resolution_class") != "bounded_repair_passed":
                continue
            language = payload.get("language", "unknown")
            topic = payload.get("topic", "other")
            failure_class = payload.get("failure_class", "unknown")
            score = (5 if language in languages else 0)
            score += sum(1 for token in tokens if token in {language, topic, failure_class})
            if topic in tokens:
                score += 3
            if failure_class in tokens:
                score += 2
            ranked.append((score, envelope["local_sequence"], {
                "language": language,
                "topic": topic,
                "failure_class": failure_class,
                "resolution_class": payload.get("resolution_class"),
                "failure_fingerprint": payload.get("failure_fingerprint"),
                "repair_fingerprint": payload.get("repair_fingerprint"),
                "verified_checks": payload.get("verified_checks"),
            }))
        ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
        lines = []
        for score, _, pattern in ranked[:limit]:
            pattern["relevance"] = score
            lines.append(json.dumps(pattern, sort_keys=True, ensure_ascii=False))
        return "\n".join(lines)[-max_chars:]

    def learning_context(self, *, limit: int = 12, max_chars: int = 3000) -> str:
        """Expose compact, verified recent repair outcomes across the complete journal."""
        if not 1 <= limit <= 50 or not 500 <= max_chars <= 12000:
            raise ValueError("Learning context bounds are invalid.")
        useful = {
            "pipeline_repair_result", "pipeline_repair_failed",
            "workflow_validation_repair", "workflow_generation_blocked", "quality_gate",
        }
        self.verify()
        selected = deque(maxlen=limit)
        cursor = None
        while True:
            page = self.events_before(before_seq=cursor, limit=1000)
            if not page:
                break
            reached_limit = False
            for event in page:
                if event["kind"] not in useful:
                    continue
                if event["kind"] == "pipeline_repair_result":
                    outcome = event["payload"]
                    # Only successful repairs are reusable knowledge. Failed repair
                    # attempts remain diagnostic history, never positive guidance.
                    if outcome.get("validation_passed") is not True or outcome.get("quality_passed") is not True:
                        continue
                selected.append(event)
                if len(selected) >= limit:
                    reached_limit = True
                    break
            if reached_limit:
                break
            cursor = page[-1]["seq"]
            if len(page) < 1000:
                break
        lines = []
        for event in reversed(selected):
            payload = event["payload"]
            item = {"kind": event["kind"]}
            for key in (
                "task_id", "attempt", "changed_paths", "validation_passed", "quality_passed",
                "feedback_sha256", "feedback_chars", "failure_fingerprint", "failed_checks",
                "quality_rules", "repair_strategy", "repair_fingerprint",
            ):
                if key in payload:
                    item[key] = payload[key]
            lines.append(json.dumps(item, sort_keys=True, ensure_ascii=False, default=str))

        feedback_counts = {"helpful": 0, "too_long": 0, "unclear": 0, "incorrect": 0, "irrelevant": 0}
        try:
            for event in self.events_before(limit=500):
                if event["kind"] != "conversation_feedback":
                    continue
                rating = event["payload"].get("rating")
                if rating in feedback_counts:
                    feedback_counts[rating] += 1
            if any(feedback_counts.values()):
                lines.append(json.dumps({
                    "kind": "owner_conversation_feedback_summary",
                    "ratings": feedback_counts,
                    "guidance": {
                        "too_long": "prefer shorter answers",
                        "unclear": "use clearer wording and structure",
                        "irrelevant": "stay closer to the requested question",
                        "incorrect": "verify factual claims and express uncertainty",
                    },
                }, sort_keys=True, ensure_ascii=False))
        except (OSError, ValueError, KeyError, TypeError):
            pass

        # Owner feedback adjusts response style only; it never promotes facts or grants tools.
        feedback_counts = {"helpful": 0, "too_long": 0, "unclear": 0, "incorrect": 0, "irrelevant": 0}
        try:
            for event in self.events_before(limit=500):
                if event["kind"] != "conversation_feedback":
                    continue
                rating = event["payload"].get("rating")
                if rating in feedback_counts:
                    feedback_counts[rating] += 1
            if any(feedback_counts.values()):
                lines.append(json.dumps({
                    "kind": "owner_conversation_feedback_summary",
                    "ratings": feedback_counts,
                    "guidance": {
                        "too_long": "prefer shorter answers",
                        "unclear": "use clearer wording and structure",
                        "irrelevant": "stay closer to the requested question",
                        "incorrect": "verify factual claims and express uncertainty",
                    },
                }, sort_keys=True, ensure_ascii=False))
        except (OSError, ValueError, KeyError, TypeError):
            pass

        # Hosted D1 sync stores only encrypted, allowlisted repair metadata. Once
        # downloaded into sync_inbox it becomes searchable local learning evidence.
        try:
            from .memory_sync_contracts import validate_event_envelope
            with self._connect() as db:
                table = db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sync_inbox'"
                ).fetchone()
                rows = db.execute(
                    "SELECT envelope FROM sync_inbox ORDER BY server_sequence DESC LIMIT 100"
                ).fetchall() if table else []
            for (encoded,) in rows:
                try:
                    envelope = json.loads(encoded)
                    validate_event_envelope(envelope)
                except (ValueError, TypeError, KeyError):
                    continue
                if envelope.get("event_type") != "verified_repair_pattern":
                    continue
                payload = envelope.get("payload", {})
                if payload.get("resolution_class") != "bounded_repair_passed":
                    continue
                lines.append(json.dumps({
                    "kind": "hosted_verified_repair_pattern",
                    "language": payload.get("language"),
                    "topic": payload.get("topic"),
                    "failure_class": payload.get("failure_class"),
                    "resolution_class": payload.get("resolution_class"),
                    "failure_fingerprint": payload.get("failure_fingerprint"),
                    "repair_fingerprint": payload.get("repair_fingerprint"),
                    "verified_checks": payload.get("verified_checks"),
                }, sort_keys=True, ensure_ascii=False))
        except Exception:
            # Hosted memory is optional; local engineering memory remains usable.
            pass
        return "\n".join(lines)[-max_chars:]


def migrate_legacy_json(memory: EngineeringMemory, source_path: Path) -> dict:
    """Import legacy JSON memory once, preserving its source digest and phase/task metadata."""
    raw = Path(source_path).read_bytes()
    if len(raw) > 2_000_000:
        raise ValueError("Legacy memory exceeds the 2 MB migration limit.")
    digest = hashlib.sha256(raw).hexdigest()
    existing = memory.contains_event_marker("legacy_json_migration", digest)
    if existing:
        return {"migrated": False, "reason": "already_migrated", "source_sha256": digest}
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise ValueError("Legacy memory must be a schema-1 JSON object.")
    records = data.get("records", [])
    accepted = data.get("accepted_phases", [])
    blocked = data.get("blocked_task_ids", [])
    if not isinstance(records, list) or not isinstance(accepted, list) or not isinstance(blocked, list):
        raise ValueError("Legacy memory collections have invalid types.")
    payload = {
        "source_sha256": digest,
        "records": [x for x in records if isinstance(x, dict)][-100:],
        "accepted_phases": [x for x in accepted if isinstance(x, int) and 0 <= x <= 30],
        "blocked_task_ids": [x for x in blocked if isinstance(x, str)][:500],
    }
    memory.append("legacy_json_migration", payload)
    return {"migrated": True, "source_sha256": digest, "records_imported": len(payload["records"])}
