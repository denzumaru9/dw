"""Owner-authenticated, zero-cost communication mailbox for DW Terminal.

The HTTP surface is deliberately a message transport, not a remote shell.
Only a small read-only command set is handled by the bundled responder.
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
import re
import secrets
import sqlite3
import stat
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs
from .conversation import ConversationEngine, ConversationUnavailable
from .domain_knowledge import retrieve_domain_knowledge
from wsgiref.simple_server import WSGIServer, make_server
from socketserver import ThreadingMixIn


MAX_BODY = 8192
MAX_MESSAGE = 4000
MAX_PAGE = 100

_GREETING_MESSAGES = {
    "halo", "hai", "hi", "hello", "hey", "pagi", "selamat pagi",
    "siang", "selamat siang", "sore", "selamat sore", "malam",
    "selamat malam", "assalamualaikum", "assalamu'alaikum", "salam",
}


def _is_standalone_greeting(text: str) -> bool:
    """Recognize only a complete greeting; never swallow a task or question."""
    normalized = " ".join(str(text or "").strip().lower().split())
    normalized = normalized.strip(" .,!?;:")
    return normalized in _GREETING_MESSAGES or normalized in {
        f"{greeting} dw" for greeting in _GREETING_MESSAGES
    }


class TerminalConfigurationError(RuntimeError):
    pass


class TerminalMailbox:
    """Private SQLite mailbox with idempotent owner messages and DW replies."""

    def __init__(self, path: Path):
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.parent.is_symlink() or self.path.is_symlink():
            raise TerminalConfigurationError("Terminal database path cannot contain a symlink at its final directory or file.")
        parent_mode = stat.S_IMODE(self.path.parent.stat().st_mode)
        if parent_mode & 0o077:
            raise TerminalConfigurationError("Terminal database directory must be private (permissions 0700 or stricter).")
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS terminal_messages(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    direction TEXT NOT NULL CHECK(direction IN ('owner_to_dw','dw_to_owner')),
                    client_message_id TEXT NOT NULL,
                    body TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('pending','processed','delivered')),
                    UNIQUE(direction,client_message_id)
                )"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_terminal_pending "
                "ON terminal_messages(direction,status,id)"
            )

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=15)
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

    @staticmethod
    def _validate_message(client_id: str, body: str) -> tuple[str, str]:
        if not isinstance(client_id, str) or not 1 <= len(client_id) <= 80:
            raise ValueError("A message id between 1 and 80 characters is required.")
        if any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._:-" for ch in client_id):
            raise ValueError("Message id contains unsupported characters.")
        if not isinstance(body, str):
            raise ValueError("Message body must be text.")
        body = body.strip()
        if not body or len(body) > MAX_MESSAGE:
            raise ValueError("Message must contain 1..4000 characters.")
        return client_id, body

    def send_from_owner(self, client_id: str, body: str) -> dict:
        client_id, body = self._validate_message(client_id, body)
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO terminal_messages"
                "(direction,client_message_id,body,created_at,status) VALUES('owner_to_dw',?,?,?,'pending')",
                (client_id, body, created_at),
            )
            row = db.execute(
                "SELECT id,direction,client_message_id,body,created_at,status "
                "FROM terminal_messages WHERE direction='owner_to_dw' AND client_message_id=?",
                (client_id,),
            ).fetchone()
        if row is None or row[1] != "owner_to_dw" or row[3] != body:
            raise ValueError("Message id was already used for a different message.")
        return self._as_message(row)

    def send_from_dw(self, client_id: str, body: str) -> dict:
        client_id, body = self._validate_message(client_id, body)
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO terminal_messages"
                "(direction,client_message_id,body,created_at,status) VALUES('dw_to_owner',?,?,?,'delivered')",
                (client_id, body, created_at),
            )
            row = db.execute(
                "SELECT id,direction,client_message_id,body,created_at,status "
                "FROM terminal_messages WHERE direction='dw_to_owner' AND client_message_id=?",
                (client_id,),
            ).fetchone()
        if row is None or row[1] != "dw_to_owner" or row[3] != body:
            raise ValueError("Message id was already used for a different message.")
        return self._as_message(row)

    @staticmethod
    def _as_message(row) -> dict:
        return {
            "id": row[0], "direction": row[1], "client_message_id": row[2],
            "text": row[3], "created_at": row[4], "status": row[5],
        }

    def latest_reply(self) -> dict | None:
        """Return the newest DW reply for feedback targeting without scanning history."""
        with self._connect() as db:
            row = db.execute(
                "SELECT id,direction,client_message_id,body,created_at,status "
                "FROM terminal_messages WHERE direction='dw_to_owner' ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return self._as_message(row) if row else None

    def list_messages(self, direction: str, *, after: int = 0, limit: int = 50) -> list[dict]:
        if direction not in {"owner_to_dw", "dw_to_owner"}:
            raise ValueError("Invalid mailbox direction.")
        if isinstance(after, bool) or not isinstance(after, int) or after < 0:
            raise ValueError("Cursor must be a non-negative integer.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_PAGE:
            raise ValueError("Page size must be 1..100.")
        with self._connect() as db:
            rows = db.execute(
                "SELECT id,direction,client_message_id,body,created_at,status "
                "FROM terminal_messages WHERE direction=? AND id>? ORDER BY id ASC LIMIT ?",
                (direction, after, limit),
            ).fetchall()
        return [self._as_message(row) for row in rows]

    def list_history(self, *, after: int = 0, limit: int = 50) -> list[dict]:
        """Return a bounded, chronological conversation page for the owner app."""
        if isinstance(after, bool) or not isinstance(after, int) or after < 0:
            raise ValueError("Cursor must be a non-negative integer.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_PAGE:
            raise ValueError("Page size must be 1..100.")
        with self._connect() as db:
            rows = db.execute(
                "SELECT id,direction,client_message_id,body,created_at,status "
                "FROM terminal_messages WHERE id>? ORDER BY id ASC LIMIT ?",
                (after, limit),
            ).fetchall()
        return [self._as_message(row) for row in rows]

    def latest_history(self, *, limit: int = 500) -> list[dict]:
        """Return the newest bounded conversation window in chronological order."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("History window must be 1..500.")
        with self._connect() as db:
            rows = db.execute(
                "SELECT id,direction,client_message_id,body,created_at,status "
                "FROM terminal_messages ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._as_message(row) for row in reversed(rows)]

    def pending(self, limit: int = 25) -> list[dict]:
        if not 1 <= limit <= MAX_PAGE:
            raise ValueError("Pending limit must be 1..100.")
        with self._connect() as db:
            rows = db.execute(
                "SELECT id,direction,client_message_id,body,created_at,status "
                "FROM terminal_messages WHERE direction='owner_to_dw' AND status='pending' "
                "ORDER BY id ASC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._as_message(row) for row in rows]

    def existing_reply(self, owner_message_id: int) -> dict | None:
        """Find a persisted reply before reprocessing an owner message after a crash."""
        if isinstance(owner_message_id, bool) or not isinstance(owner_message_id, int) or owner_message_id < 1:
            raise ValueError("Owner message id must be a positive integer.")
        client_id = f"reply:{owner_message_id}"
        with self._connect() as db:
            row = db.execute(
                "SELECT id,direction,client_message_id,body,created_at,status "
                "FROM terminal_messages WHERE direction='dw_to_owner' AND client_message_id=?",
                (client_id,),
            ).fetchone()
        return self._as_message(row) if row else None

    def mark_processed(self, message_id: int) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE terminal_messages SET status='processed' "
                "WHERE id=? AND direction='owner_to_dw' AND status='pending'",
                (message_id,),
            )


def notify_owner(message: str, database_path: Path | None = None) -> bool:
    """Persist a bounded DW-to-owner notification when the local mailbox is available."""
    if not isinstance(message, str) or not message.strip():
        return False
    configured = database_path or os.environ.get("DW_TERMINAL_DATABASE")
    path = Path(configured).expanduser() if configured else Path.home() / ".dw" / "terminal.sqlite3"
    if not path.exists() or path.is_symlink():
        return False
    try:
        mailbox = TerminalMailbox(path)
        mailbox.send_from_dw(f"event:{uuid.uuid4().hex}", message.strip()[:MAX_MESSAGE])
        return True
    except (OSError, sqlite3.Error, ValueError, TerminalConfigurationError):
        return False


def create_app(mailbox: TerminalMailbox, owner_token: str):
    """Create a small WSGI app; HTTPS termination belongs to a trusted local proxy."""
    if not isinstance(owner_token, str) or len(owner_token.encode("utf-8")) < 32:
        raise TerminalConfigurationError("DW_TERMINAL_OWNER_TOKEN must contain at least 32 bytes.")

    request_buckets: dict[str, deque[float]] = {}
    request_lock = threading.Lock()

    def within_rate_limit(client: str) -> bool:
        now = time.monotonic()
        with request_lock:
            bucket = request_buckets.setdefault(client or "unknown", deque())
            while bucket and bucket[0] <= now - 60:
                bucket.popleft()
            if len(bucket) >= 60:
                return False
            bucket.append(now)
            return True

    def response(start_response, status: str, payload: dict):
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        start_response(status, [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(raw))),
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
        ])
        return [raw]

    def app(environ, start_response):
        method = environ.get("REQUEST_METHOD", "GET").upper()
        path = environ.get("PATH_INFO", "")
        if method == "GET" and path == "/health":
            return response(start_response, "200 OK", {"ok": True, "service": "dw-terminal"})
        if not within_rate_limit(environ.get("REMOTE_ADDR", "unknown")):
            return response(start_response, "429 Too Many Requests", {"error": "rate_limited"})
        auth = environ.get("HTTP_AUTHORIZATION", "")
        supplied = auth[7:] if auth.startswith("Bearer ") else ""
        if not supplied or not hmac.compare_digest(supplied.encode(), owner_token.encode()):
            return response(start_response, "401 Unauthorized", {"error": "unauthorized"})
        try:
            if method == "POST" and path == "/v1/terminal/messages":
                length = int(environ.get("CONTENT_LENGTH") or "0")
                if length < 1 or length > MAX_BODY:
                    return response(start_response, "413 Payload Too Large", {"error": "invalid_body_size"})
                raw = environ["wsgi.input"].read(length)
                data = json.loads(raw.decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("JSON body must be an object.")
                item = mailbox.send_from_owner(data.get("message_id"), data.get("text"))
                return response(start_response, "202 Accepted", {"message": item})
            if method == "GET" and path == "/v1/terminal/history":
                query = parse_qs(environ.get("QUERY_STRING", ""))
                after = int(query.get("after", ["0"])[0])
                limit = int(query.get("limit", ["50"])[0])
                items = mailbox.list_history(after=after, limit=limit)
                return response(start_response, "200 OK", {
                    "messages": items,
                    "next_cursor": items[-1]["id"] if items else after,
                })
            return response(start_response, "404 Not Found", {"error": "not_found"})
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            return response(start_response, "400 Bad Request", {"error": "invalid_request"})
        except (OSError, sqlite3.Error):
            return response(start_response, "503 Service Unavailable", {"error": "mailbox_unavailable"})

    return app


class _ThreadingWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class TerminalResponder:
    """Adapt authenticated mailbox messages to Unified Brain capabilities."""

    def __init__(self, mailbox: TerminalMailbox, runtime, conversation: ConversationEngine | None = None):
        self.mailbox = mailbox
        self.runtime = runtime
        self.conversation = conversation or ConversationEngine()
        self.memory_context = ""
        # Resolve lazy conversation dependencies before the API starts accepting
        # messages. Missing Brain/knowledge modules must fail startup, never the
        # first owner message.
        try:
            _ = self.runtime.brain
            from .knowledge import KnowledgeStore as _KnowledgeStore  # noqa: F401
        except ImportError as exc:
            module_name = getattr(exc, "name", None)
            detail = f" (module={module_name!r})" if isinstance(module_name, str) else ""
            raise TerminalConfigurationError(
                f"DW conversation startup dependency check failed: {type(exc).__name__}{detail}."
            ) from exc
        recover = getattr(self.runtime, "recover_interrupted_tasks", None)
        self.startup_recovery = recover() if callable(recover) else []
        self._current_message_id: int | None = None
        self._stop = threading.Event()

    def _invoke_brain(self, capability: str, operation: str, **kwargs):
        result = self.runtime.brain.invoke(capability, operation, **kwargs)
        if not result.success:
            raise RuntimeError(result.reason or "Unified Brain operation was blocked.")
        return result.output

    def stream_handle(self, text: str):
        """Stream ordinary conversation output; preserve deterministic command handling."""
        command = text.strip().lower()
        if _is_standalone_greeting(text) or command.startswith("/") or command in {
            "help", "status", "health", "evolution status", "self-modification status",
            "memory verify", "brain cycle",
        }:
            yield self.handle(text)
            return
        # All ordinary messages must pass through the Unified Brain capability boundary.
        # Directly streaming ConversationEngine here bypassed Brain orchestration, knowledge
        # retrieval, policy checks, and any future registered conversation tools.
        # The current Terminal transport displays completed replies, so emit the Brain result
        # as one chunk until a Brain-native streaming operation is available.
        yield self.handle(text)

    def handle(self, text: str) -> str:
        command = text.strip().lower()
        if _is_standalone_greeting(text):
            return "Halo! Ada yang bisa saya bantu?"
        if command in {"/command", "/commands", "/help", "help"}:
            return (
                "Daftar perintah sistem DW:\\n"
                "/command atau /help — tampilkan daftar perintah ini\\n"
                "/status — status Brain, memori, repository, dan inference\\n"
                "/health — kesehatan runtime lokal\\n"
                "/evolution status — status gerbang evolusi\\n"
                "/self-modification status — status kemampuan rekayasa mandiri\\n"
                "/memory verify — verifikasi integritas riwayat memori\\n"
                "/remember kategori | sumber | isi — simpan memori atas instruksi eksplisit owner\\n"
                "/feedback helpful|too_long|unclear|incorrect|irrelevant — beri feedback jawaban terakhir\\n"
                "/recall kata kunci — cari memori\\n"
                "/forget ID — hapus memori berdasarkan ID\\n"
                "/brain cycle — jalankan siklus kontrol tanpa memulai eksekusi tugas\\n"
                "/github-repo owner/repo — baca metadata repository publik\\n"
                "/github-file owner/repo path/to/file — baca file publik\\n"
                "Pesan seperti \"cari informasi terbaru ... menggunakan web search\" menjalankan web search publik\\n"
                "Pesan tanpa awalan '/' diproses sebagai percakapan. Perintah '/' yang tidak dikenal ditolak; tidak diteruskan ke model."
            )
        if command in {"/evolution status", "evolution status"}:
            try:
                expected = self.runtime.config.repository.resolve(strict=True)
                import subprocess
                commit = subprocess.run(
                    ["git", "rev-parse", "HEAD"], cwd=expected,
                    capture_output=True, text=True, timeout=5, check=True, shell=False,
                ).stdout.strip()
                return json.dumps(self._invoke_brain("continuous_evolution", "evaluate_release_gate", expected_commit_sha=commit), ensure_ascii=False)
            except Exception as exc:
                return json.dumps({"status": "not_ready", "reason": type(exc).__name__}, ensure_ascii=False)
        if command in {"/health", "health"}:
            try:
                return json.dumps(self._invoke_brain("operations_readiness", "get_local_health"), ensure_ascii=False)
            except Exception as exc:
                return json.dumps({"overall_status": "degraded", "reason": type(exc).__name__}, ensure_ascii=False)
        if command in {"/status", "status"}:
            brain = self.runtime.brain
            orchestrator = getattr(brain, "orchestrator", None)
            health = orchestrator.health_report() if orchestrator else []
            capabilities = sorted(
                str(item.get("name")) for item in health
                if isinstance(item, dict) and item.get("healthy") is True
            )
            networking = self.runtime.networking_status() if hasattr(self.runtime, "networking_status") else {
                "research_available": False, "backend": "unavailable", "external_fallback": False,
            }
            return json.dumps({
                "worker": "DW",
                "brain_status": brain.status.value,
                "memory_events": self._invoke_brain("engineering_memory", "verify_history"),
                "repository": self.runtime.config.repository.name,
                "execution_runtime": {
                    "kind": "github_actions_ephemeral" if os.getenv("GITHUB_ACTIONS", "").lower() == "true" else "local_process",
                    "persistent_process": False,
                },
                "inference_runtime": self._invoke_brain("provider_inference", "get_inference_status"),
                "networking": networking,
                "capabilities": capabilities,
                "capability_operations": {
                    str(item.get("name")): list(item.get("bound_operations", []))
                    for item in health if isinstance(item, dict) and item.get("healthy") is True
                },
                "execution_started": False,
            }, ensure_ascii=False)
        if command in {"/self-modification status", "self-modification status"}:
            try:
                return json.dumps(
                    self._invoke_brain("native_engineering", "inspect"),
                    ensure_ascii=False,
                )
            except (RuntimeError, ValueError, PermissionError) as exc:
                return json.dumps({"status": "blocked", "reason": str(exc)[:240]}, ensure_ascii=False)
        if command in {"/memory verify", "memory verify"}:
            return json.dumps({
                "integrity": "ok",
                "events": self._invoke_brain("engineering_memory", "verify_history"),
            }, ensure_ascii=False)
        if command in {"/brain cycle", "brain cycle"}:
            try:
                result = self._invoke_brain("control_cycle", "run_control_cycle")
            except (RuntimeError, ValueError, PermissionError) as exc:
                return f"Siklus Brain tidak dijalankan: {str(exc)[:240]}"
            return json.dumps({
                "status": result["status"],
                "decision": result["decision"],
                "unresolved_tasks": result["reconciled_state"]["unresolved_tasks"],
                "blocked_tasks": result["reconciled_state"]["blocked_tasks"],
                "execution_started": False,
            }, ensure_ascii=False)
        if command.startswith("/remember "):
            payload = text.strip()[len("/remember "):]
            parts = [part.strip() for part in payload.split("|", 2)]
            if len(parts) != 3:
                return "Format: /remember kategori | sumber/provenance | isi. Perintah ini menyimpan isi dengan persetujuan eksplisit pemilik."
            try:
                item_id = self._invoke_brain(
                    "knowledge_memory", "remember_knowledge",
                    content=parts[2], category=parts[0], provenance=parts[1],
                    owner_consented=True,
                )
            except (ValueError, PermissionError, OSError, RuntimeError) as exc:
                return f"Memori tidak disimpan: {str(exc)[:240]}"
            return f"Memori tersimpan. ID: {item_id}"
        if command.startswith("/recall "):
            query = text.strip()[len("/recall "):].strip()
            try:
                items = self._invoke_brain("knowledge_memory", "recall_knowledge", query=query, limit=5)
            except (ValueError, PermissionError, OSError, RuntimeError, sqlite3.Error) as exc:
                return f"Pencarian memori gagal: {str(exc)[:240]}"
            if not items:
                return "Tidak ada memori yang cocok."
            return "\n\n".join(
                f"[{item['id']}] ({item['category']}; sumber: {item['provenance']})\n{item['content'][:1200]}"
                for item in items
            )[:3500]
        if command.startswith("/feedback "):
            rating = command[len("/feedback "):].strip()
            allowed_ratings = {"helpful", "too_long", "unclear", "incorrect", "irrelevant"}
            if rating not in allowed_ratings:
                return "Format: /feedback helpful|too_long|unclear|incorrect|irrelevant"
            previous = self.mailbox.latest_reply()
            if not previous:
                return "Belum ada balasan DW yang bisa dinilai."
            import hashlib
            response_digest = hashlib.sha256(previous["text"].encode("utf-8")).hexdigest()
            source = previous.get("client_message_id", "")
            target = re.fullmatch(r"reply:([1-9][0-9]{0,15})", source) if isinstance(source, str) else None
            gateway_ready = (hasattr(self.runtime, "networking_status") and self.runtime.networking_status().get("research_available") is True)
            if target and gateway_ready and hasattr(self.runtime, "record_conversation_feedback"):
                try:
                    self.runtime.record_conversation_feedback(
                        int(target.group(1)), rating, response_digest, len(previous["text"])
                    )
                    self.runtime.memory.append("conversation_feedback", {
                        "rating": rating, "response_sha256": response_digest,
                        "response_chars": len(previous["text"]), "persisted": True,
                    })
                    return "Feedback tersimpan. Saya akan menyesuaikan gaya dan memeriksa fakta dengan lebih cermat."
                except (OSError, RuntimeError, ValueError, PermissionError):
                    return "Feedback belum tersimpan ke memori bersama; gateway belum dapat dijangkau."
            self.runtime.memory.append("conversation_feedback", {
                "rating": rating, "response_sha256": response_digest,
                "response_chars": len(previous["text"]), "persisted": False,
            })
            return "Feedback dicatat di memori lokal proses ini."

        if command.startswith("/forget "):
            item_id = text.strip()[len("/forget "):].strip()
            try:
                deleted = self._invoke_brain("knowledge_memory", "forget_knowledge", item_id=item_id)
            except (ValueError, PermissionError, OSError, RuntimeError) as exc:
                return f"Penghapusan memori gagal: {str(exc)[:240]}"
            return "Memori dihapus dari penyimpanan aktif." if deleted else "ID memori tidak ditemukan."
        # Explicit public read-only tools run inside the same TerminalResponder used by
        # the ephemeral GitHub Actions runner. Tool requests never fall through as claims.
        from .terminal_tools import execute_terminal_tool
        tool_reply = execute_terminal_tool(self.runtime, text, message_id=self._current_message_id)
        if tool_reply is not None:
            return tool_reply
        if command.startswith("/"):
            name = command.split(maxsplit=1)[0]
            return f"Perintah tidak dikenal: {name}. Kirim /command untuk melihat daftar perintah yang tersedia."
        # Route free-form conversation through the Brain capability boundary.
        # The mailbox owns durable turn history; the engineering journal stores hashes only.
        result = self.runtime.brain.invoke(
            "conversation",
            "reply_to_message",
            mailbox=self.mailbox,
            message=text,
            conversation=self.conversation,
            memory_context=self.memory_context,
        )
        if not result.success:
            return (result.reason or "DW belum dapat menyusun balasan percakapan melalui runtime yang tersedia.")[:4000]
        if not isinstance(result.output, str):
            return "DW runtime menghasilkan balasan dengan format yang tidak valid."
        return result.output

    def process_pending(self) -> int:
        processed = 0
        for item in self.mailbox.pending():
            # Recover an already-persisted reply after a crash between reply
            # insertion and source-message status update; do not infer twice.
            existing = self.mailbox.existing_reply(item["id"])
            if existing is not None:
                self.mailbox.mark_processed(item["id"])
                processed += 1
                continue
            try:
                reply = self.handle(item["text"])
            except Exception as exc:
                # Return an actionable type-only diagnostic; never echo exception
                # text that may contain owner input, file paths, or provider data.
                reply = (
                    f"DW pemrosesan internal gagal ({type(exc).__name__}). "
                    "Tidak ada tugas yang dijalankan. Periksa /status dan coba lagi setelah kendala diperbaiki."
                )
            self.mailbox.send_from_dw(f"reply:{item['id']}", reply)
            self.mailbox.mark_processed(item["id"])
            processed += 1
        return processed

    def run(self, interval: float = 1.0) -> None:
        while not self._stop.is_set():
            try:
                self.process_pending()
            except (OSError, sqlite3.Error):
                # Do not leak message contents or credentials into logs.
                pass
            self._stop.wait(interval)

    def stop(self) -> None:
        self._stop.set()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="dw-terminal")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("token", help="Generate a one-time owner token.")
    serve = sub.add_parser("serve", help="Start the local DW Terminal communication service.")
    serve.add_argument("--root", type=Path, default=Path.cwd())
    serve.add_argument("--db", type=Path, default=Path.home() / ".dw" / "terminal.sqlite3")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)

    if args.command == "token":
        print(secrets.token_urlsafe(48))
        return 0

    token = os.environ.get("DW_TERMINAL_OWNER_TOKEN", "")
    mailbox = TerminalMailbox(args.db)
    os.environ.setdefault("DW_TERMINAL_DATABASE", str(args.db.expanduser()))
    app = create_app(mailbox, token)
    from .runtime import Runtime, RuntimeConfig
    memory_path = Path.home() / ".dw" / "terminal-engineering-memory.sqlite3"
    runtime = Runtime(RuntimeConfig(args.root.resolve(), memory_path))
    responder = TerminalResponder(mailbox, runtime)
    worker = threading.Thread(target=responder.run, name="dw-terminal-responder", daemon=True)
    worker.start()
    if args.host not in {"127.0.0.1", "::1", "localhost"}:
        raise SystemExit("Refusing a non-loopback HTTP bind. Use a trusted local HTTPS reverse proxy.")
    try:
        with make_server(args.host, args.port, app, server_class=_ThreadingWSGIServer) as server:
            print(f"DW Terminal API listening on {args.host}:{args.port}")
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        responder.stop()
        worker.join(timeout=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
