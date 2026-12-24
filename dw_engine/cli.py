"""Minimal operator CLI for discovery and memory integrity inspection."""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import os
import sqlite3
from pathlib import Path
from urllib.parse import quote

from .memory import EngineeringMemory, MemoryIntegrityError
from .memory_outbox import MemorySyncOutbox, OutboxConflictError
from .memory_sync import MemorySync
from .memory_sync_client import MemorySyncClient, SyncClientError, SyncHTTPError
from .repository import inspect_repository
from .runtime import Runtime, RuntimeConfig
from .toolchains import toolchains_as_dict
from llm_provider import local_runtime_status, probe_local_runtime


def _read_only_memory_sync_status(
    db_path: Path,
    installation_id: str | None,
    configured: bool,
) -> dict:
    """Inspect local sync state without creating or migrating a database."""
    path = Path(db_path).expanduser()
    result = {
        "sync_configured": configured,
        "local_memory_integrity": "not_initialized",
        "memory_events": 0,
        "outbox_pending": 0,
        "outbox_uploaded": 0,
        "download_cursor": 0,
        "tombstone_reconciled_through_server_sequence": 0,
        "quarantined": 0,
        "open_conflicts": 0,
    }
    if path.is_symlink():
        result["local_memory_integrity"] = "failed"
        result["error"] = "unsafe_database_path"
        return result
    if not path.is_file():
        return result
    uri = "file:" + quote(str(path.resolve()), safe="/") + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
            db.execute("PRAGMA query_only=ON")
            tables = {
                row[0] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "events" in tables:
                rows = db.execute(
                    "SELECT ts,kind,payload,previous_hash,event_hash FROM events ORDER BY seq"
                ).fetchall()
                previous = "0" * 64
                valid = True
                for timestamp, kind, payload, stored_previous, stored_digest in rows:
                    expected = hashlib.sha256(
                        f"{previous}\n{timestamp:.6f}\n{kind}\n{payload}".encode("utf-8")
                    ).hexdigest()
                    if stored_previous != previous or stored_digest != expected:
                        valid = False
                        break
                    previous = stored_digest
                result["memory_events"] = len(rows)
                result["local_memory_integrity"] = "ok" if valid else "failed"
            if "sync_outbox" in tables:
                counts = dict(db.execute(
                    "SELECT state,COUNT(*) FROM sync_outbox GROUP BY state"
                ).fetchall())
                result["outbox_pending"] = counts.get("pending", 0)
                result["outbox_uploaded"] = counts.get("uploaded", 0)
            if "sync_cursors" in tables and installation_id:
                row = db.execute(
                    "SELECT download_cursor FROM sync_cursors WHERE installation_id=?",
                    (installation_id,),
                ).fetchone()
                if row:
                    result["download_cursor"] = row[0]
            if "sync_tombstone_acknowledgements" in tables and installation_id:
                row = db.execute(
                    "SELECT through_server_sequence FROM sync_tombstone_acknowledgements WHERE installation_id=?",
                    (installation_id,),
                ).fetchone()
                if row:
                    result["tombstone_reconciled_through_server_sequence"] = row[0]
            if "sync_quarantine" in tables:
                result["quarantined"] = db.execute(
                    "SELECT COUNT(*) FROM sync_quarantine"
                ).fetchone()[0]
            if "sync_conflicts" in tables:
                result["open_conflicts"] = db.execute(
                    "SELECT COUNT(*) FROM sync_conflicts WHERE status='open'"
                ).fetchone()[0]
    except (sqlite3.Error, OSError, ValueError):
        result["local_memory_integrity"] = "failed"
    return result


def _sync_configuration(
    installation_id: str | None,
) -> tuple[str | None, str | None, str | None]:
    endpoint = os.environ.get("DW_MEMORY_GATEWAY_URL")
    token = os.environ.get("DW_MEMORY_INSTALLATION_TOKEN")
    selected_id = installation_id or os.environ.get("DW_MEMORY_INSTALLATION_ID")
    return endpoint, token, selected_id


def main(argv=None, *, client_factory=MemorySyncClient):
    parser = argparse.ArgumentParser(prog="dw")
    sub = parser.add_subparsers(dest="command", required=True)

    discover = sub.add_parser("discover")
    discover.add_argument("--root", type=Path, default=Path.cwd())
    discover.add_argument("--max-files", type=int, default=20000)

    verify = sub.add_parser("verify-memory")
    verify.add_argument("--db", type=Path, default=Path(".dw/memory.sqlite"))

    identity = sub.add_parser("identity")
    identity.add_argument("--root", type=Path, default=Path.cwd())
    identity.add_argument("--db", type=Path, default=Path(".dw/engineering-memory.sqlite"))

    inference = sub.add_parser("inference", help="Inspect or explicitly probe the local loopback inference runtime.")
    inference_sub = inference.add_subparsers(dest="inference_command", required=True)
    inference_sub.add_parser("status", help="Read configuration only; do not make a network request.")
    inference_sub.add_parser("probe", help="Send one bounded test prompt to the configured loopback model.")

    memory_sync = sub.add_parser("memory-sync")
    sync_sub = memory_sync.add_subparsers(dest="memory_sync_command", required=True)

    sync_status = sync_sub.add_parser("status")
    sync_status.add_argument("--db", type=Path, default=Path(".dw/memory.sqlite"))
    sync_status.add_argument("--installation-id", default=None)

    sync_run = sync_sub.add_parser("run")
    sync_run.add_argument("--db", type=Path, default=Path(".dw/memory.sqlite"))
    sync_run.add_argument("--installation-id", default=None)
    sync_run.add_argument("--dry-run", action="store_true")
    sync_run.add_argument("--batch-size", type=int, default=100)
    sync_run.add_argument("--page-size", type=int, default=50)
    sync_run.add_argument("--max-download-pages", type=int, default=10)

    sync_reconcile = sync_sub.add_parser("reconcile-tombstone")
    sync_reconcile.add_argument("--db", type=Path, default=Path(".dw/memory.sqlite"))
    sync_reconcile.add_argument("--installation-id", default=None)
    sync_reconcile.add_argument("--confirm-cutoff", type=int, required=True)

    args = parser.parse_args(argv)

    if args.command == "inference":
        result = local_runtime_status() if args.inference_command == "status" else probe_local_runtime()
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if args.inference_command == "status":
            return 0
        return 0 if result.get("process_health") == "pass" else 2

    if args.command == "memory-sync":
        endpoint, token, installation_id = _sync_configuration(args.installation_id)
        configured = bool(endpoint and token and installation_id)

        if args.memory_sync_command == "status":
            result = _read_only_memory_sync_status(args.db, installation_id, configured)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0

        if args.memory_sync_command == "reconcile-tombstone":
            missing = [
                name for name, value in (
                    ("DW_MEMORY_GATEWAY_URL", endpoint),
                    ("DW_MEMORY_INSTALLATION_TOKEN", token),
                    ("DW_MEMORY_INSTALLATION_ID", installation_id),
                ) if not value
            ]
            if missing:
                print(json.dumps({"error": "missing_sync_configuration", "required": missing}))
                return 2
            if args.confirm_cutoff < 1:
                print(json.dumps({"error": "invalid_tombstone_confirmation"}))
                return 2
            try:
                client = client_factory(endpoint, token)
                if isinstance(client, MemorySyncClient):
                    client.set_installation_id(installation_id)
                state = client.sync_state()
                server_cutoff = state["tombstone_through_server_sequence"]
                if server_cutoff != args.confirm_cutoff:
                    print(json.dumps({
                        "error": "tombstone_confirmation_mismatch",
                        "server_cutoff": server_cutoff,
                        "confirmed_cutoff": args.confirm_cutoff,
                    }, indent=2))
                    return 2
                memory = EngineeringMemory(args.db)
                outbox = MemorySyncOutbox(memory)
                result = outbox.reconcile_tombstone(
                    installation_id, through_server_sequence=server_cutoff
                )
                print(json.dumps({
                    "ok": True,
                    "reconciliation": result,
                    "history_physically_deleted": False,
                    "note": "Tombstoned sync events are excluded from active downloaded events; append-only audit history is retained.",
                }, indent=2, ensure_ascii=False))
                return 0
            except SyncHTTPError as exc:
                print(json.dumps({"error": "memory_sync_failed", "status_code": exc.status_code}))
                return 2
            except (SyncClientError, MemoryIntegrityError, OutboxConflictError, ValueError, OSError, sqlite3.Error) as exc:
                print(json.dumps({"error": "memory_sync_failed", "reason": type(exc).__name__}))
                return 2

        if args.dry_run:
            result = _read_only_memory_sync_status(args.db, installation_id, configured)
            print(json.dumps({
                "dry_run": True,
                "sync_configured": configured,
                "would_upload": result["outbox_pending"],
                "download_cursor": result["download_cursor"],
                "local_memory_integrity": result["local_memory_integrity"],
            }, indent=2, ensure_ascii=False))
            return 0

        missing = [
            name for name, value in (
                ("DW_MEMORY_GATEWAY_URL", endpoint),
                ("DW_MEMORY_INSTALLATION_TOKEN", token),
                ("DW_MEMORY_INSTALLATION_ID", installation_id),
            ) if not value
        ]
        if missing:
            print(json.dumps({
                "error": "missing_sync_configuration",
                "required": missing,
            }))
            return 2

        try:
            memory = EngineeringMemory(args.db)
            outbox = MemorySyncOutbox(memory)
            client = client_factory(endpoint, token)
            if isinstance(client, MemorySyncClient):
                client.set_installation_id(installation_id)
            sync = MemorySync(
                outbox,
                client,
                installation_id=installation_id,
                batch_size=args.batch_size,
                page_size=args.page_size,
                max_download_pages=args.max_download_pages,
            )
            summary = sync.run_once()
            reconciliation_required = summary["tombstone_reconciliation_required"]
            print(json.dumps({
                "ok": not reconciliation_required,
                "uploaded": summary["uploaded"],
                "rejected": summary["rejected"],
                "downloaded": summary["downloaded"],
                "download_cursor": summary["download_cursor"],
                "more_downloads_available": summary["more_downloads_available"],
                "quarantined": summary["quarantined"],
                "conflicts": len(summary["conflicts"]),
                "tombstone_through_server_sequence": summary["tombstone_through_server_sequence"],
                "tombstone_reconciliation_required": reconciliation_required,
            }, indent=2, ensure_ascii=False))
            return 2 if reconciliation_required else 0
        except SyncHTTPError as exc:
            print(json.dumps({
                "error": "memory_sync_failed",
                "status_code": exc.status_code,
            }))
            return 2
        except (
            SyncClientError,
            MemoryIntegrityError,
            OutboxConflictError,
            ValueError,
            OSError,
            sqlite3.Error,
        ) as exc:
            print(json.dumps({
                "error": "memory_sync_failed",
                "reason": type(exc).__name__,
            }))
            return 2

    if args.command == "identity":
        db_path = args.db if args.db.is_absolute() else args.root / args.db
        runtime = Runtime(RuntimeConfig(args.root.resolve(), db_path))
        print(json.dumps({
            "identity": runtime.identity,
            "fingerprint": runtime.identity_fingerprint,
            "memory_integrity": "ok",
            "memory_events": runtime.memory.verify(),
        }, indent=2, ensure_ascii=False))
        return 0

    if args.command == "discover":
        inventory = inspect_repository(args.root, max_files=args.max_files)
        print(json.dumps({
            "inventory": inventory.to_dict(),
            "toolchains": toolchains_as_dict(args.root),
        }, indent=2, ensure_ascii=False))
        return 0

    count = EngineeringMemory(args.db).verify()
    print(json.dumps({"integrity": "ok", "events": count}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
