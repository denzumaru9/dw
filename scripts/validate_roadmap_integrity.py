#!/usr/bin/env python3
"""Validate Phase 0–9 roadmap status and Owner acceptance evidence invariants."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dw_engine.roadmap_integrity import validate_roadmap_files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="DW repository root (defaults to the parent of scripts/).",
    )
    args = parser.parse_args()
    report = validate_roadmap_files(args.root)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
