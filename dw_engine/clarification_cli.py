"""CLI for inspecting and answering DW clarification requests."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .clarification import read_request, save_answer, consume_answer


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="dw-clarification")
    sub = parser.add_subparsers(dest="command", required=True)
    show = sub.add_parser("show", help="Print the current pending DW question.")
    show.add_argument("--request", type=Path, default=Path(".dw/clarification-request.json"))
    answer = sub.add_parser("answer", help="Bind an answer to the current DW question.")
    answer.add_argument("--text", required=True)
    answer.add_argument("--request", type=Path, default=Path(".dw/clarification-request.json"))
    answer.add_argument("--output", type=Path, default=Path(".dw/clarification-answer.json"))
    check = sub.add_parser("check-answer", help="Print an answer only if it matches the current question.")
    check.add_argument("--request", type=Path, default=Path(".dw/clarification-request.json"))
    check.add_argument("--answer", type=Path, default=Path(".dw/clarification-answer.json"))
    args = parser.parse_args(argv)
    if args.command == "show":
        result = read_request(args.request)
    elif args.command == "answer":
        result = save_answer(args.text, request_path=args.request, output_path=args.output)
    else:
        value = consume_answer(request_path=args.request, answer_path=args.answer)
        result = {"status": "ANSWER_AVAILABLE" if value else "NO_MATCHING_ANSWER", "answer": value}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
