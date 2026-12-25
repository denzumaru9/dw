#!/usr/bin/env python3
"""Run the frozen DW-native vs local-Qwen paired benchmark.

Qwen is an explicitly temporary comparator. It is called only through
llm_provider's validated loopback endpoint; no hosted inference is available.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dw_engine.native_engine import (  # noqa: E402
    BenchmarkSuite, compare_paired, enforce_native_mode, parse_task_spec,
    score_run_bundle,
)
from dw_engine.planning import PlanningError  # noqa: E402
from dw_engine.problem_analysis import ProblemRequirement, analyze_problem, analyze_problem_text  # noqa: E402
from llm_provider import generate_json, local_runtime_status  # noqa: E402

SUITE_PATH = Path(os.environ.get("DW_PAIRED_BENCHMARK_SUITE", str(ROOT / "benchmarks" / "dw_native_qwen_v2.json")))
if not SUITE_PATH.is_absolute():
    SUITE_PATH = ROOT / SUITE_PATH
OUTPUT_PATH = Path(os.environ.get("DW_PAIRED_BENCHMARK_OUTPUT", "dw-paired-benchmark.json"))


def requirements_for(case):
    return [
        ProblemRequirement(
            id=item["id"],
            title=item["title"],
            depends_on=tuple(item.get("depends_on", [])),
            conflicts_with=tuple(item.get("conflicts_with", [])),
        )
        for item in case["requirements"]
    ]


def native_result(case):
    expected = case["expected"]
    if case["kind"] == "intake":
        spec = parse_task_spec(case["prompt"])
        observed = {
            "intent": spec.intent,
            "target_paths": list(spec.target_paths),
            "write_permission": spec.write_permission,
        }
        passed = all(observed[key] == expected[key] for key in expected)
        return {"task_id": case["id"], "passed": passed,
                "evidence": "dw-native://parse-task-spec",
                "observed": observed}

    try:
        enforce_native_mode(model_call=False, network_access=False)
        if case["kind"] == "text_problem":
            result = analyze_problem_text(requirements_for(case), case["statements"])
            analysis = result.analysis
            observed = {
                "ready": analysis.ready,
                "ordered_task_ids": list(analysis.ordered_task_ids),
                "conflict_count": len(analysis.conflicts),
                "cycle_detected": False,
                "unparsed_statements": list(result.unparsed_statements),
            }
        else:
            result = analyze_problem(requirements_for(case))
            observed = {
                "ready": result.ready,
                "ordered_task_ids": list(result.ordered_task_ids),
                "conflict_count": len(result.conflicts),
                "cycle_detected": False,
            }
        passed = all(observed.get(key) == value for key, value in expected.items())
    except PlanningError:
        observed = {"cycle_detected": True}
        passed = expected.get("raises") == "PlanningError"
    return {"task_id": case["id"], "passed": bool(passed),
            "evidence": "dw-native://problem-analysis",
            "observed": observed}


def model_prompt(case):
    schema = (
        '{"intent":"code|conversation|ambiguous",'
        '"target_paths":["relative/path.ext"],"write_permission":false}'
        if case["kind"] == "intake" else
        ('{"ready":true,"ordered_task_ids":["id"],'
         '"conflict_count":0,"cycle_detected":false,"unparsed_statements":[]}'
         if case["kind"] == "text_problem" else
         '{"ready":true,"ordered_task_ids":["id"],'
         '"conflict_count":0,"cycle_detected":false}')
    )
    structured = ""
    if case.get("requirements"):
        structured = "\nTask IDs and labels (do not infer relations from these fields):\n" + json.dumps(
            case["requirements"], ensure_ascii=False, sort_keys=True
        )
    if case.get("statements"):
        structured += "\nNatural-language statements (extract only explicitly stated relations):\n" + json.dumps(
            case["statements"], ensure_ascii=False
        )
    return (
        "You are completing one benchmark case. Analyze the request and return "
        "only a JSON object matching the schema. Do not add repository/ prefixes "
        "or rewrite file paths: copy each path exactly as written in the request. "
        "For intake, use only the three listed intent values: code for explicit "
        "implementation, conversation for read-only analysis/review, ambiguous "
        "when intent is unclear. write_permission is true only for explicit "
        "implementation; otherwise false. For problem analysis, order tasks "
        "topologically and use alphabetical ordering for simultaneously-ready "
        "IDs; set cycle_detected true for dependency cycles. Set ready false when "
        "an explicit conflict exists or a dependency cycle prevents a valid plan; "
        "otherwise true. conflict_count counts only explicitly declared conflicts. "
        "For text_problem, extract only explicit relations from the statements; "
        "copy unsupported or ambiguous statements exactly into unparsed_statements. "
        "Never guess missing relations.\n"
        f"Request: {case['prompt']}{structured}\n"
        f"Required JSON schema: {schema}"
    )


def qwen_result(case):
    observed, backend, model = generate_json(model_prompt(case))
    if backend != "local":
        raise RuntimeError("benchmark refused a non-local inference backend")
    expected = case["expected"]
    keys = ("intent", "target_paths", "write_permission") if case["kind"] == "intake" else (
        tuple(key for key in expected if key != "raises")
        + (("cycle_detected",) if expected.get("raises") == "PlanningError" else ())
    )
    passed = all(observed.get(key) == (
        expected.get(key) if key != "cycle_detected" else True
    ) for key in keys)
    if case["kind"] != "intake" and expected.get("raises") != "PlanningError":
        passed = passed and observed.get("cycle_detected") is False
    evidence_hash = hashlib.sha256(
        json.dumps(observed, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return {
        "task_id": case["id"], "passed": bool(passed),
        "evidence": "local-qwen://sha256/" + evidence_hash,
        "observed": observed, "backend": backend, "model": model,
    }, model


def main():
    payload = json.loads(SUITE_PATH.read_text(encoding="utf-8"))
    suite = BenchmarkSuite.from_dict(payload)
    status = local_runtime_status()
    if status.get("configured") is not True:
        raise SystemExit("BLOCKED: explicitly configured loopback Qwen model is required.")
    model_id = os.environ.get("DW_LOCAL_MODEL", "").strip()
    if not model_id:
        raise SystemExit("BLOCKED: DW_LOCAL_MODEL is required.")

    native_rows = [native_result(case) for case in payload["tasks"]]
    qwen_rows = []
    for case in payload["tasks"]:
        row, actual_model = qwen_result(case)
        if actual_model != model_id:
            raise SystemExit("BLOCKED: model identity changed during the paired run.")
        qwen_rows.append(row)

    commit = os.environ.get("GITHUB_SHA", "")
    if len(commit) != 40:
        raise SystemExit("BLOCKED: GITHUB_SHA must identify the exact benchmark commit.")

    base = {
        "suite_id": suite.suite_id,
        "suite_sha256": suite.suite_sha256,
        "status": "completed",
        "commit_sha": commit,
        "network_access": False,
        "environment": {
            "external_ai_enabled": False,
            "inference_transport": "loopback_only",
            "external_network_access": False,
        },
    }
    native_bundle = {
        **base, "track": "dw_native", "config": {"mode": "native"},
        "model_calls": False, "results": native_rows,
    }
    qwen_bundle = {
        **base, "track": "qwen_only", "config": {"model_id": model_id},
        "model_calls": True, "results": qwen_rows,
    }
    native_score = score_run_bundle(suite, native_bundle)
    qwen_score = score_run_bundle(suite, qwen_bundle)
    paired = compare_paired(suite, native_rows, qwen_rows)
    report = {
        "schema_version": 1,
        "suite_id": suite.suite_id,
        "suite_sha256": suite.suite_sha256,
        "commit_sha": commit,
        "native": {"bundle": native_bundle, "score": native_score},
        "qwen": {"bundle": qwen_bundle, "score": qwen_score},
        "paired_comparison": paired,
        "limitations": [
            f"This {len(payload['tasks'])}-case frozen suite measures only its stated tasks.",
            "Held-out misses are capability gaps; conservative unparsed output is not semantic understanding.",
            "It does not establish general intelligence or unrestricted free-form reasoning; unsupported statements remain unparsed.",
            "Qwen is a temporary local comparator, not DW's identity or architecture.",
        ],
    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
", encoding="utf-8")
    print(json.dumps({
        "status": "PASS",
        "report": str(OUTPUT_PATH),
        "suite_sha256": suite.suite_sha256,
        "native": native_score,
        "qwen": qwen_score,
        "paired_comparison": paired,
        "model_id": model_id,
        "model_calls": len(qwen_rows),
        "external_network_access": False,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
