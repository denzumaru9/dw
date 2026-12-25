#!/usr/bin/env python3
"""Score frozen DW-native/Qwen result bundles; does not run inference or tests."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dw_engine.native_engine import BenchmarkSuite, score_run_bundle, compare_paired

def load(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", type=Path, required=True)
    parser.add_argument("--run", type=Path)
    parser.add_argument("--left", type=Path)
    parser.add_argument("--right", type=Path)
    args = parser.parse_args()
    suite = BenchmarkSuite.from_dict(load(args.suite))
    if args.run and not args.left and not args.right:
        result = score_run_bundle(suite, load(args.run))
    elif args.left and args.right and not args.run:
        left, right = load(args.left), load(args.right)
        left_score = score_run_bundle(suite, left)
        right_score = score_run_bundle(suite, right)
        result = {
            "left": left_score,
            "right": right_score,
            "paired": compare_paired(suite, left["results"], right["results"]),
        }
    else:
        parser.error("provide --run OR both --left and --right")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
