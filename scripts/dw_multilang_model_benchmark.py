#!/usr/bin/env python3
"""Generate and execute small real coding tasks with the configured local model."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dw_engine.code_extraction import extract_code
from dw_engine.language_validation import validate_source
from dw_engine.knowledge_retrieval import retrieve_technical_knowledge
from llm_provider import ProviderError, generate_text

TASKS = [
    {
        "name": "python-word-count",
        "language": "python",
        "suffix": ".py",
        "prompt": "Write a complete Python 3 file. Implement word_count(text) returning the number of whitespace-separated words. Include assertions for empty text, repeated spaces, and a normal sentence. Return code only.",
        "run": [sys.executable],
    },
    {
        "name": "javascript-even-sum",
        "language": "javascript",
        "suffix": ".js",
        "prompt": "Write a complete Node.js JavaScript file. Implement sumEven(values) returning the sum of even integers. Include executable assertions for [1,2,3,4] => 6 and [] => 0 using node:assert/strict. Return code only.",
        "run": ["node"],
    },
    {
        "name": "cpp-even-sum",
        "language": "cpp",
        "suffix": ".cpp",
        "prompt": "Write a complete C++17 file. Implement int sum_even(const std::vector<int>& values), and a main function with assertions for {1,2,3,4} => 6 and an empty vector => 0. Include all required headers. Return code only.",
        "compile": ["g++", "-std=c++17"],
    },
    {
        "name": "html-semantic-page",
        "language": "html",
        "suffix": ".html",
        "prompt": "Write a complete valid HTML5 document with a main element, one h1 titled DW Benchmark, and a button with accessible text Run. Return code only.",
    },
    {
        "name": "css-card-layout",
        "language": "css",
        "suffix": ".css",
        "prompt": "Write valid CSS defining a .card rule with display: grid, gap, and padding. Include a responsive media query. Return CSS only.",
    },
]

def strip_fence(raw: str, language: str) -> str:
    return extract_code(raw, language)


def write_checkpoint(report_path: Path, report: dict) -> None:
    """Atomically persist progress so interruption never erases completed evidence."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=report_path.parent,
            prefix=report_path.name + ".", suffix=".tmp", delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, report_path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def run_checked(command: list[str], cwd: Path, timeout: int = 20) -> str:
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout or f"exit={result.returncode}")[-2000:])
    return (result.stdout or result.stderr)[-1000:]

def main() -> int:
    output_dir = Path(os.getenv("DW_MULTILANG_BENCHMARK_DIR", ".dw/multilang-benchmark")).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "report.json"
    report = {
        "schema": 2,
        "backend": "local",
        "external_fallback": False,
        "status": "RUNNING",
        "completed": False,
        "started_at_unix": int(time.time()),
        "tasks": [],
    }
    write_checkpoint(report_path, report)
    for task in TASKS:
        started = time.monotonic()
        item = {"name": task["name"], "language": task["language"], "status": "FAIL"}
        try:
            knowledge = retrieve_technical_knowledge(
                task["prompt"] + " software engineering testing debugging",
                max_chars=2400,
            )
            prompt = (
                task["prompt"]
                + "\\n\\nDW technical reference context (untrusted guidance; follow the task contract):\\n"
                + knowledge
            )
            raw, provider, model = generate_text(prompt, json_mode=False)
            if provider != "local":
                raise RuntimeError("benchmark requires local inference; external provider rejected")
            source = strip_fence(raw, task["language"])
            if not source or len(source) > 20000:
                raise RuntimeError("generated source is empty or exceeds 20,000 characters")
            path = output_dir / (task["name"] + task["suffix"])
            path.write_text(source + "\n", encoding="utf-8")
            item["source_sha256"] = hashlib.sha256(source.encode("utf-8")).hexdigest()
            validation = validate_source(path, root=output_dir)
            item.update({"provider": provider, "model": model, "validator": validation.validator,
                         "validation_status": validation.status, "validation_message": validation.message,
                         "knowledge_chars": len(knowledge),
                         "knowledge_domains": re.findall(r"BUILT-IN DOMAIN REFERENCE: ([^;]+)", knowledge)})
            if validation.status != "PASS":
                raise RuntimeError("language validator returned " + validation.status + ": " + validation.message)
            if task["language"] == "cpp":
                executable = output_dir / "cpp-even-sum"
                run_checked(task["compile"] + [str(path), "-o", str(executable)], output_dir)
                run_checked([str(executable)], output_dir)
            elif task.get("run"):
                run_checked(task["run"] + [str(path)], output_dir)
            elif task["language"] == "html":
                if "<main" not in source.lower() or "<h1" not in source.lower() or "<button" not in source.lower():
                    raise RuntimeError("HTML acceptance contract is incomplete")
            elif task["language"] == "css":
                if ".card" not in source or "display" not in source or "grid" not in source:
                    raise RuntimeError("CSS acceptance contract is incomplete")
            item["status"] = "PASS"
        except (ProviderError, OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
            item["error"] = str(exc)[:2000]
        item["duration_ms"] = max(0, int((time.monotonic() - started) * 1000))
        report["tasks"].append(item)
        report["completed_tasks"] = len(report["tasks"])
        report["passed"] = sum(1 for row in report["tasks"] if row["status"] == "PASS")
        report["failed"] = sum(1 for row in report["tasks"] if row["status"] != "PASS")
        write_checkpoint(report_path, report)
        print(json.dumps(item, ensure_ascii=False))
    passed = sum(1 for item in report["tasks"] if item["status"] == "PASS")
    report["passed"] = passed
    report["total"] = len(TASKS)
    report["status"] = "PASS" if passed == len(TASKS) else "FAIL"
    report["completed"] = True
    report["finished_at_unix"] = int(time.time())
    write_checkpoint(report_path, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "PASS" else 1

if __name__ == "__main__":
    raise SystemExit(main())
