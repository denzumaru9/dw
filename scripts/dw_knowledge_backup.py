"""Create or restore encrypted local DW knowledge backups.

Restore is a maintenance operation. Exercise it only with disposable synthetic
fixtures in the isolated tesdw repository until a separate owner-data procedure
is explicitly authorized.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from dw_engine.knowledge_backup import create_knowledge_backup, restore_knowledge_backup
from dw_engine.knowledge_key import load_configured_mek


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("--database", type=Path, required=True)
    create.add_argument("--output", type=Path, required=True)
    restore = commands.add_parser("restore")
    restore.add_argument("--input", type=Path, required=True)
    restore.add_argument("--target", type=Path, required=True)
    restore.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    mek = load_configured_mek()
    if args.command == "create":
        result = create_knowledge_backup(args.database, args.output, mek)
    else:
        result = restore_knowledge_backup(args.input, args.target, mek, overwrite=args.overwrite)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
