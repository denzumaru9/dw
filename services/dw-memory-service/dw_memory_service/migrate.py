"""Explicit one-shot database migration command; never run on API startup."""
from __future__ import annotations

import json
from psycopg import Error as PsycopgError

from .db import MigrationError, apply_migrations, connect_database


def main() -> int:
    try:
        with connect_database() as connection:
            applied = apply_migrations(connection)
        print(json.dumps({"ok": True, "applied_migrations": applied}))
        return 0
    except (MigrationError, RuntimeError, OSError, PsycopgError):
        print(json.dumps({"ok": False, "error": "migration_failed"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
