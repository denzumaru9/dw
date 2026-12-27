#!/usr/bin/env python3
"""Validate and compare paired DW-native and local Qwen benchmark bundles."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dw_engine.native_engine import BenchmarkSuite, compare_paired, score_run_bundle

def load(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", type=Path, default=ROOT / "benchmarks/dw_native_coding_v1/suite.json")
    parser.add_argument("--dw", type=Path, required=True)
    parser.add_argument("--qwen", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    suite = BenchmarkSuite.from_dict(load(args.suite))
    dw, qwen = load(args.dw), load(args.qwen)
    blockers = []
    if dw.get("track") != "dw_native": blockers.append("DW bundle track must be dw_native")
    if qwen.get("track") != "qwen_only": blockers.append("Qwen bundle track must be qwen_only")
    if dw.get("status") != "completed" or qwen.get("status") != "completed":
        blockers.append("both tracks must complete; blocked/partial runs are not scores")
    if dw.get("commit_sha") != qwen.get("commit_sha"): blockers.append("tracks do not use the same repository commit")
    if dw.get("suite_sha256") != qwen.get("suite_sha256") or dw.get("suite_sha256") != suite.suite_sha256:
        blockers.append("tracks do not use the same frozen suite hash")
    if dw.get("model_calls") is not False or dw.get("network_access") is not False:
        blockers.append("DW-native must prove model_calls=false and network_access=false")
    if qwen.get("model_calls") is not True or qwen.get("network_access") is not True:
        blockers.append("Qwen reference must record its local inference call")
    config = qwen.get("config") if isinstance(qwen.get("config"), dict) else {}
    if config.get("model_id") != "qwen2.5-coder:1.5b-instruct-q5_0":
        blockers.append("Qwen model identity differs from the preregistered 1.5B reference")
    if not isinstance(config.get("model_digest"), str) or not config["model_digest"].strip():
        blockers.append("Qwen model digest is missing")
    if blockers:
        report = {"benchmark":"DW_NATIVE_VS_QWEN_1_5B_PAIRED","status":"BLOCKED_NOT_SCORED",
                  "blockers":blockers,"parity_claim":"NOT_ESTABLISHED"}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
        print(json.dumps(report, indent=2, sort_keys=True))
        return 2
    dw_score, qwen_score = score_run_bundle(suite, dw), score_run_bundle(suite, qwen)
    paired = compare_paired(suite, dw["results"], qwen["results"])
    gaps = {}
    for category, qb in qwen_score["by_category"].items():
        db = dw_score["by_category"][category]
        gap = round(db["pass_rate"] - qb["pass_rate"], 6)
        gaps[category] = {"dw_native_pass_rate":db["pass_rate"],"qwen_1_5b_pass_rate":qb["pass_rate"],
                          "difference":gap,"within_five_percentage_points":gap >= -0.05}
    overall_gate = dw_score["pass_rate"] >= qwen_score["pass_rate"]
    stage_gate = all(row["within_five_percentage_points"] for row in gaps.values())
    met = overall_gate and stage_gate
    report = {
        "benchmark":"DW_NATIVE_VS_QWEN_1_5B_PAIRED","status":"SCORED",
        "commit_sha":dw["commit_sha"],"suite_id":suite.suite_id,"suite_sha256":suite.suite_sha256,
        "qwen_reference":{"model_id":config["model_id"],"model_digest":config["model_digest"],
                          "endpoint_host":config.get("endpoint_host")},
        "dw_native":dw_score,"qwen_1_5b":qwen_score,"paired_task_outcomes":paired,"stage_gaps":gaps,
        "acceptance_thresholds":{"dw_native_overall_at_least_qwen":overall_gate,
                                 "no_stage_more_than_five_percentage_points_below_qwen":stage_gate},
        "suite_threshold":"MET" if met else "NOT_MET",
        "parity_claim":"THRESHOLD_MET_FOR_THIS_PUBLIC_DEVELOPMENT_SUITE_ONLY" if met else "NOT_ESTABLISHED",
        "limitations":["12-task public development suite, not a hidden holdout.",
                       "Result applies only to this commit, model digest, environment and suite.",
                       "No general engineering or intelligence parity claim is supported.",
                       "DW-native is limited to its implemented deterministic capability subset."]
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if met else 1

if __name__ == "__main__":
    raise SystemExit(main())
