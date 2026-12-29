#!/usr/bin/env python3
"""Small bounded live Inferway smoke test; never prints credentials or prompts."""
import json
import os
import sys
from llm_provider import ProviderError, generate_text, generate_text_stream

if not os.environ.get("DW_INFERWAY_API_KEY"):
    raise SystemExit("DW_INFERWAY_API_KEY is not configured; no API request was sent.")
if os.environ.get("DW_CODING_PROVIDER") != "inferway":
    raise SystemExit("DW_CODING_PROVIDER must explicitly be inferway.")

report = {"provider": "inferway", "model": os.environ.get("DW_INFERWAY_MODEL"),
          "auth": "configured", "fallback": False, "non_streaming": "not_run",
          "streaming": "not_run", "passed": False}
try:
    answer, provider, model = generate_text(
        "Reply with exactly DW_INFERWAY_OK and nothing else.",
        env={**os.environ, "DW_MAX_OUTPUT_TOKENS": "32"},
    )
    if provider != "inferway" or model != report["model"] or "DW_INFERWAY_OK" not in answer:
        raise RuntimeError("Non-streaming response did not match expected model/provider marker.")
    report["non_streaming"] = "passed"
    chunks = list(generate_text_stream(
        "Reply with exactly DW_INFERWAY_STREAM_OK and nothing else.",
        env={**os.environ, "DW_MAX_OUTPUT_TOKENS": "32"},
        max_output_chars=128,
    ))
    if not chunks or "DW_INFERWAY_STREAM_OK" not in "".join(chunks):
        raise RuntimeError("Streaming response did not contain expected marker.")
    report["streaming"] = "passed"
    report["passed"] = True
except ProviderError as exc:
    report["error"] = str(exc)[:180]
except Exception as exc:
    report["error"] = type(exc).__name__
print(json.dumps(report, sort_keys=True))
if not report["passed"]:
    sys.exit(1)
