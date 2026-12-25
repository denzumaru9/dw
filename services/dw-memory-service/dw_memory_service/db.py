"""PostgreSQL connection and immutable migration runner."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Iterable

import psycopg
from psycopg import Connection


class DatabaseConfigurationError(RuntimeError):
    """Raised when the dedicated service database is not configured."""


class MigrationError(RuntimeError):
    """Raised when a migration is invalid or differs from an applied version."""


def connect_database(database_url: str | None = None) -> Connection:
    url = database_url or os.environ.get("DATABASE_URL")
    if not url:
        raise DatabaseConfigurationError("DATABASE_URL is required.")
    return psycopg.connect(
        url,
        connect_timeout=5,
        application_name="dw-memory-service",
        options="-c statement_timeout=5000 -c lock_timeout=3000",
    )


def _migration_files(directory: Path | None = None) -> Iterable[Path]:
    root = directory or Path(__file__).resolve().parents[1] / "migrations"
    if not root.is_dir():
        raise MigrationError("Migration directory is unavailable.")
    return sorted(root.glob("[0-9][0-9][0-9]_*.sql"))


def apply_migrations(
    connection: Connection,
    migrations_dir: Path | None = None,
) -> list[str]:
    """Apply ordered SQL migrations once and reject edits to applied files."""
    connection.execute(
        """CREATE TABLE IF NOT EXISTS dw_schema_migrations (
            version TEXT PRIMARY KEY,
            checksum CHAR(64) NOT NULL,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )"""
    )
    connection.commit()
    applied: list[str] = []
    for path in _migration_files(migrations_dir):
        version = path.stem
        raw = path.read_bytes()
        checksum = hashlib.sha256(raw).hexdigest()
        existing = connection.execute(
            "SELECT checksum FROM dw_schema_migrations WHERE version=%s",
            (version,),
        ).fetchone()
        connection.commit()
        if existing:
            if existing[0].strip() != checksum:
                raise MigrationError(f"Applied migration {version} has changed.")
            continue
        sql = raw.decode("utf-8")
        try:
            with connection.transaction():
                connection.execute(sql, prepare=False)
                connection.execute(
                    "INSERT INTO dw_schema_migrations(version,checksum) VALUES(%s,%s)",
                    (version, checksum),
                )
        except Exception as exc:
            raise MigrationError(f"Migration {version} failed.") from exc
        applied.append(version)
    return applied
