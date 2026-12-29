#!/usr/bin/env python3
"""Run paired DW-native vs local Qwen coding benchmarks with sandboxed oracles.

Qwen inference is restricted to a loopback OpenAI-compatible endpoint. No
remote provider, paid API, shell execution, or unsandboxed code execution is used.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dw_engine.brain.orchestration import CapabilityResult
from dw_engine.native_engine import BenchmarkSuite
from dw_engine.native_experiments import run_debug_experiment
from dw_engine.native_sandbox import SandboxError
from dw_engine.runtime import Runtime, RuntimeConfig


def _commit_sha(root: Path) -> str:
    supplied = os.environ.get("DW_BENCHMARK_COMMIT_SHA", "").strip()
    if supplied:
        if not re.fullmatch(r"[0-9a-f]{40}", supplied):
            raise ValueError("DW_BENCHMARK_COMMIT_SHA must be a full lowercase SHA")
        return supplied
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
        text=True, timeout=10, check=True,
    )
    value = result.stdout.strip()
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError("could not resolve a full repository commit SHA")
    return value


def _loopback_endpoint(value: str) -> str:
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Qwen endpoint must be an HTTP(S) URL")
    host = parsed.hostname.lower()
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = host == "localhost"
    if not loopback:
        raise ValueError("Qwen inference is restricted to localhost/loopback; remote endpoints are denied")
    if parsed.username or parsed.password or parsed.fragment:
        raise ValueError("endpoint credentials and fragments must not be embedded in the URL")
    return value


def _qwen_source(endpoint: str, model_id: str, request: str, api_key: str | None) -> str:
    prompt = (
        "Implement the requested Python function. Return only valid Python source code, "
        "with exactly the requested function name. Do not use imports, filesystem access, "
        "network access, subprocesses, eval, or exec.\n\nTask: " + request
    )
    payload = json.dumps({
        "model": model_id,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": 500,
    }).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    req = urllib.request.Request(endpoint, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            data = json.loads(response.read(1_000_000).decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise RuntimeError("local Qwen inference failed: " + type(exc).__name__) from exc
    try:
        source = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("Qwen endpoint returned an unsupported response shape") from exc
    if not isinstance(source, str) or not source.strip() or len(source) > 32000:
        raise RuntimeError("Qwen returned empty or oversized source")
    fenced = re.fullmatch(r"\s*```(?:python)?\s*(.*?)\s*```\s*", source, re.S | re.I)
    return fenced.group(1) if fenced else source


def _oracle_command(function_name: str, cases: list[dict]) -> list[str]:
    encoded_cases = json.dumps(cases, ensure_ascii=False, separators=(",", ":"))
    script = (
        "import json,sys;sys.path.insert(0,'/workspace');import solution;"
        f"cases=json.loads({json.dumps(encoded_cases)});fn=getattr(solution,{json.dumps(function_name)});"
        "[(lambda got,expected: (_ for _ in ()).throw(AssertionError((got,expected))) "
        "if got!=expected else None)(fn(*case['args']),case['expected']) for case in cases];"
        "print('PASS',len(cases))"
    )
    return ["python3", "-I", "-c", script]


def run_track(suite_path: Path, track: str, output: Path, endpoint: str | None, model_id: str | None) -> dict:
    payload = json.loads(suite_path.read_text(encoding="utf-8"))
    suite = BenchmarkSuite.from_dict(payload)
    tasks = payload["tasks"]
    commit_sha = _commit_sha(ROOT)
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    evidence_dir = output.parent / (output.stem + "_evidence")
    results = []
    runtime = None
    runtime_temp = None
    if track == "qwen_only":
        if not endpoint or not model_id:
            raise ValueError("Qwen track requires --qwen-endpoint and --model-id")
        endpoint = _loopback_endpoint(endpoint)

    # Probe the exact sandbox path before spending time on DW/Qwen generation.
    # A blocked host must not trigger 12 unnecessary model generations.
    preflight = None
    preflight_blocker = None
    try:
        with tempfile.TemporaryDirectory(prefix="dw-benchmark-preflight-") as directory:
            preflight = run_debug_experiment(
                "sandbox-preflight", commit_sha,
                ["python3", "-I", "-c", "print('DW_SANDBOX_PREFLIGHT_OK')"],
                Path(directory), evidence_dir,
            )
        preflight_payload = json.loads(Path(preflight["evidence_path"]).read_text(encoding="utf-8"))
        preflight_stderr = preflight_payload.get("stderr", "")
        namespace_denied = any(marker in preflight_stderr for marker in (
            "Creating new namespace failed: Resource temporarily unavailable",
            "Creating new namespace failed: Operation not permitted",
        ))
        if preflight["record"]["status"] != "passed":
            preflight_blocker = (
                "sandbox_namespace_unavailable" if namespace_denied
                else "sandbox_preflight_failed"
            )
    except SandboxError as exc:
        preflight_blocker = "sandbox_backend_unavailable"
        preflight = {"error": type(exc).__name__}

    if preflight_blocker is None and track == "dw_native":
        runtime_temp = tempfile.TemporaryDirectory(prefix="dw-benchmark-runtime-")
        runtime = Runtime(RuntimeConfig(ROOT, Path(runtime_temp.name) / "engineering-memory.sqlite3"))

    try:
        for task in ([] if preflight_blocker else tasks):
            source = ""
            generation_error = None
            generation_started = time.monotonic()
            if track == "dw_native":
                result = runtime.brain.orchestrator.invoke(
                    "native_engineering", "prepare_engineering",
                    request=task["request"], original_content="",
                    expected_source_commit_sha=commit_sha,
                    expected_base_sha256=hashlib.sha256(b"").hexdigest(),
                    task_id="benchmark-" + task["id"],
                )
                if result.success:
                    source = result.output.get("draft", {}).get("generated_source") or ""
                    if not source:
                        generation_error = result.output.get("draft", {}).get("reason", "DW returned no source")
                else:
                    generation_error = result.reason
            else:
                try:
                    source = _qwen_source(endpoint, model_id, task["request"], os.environ.get("DW_QWEN_API_KEY"))
                except RuntimeError as exc:
                    generation_error = str(exc)
            generation_seconds = round(time.monotonic() - generation_started, 6)

            with tempfile.TemporaryDirectory(prefix="dw-benchmark-task-") as directory:
                workspace = Path(directory)
                # The hardened Docker backend runs as an unprivileged UID;
                # expose only this ephemeral task directory for read access.
                workspace.chmod(0o755)
                (workspace / "solution.py").write_text(source or "# generation failed\n", encoding="utf-8")
                command = _oracle_command(task["function"], task["tests"])
                experiment = run_debug_experiment(
                    task["id"], commit_sha, command, workspace, evidence_dir,
                )
            record = experiment["record"]
            evidence_payload = json.loads(Path(experiment["evidence_path"]).read_text(encoding="utf-8"))
            stderr = evidence_payload.get("stderr", "")
            namespace_denied = any(marker in stderr for marker in (
                "Creating new namespace failed: Resource temporarily unavailable",
                "Creating new namespace failed: Operation not permitted",
            ))
            sandbox_status = "environment_blocked" if namespace_denied else record["status"]
            passed = generation_error is None and sandbox_status == "passed"
            result_status = (
                "generation_failed" if generation_error is not None
                else "environment_blocked" if namespace_denied
                else "passed" if passed else "failed"
            )
            results.append({
                "task_id": task["id"],
                "status": result_status,
                "passed": passed,
                "evidence": "sha256:" + experiment["evidence_sha256"],
                "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
                "generation_error": generation_error,
                "experiment_id": record["experiment_id"],
                "sandbox_status": sandbox_status,
            })
    finally:
        if runtime_temp is not None:
            runtime_temp.cleanup()

    if preflight_blocker:
        preflight_evidence = (
            "sha256:" + preflight["evidence_sha256"] if preflight and "evidence_sha256" in preflight
            else "unavailable:sandbox-preflight"
        )
        preflight_id = (
            preflight["record"]["experiment_id"] if preflight and "record" in preflight
            else "sandbox-preflight-unavailable"
        )
        results = [{
            "task_id": task["id"],
            "status": "environment_blocked",
            "passed": False,
            "evidence": preflight_evidence,
            "source_sha256": hashlib.sha256(b"").hexdigest(),
            "generation_error": None,
            "blocker": preflight_blocker,
            "experiment_id": preflight_id,
            "sandbox_status": "environment_blocked",
        } for task in tasks]

    # "completed" means every case was attempted and has evidence; correctness
    # belongs in the score, not in the run's execution-status field.
    bundle = {
        "suite_id": suite.suite_id,
        "suite_sha256": suite.suite_sha256,
        "track": track,
        "status": (
            "blocked" if any(row["status"] == "environment_blocked" for row in results)
            else "completed"
        ),
        "blockers": sorted({row["status"] for row in results if row["status"] not in {"passed"}}),
        "commit_sha": commit_sha,
        "config": ({
            "model_id": model_id,
            "model_digest": os.environ.get("DW_QWEN_MODEL_DIGEST"),
            "endpoint_host": urllib.parse.urlparse(endpoint).hostname,
            "temperature": 0,
            "max_tokens": 500,
        } if track == "qwen_only" else {"orchestration": "UnifiedBrain.native_engineering.prepare_engineering"}),
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "sandbox": (preflight.get("record", {}).get("backend", "unavailable") if preflight else "unavailable"),
        },
        "model_calls": track == "qwen_only",
        "network_access": track == "qwen_only",
        "sandbox_preflight": {
            "status": "blocked" if preflight_blocker else "passed",
            "blocker": preflight_blocker,
            "evidence": (
                "sha256:" + preflight["evidence_sha256"]
                if preflight and "evidence_sha256" in preflight else None
            ),
        },
        "results": results,
    }
    output.write_text(json.dumps(bundle, indent=2, sort_keys=True), encoding="utf-8")
    return bundle


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", type=Path, default=ROOT / "benchmarks/dw_native_coding_v1/suite.json")
    parser.add_argument("--track", choices=("dw_native", "qwen_only"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--qwen-endpoint", default=os.environ.get("DW_QWEN_CHAT_COMPLETIONS_URL"))
    parser.add_argument("--model-id", default=os.environ.get("DW_QWEN_MODEL_ID"))
    args = parser.parse_args()
    bundle = run_track(args.suite, args.track, args.output, args.qwen_endpoint, args.model_id)
    suite = BenchmarkSuite.from_dict(json.loads(args.suite.read_text(encoding="utf-8")))
    from dw_engine.native_engine import score_run_bundle
    print(json.dumps({"run_status": bundle["status"], "blockers": bundle["blockers"]}, indent=2, sort_keys=True))
    print("Run bundle:", args.output)
    if bundle["status"] == "blocked":
        print("Benchmark is BLOCKED by sandbox host capabilities; this is not a coding score.")
        return 0
    if bundle["status"] != "completed":
        return 2
    score = score_run_bundle(suite, bundle)
    print(json.dumps(score, indent=2, sort_keys=True))
    return 0 if score["passed"] == score["attempted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
