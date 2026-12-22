#!/usr/bin/env python3
"""Create an owner-controlled D1 installation seed without exposing the token in SQL."""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import secrets
import uuid
from pathlib import Path


IDENTIFIER = re.compile(r"^[A-Za-z0-9_-]{1,96}$")


def write_private(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        try:
            path.unlink(missing_ok=True)
        finally:
            raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-id", required=True, help="Stable owner identifier already assigned to this DW owner.")
    parser.add_argument("--installation-id", help="Optional installation identifier; generated if omitted.")
    parser.add_argument("--output-dir", type=Path, default=Path(".dw/enrollments"))
    parser.add_argument("--replace-existing", action="store_true", help="Rotate the token hash for an existing installation instead of inserting a new row.")
    args = parser.parse_args()

    owner_id = args.owner_id
    installation_id = args.installation_id or ("dw-" + uuid.uuid4().hex)
    if not IDENTIFIER.fullmatch(owner_id):
        parser.error("--owner-id must contain only letters, digits, underscores, or hyphens (1-96 chars).")
    if not IDENTIFIER.fullmatch(installation_id):
        parser.error("--installation-id must contain only letters, digits, underscores, or hyphens (1-96 chars).")

    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    base = args.output_dir / installation_id
    token_path = base.with_suffix(".token")
    env_path = base.with_suffix(".env")
    sql_path = base.with_suffix(".sql")

    if args.replace_existing:
        sql = (
            "UPDATE dw_installations\\n"
            f"SET token_sha256 = '{token_hash}', status = 'active', revoked_at = NULL\\n"
            f"WHERE installation_id = '{installation_id}' AND owner_id = '{owner_id}';\\n"
        )
    else:
        sql = (
            "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status)\\n"
            f"VALUES ('{installation_id}', '{owner_id}', '{token_hash}', 'active');\\n"
        )
    env_file = (
        f"DW_MEMORY_INSTALLATION_ID={installation_id}\n"
        f"DW_MEMORY_INSTALLATION_TOKEN={token}\n"
    )

    written: list[Path] = []
    try:
        write_private(token_path, token + "\n")
        written.append(token_path)
        write_private(env_path, env_file)
        written.append(env_path)
        write_private(sql_path, sql)
        written.append(sql_path)
    except FileExistsError:
        for path in written:
            path.unlink(missing_ok=True)
        parser.error("An enrollment file already exists; choose another installation ID or output directory.")
    except Exception:
        for path in written:
            path.unlink(missing_ok=True)
        raise

    print(f"installation_id={installation_id}")
    print(f"token_file={token_path}")
    print(f"environment_file={env_path}")
    print(f"sql_seed_file={sql_path}")
    print("The token is stored only in mode-0600 local files; it is not printed or written to the SQL seed.")
    print("Do not commit these files. Apply the SQL seed only after the DW D1 database is provisioned and verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
