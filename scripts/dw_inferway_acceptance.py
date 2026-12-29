#!/usr/bin/env python3
"""Small bounded live Inferway smoke test; never prints credentials or model text."""
import json
import os
import sys

# Running a script by path puts scripts/, not the repository root, on sys.path.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dw_engine.conversation import ConversationEngine, ConversationUnavailable
from llm_provider import ProviderError

if not os.environ.get("INFERWAY_API_KEY"):
    raise SystemExit("INFERWAY_API_KEY is not configured; no API request was sent.")
if os.environ.get("DW_CODING_PROVIDER") != "inferway":
    raise SystemExit("DW_CODING_PROVIDER must explicitly be inferway.")

report = {
    "provider": "inferway",
    "model": os.environ.get("DW_INFERWAY_MODEL"),
    "auth": "configured",
    "fallback": False,
    "non_streaming": "not_run",
    "streaming": "not_run",
    "response_chars": 0,
    "stream_chars": 0,
    "stream_chunks": 0,
    "passed": False,
}
try:
    class _EmptyMailbox:
        def list_history(self, after=0, limit=100):
            return []

    # Exercise the actual DW Core adapter. Validate populated output rather
    # than exact wording: model phrasing is nondeterministic, but empty output
    # is always a transport/adapter failure.
    engine = ConversationEngine()
    mailbox = _EmptyMailbox()
    answer = engine.reply(mailbox, "Reply briefly with a confirmation.")
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError("DW Core non-streaming response was empty.")
    report["response_chars"] = len(answer.strip())
    report["non_streaming"] = "passed"

    chunks = [
        chunk for chunk in engine.stream_reply(
            mailbox, "Reply briefly with a streaming confirmation."
        )
        if isinstance(chunk, str)
    ]
    # Keep whitespace-only chunks: they may separate adjacent streamed words.
    streamed_text = "".join(chunks).strip()
    if not streamed_text:
        raise RuntimeError("DW Core streaming response was empty.")
    report["stream_chars"] = len(streamed_text)
    report["stream_chunks"] = len(chunks)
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
