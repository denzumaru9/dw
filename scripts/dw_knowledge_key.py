"""Provision or inspect the local DW knowledge MEK without displaying it."""
from __future__ import annotations

import argparse

from dw_engine.knowledge_key import create_runtime_mek, load_runtime_mek


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("init", "check"))
    args = parser.parse_args()
    if args.command == "init":
        path = create_runtime_mek()
        print(f"MEK created with owner-only permissions: {path}")
    else:
        load_runtime_mek()
        print("MEK is present, owner-controlled, and has the expected format.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
