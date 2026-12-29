#!/usr/bin/env python3
"""Small bounded live Inferway smoke test; never prints credentials or prompts."""
import json
import os
import sys

# Running a script by path puts scripts/, not the repository root, on sys.path.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dw_engine.conversation import ConversationEngine, ConversationUnavailable
from llm_provider import ProviderError

if not os.environ.get("DW_INFERWAY_API_KEY"):
    raise SystemExit("DW_INFERWAY_API_KEY is not configured; no API request was sent.")
if os.environ.get("DW_CODING_PROVIDER") != "inferway":
    raise SystemExit("DW_CODING_PROVIDER must explicitly be inferway.")

report = {"provider": "inferway", "model": os.environ.get("DW_INFERWAY_MODEL"),
          "auth": "configured", "fallback": False, "non_streaming": "not_run",
          "streaming": "not_run", "passed": False}
try:
    class _EmptyMailbox:
        def list_history(self, after=0, limit=100):
            return []

    # Exercise the actual DW Core adapter, not only the raw HTTP transport.
    engine = ConversationEngine()
    mailbox = _EmptyMailbox()
    answer = engine.reply(mailbox, "Reply with exactly DW_INFERWAY_OK and nothing else.")
    if "DW_INFERWAY_OK" not in answer:
        raise RuntimeError("DW Core non-streaming response did not match expected marker.")
    report["non_streaming"] = "passed"
    chunks = list(engine.stream_reply(
        mailbox, "Reply with exactly DW_INFERWAY_STREAM_OK and nothing else."
    ))
    if not chunks or "DW_INFERWAY_STREAM_OK" not in "".join(chunks):
        raise RuntimeError("DW Core streaming response did not contain expected marker.")
    report["streaming"] = "passed"
    report["passed"] = True
except ConversationUnavailable as exc:
    cause = exc.__cause__
    report["error"] = str(cause)[:180] if isinstance(cause, ProviderError) else type(exc).__name__
except ProviderError as exc:
    report["error"] = str(exc)[:180]
except Exception as exc:
    report["error"] = type(exc).__name__
print(json.dumps(report, sort_keys=True))
if not report["passed"]:
    sys.exit(1)
