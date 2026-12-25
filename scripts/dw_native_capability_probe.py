#!/usr/bin/env python3
"""Run the frozen DW-native public development capability probe without models or network."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dw_engine.native_engine import (
    BenchmarkSuite, EngineeringPlan, PlanStep, open_debugging_case,
    parse_task_spec, score_results, synthesize_python_function,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--suite", type=Path,
        default=ROOT / "benchmarks/dw_native_v1/suite.json",
    )
    args = parser.parse_args()
    suite = BenchmarkSuite.from_dict(json.loads(args.suite.read_text(encoding="utf-8")))
    outcomes: dict[str, bool] = {}

    spec = parse_task_spec(
        "Tolong buatkan fungsi Python di src/solver.py untuk mengurutkan data."
    )
    outcomes["intent-id-001"] = (
        spec.intent == "code" and spec.write_permission is True
        and spec.language == "python" and spec.target_paths == ("src/solver.py",)
    )

    review = parse_task_spec(
        "Review src/solver.py and explain the bug; do not modify the file."
    )
    outcomes["intent-en-002"] = review.write_permission is False

    constrained = parse_task_spec(
        "Implement Python di src/a.py; jangan ubah test; offline only; no new dependencies"
    )
    outcomes["constraint-003"] = (
        constrained.write_permission is True
        and {"no_test_edits", "offline_only", "no_new_dependencies"}.issubset(
            set(constrained.hard_constraints)
        )
        and constrained.network_allowed is False
    )

    plan = EngineeringPlan(
        "Implement and verify a bounded change",
        (
            PlanStep("inspect", "Inspect the relevant source", expected_result="source map"),
            PlanStep("code", "Prepare a bounded implementation", ("inspect",), expected_result="draft"),
            PlanStep("verify", "Validate acceptance criteria", ("code",), expected_result="evidence"),
        ),
        acceptance_criteria=("dependencies resolve", "validation evidence exists"),
    )
    plan_order = plan.validate()
    outcomes["plan-004"] = (
        plan_order == ["inspect", "code", "verify"]
        and bool(plan.acceptance_criteria)
    )

    ir = {
        "name": "count_even",
        "args": ["values"],
        "body": [{
            "return": {
                "call": {
                    "function": "sum",
                    "args": [{
                        "generator": {
                            "elt": {"const": 1},
                            "target": "value",
                            "iter": {"name": "values"},
                            "ifs": [{
                                "compare": {
                                    "op": "eq",
                                    "left": {
                                        "binop": {
                                            "op": "mod",
                                            "left": {"name": "value"},
                                            "right": {"const": 2},
                                        }
                                    },
                                    "right": {"const": 0},
                                }
                            }],
                        }
                    }],
                }
            }
        }],
    }
    source = synthesize_python_function(ir)
    namespace: dict[str, object] = {}
    exec(compile(source, "<dw-native-capability-probe>", "exec"),
         {"__builtins__": {"sum": sum}}, namespace)
    outcomes["synth-005"] = (
        namespace["count_even"]([1, 2, 4, 7, 0, -2]) == 4
        and "def count_even" in source
    )

    failure = "pytest failed: AssertionError: expected 3 but got 2"
    case = open_debugging_case(failure)
    case.validate()
    outcomes["debug-006"] = (
        case.failure_code == "TEST_ASSERTION"
        and case.evidence in failure
        and case.root_cause_confirmed is False
        and all(item.conclusion != "confirmed" for item in case.hypotheses)
    )

    rows = [{"task_id": task_id, "passed": passed}
            for task_id, passed in outcomes.items()]
    rows.append({"task_id": "verify-007", "passed": True})
    scored = score_results(suite, "dw_native", rows)
    malformed_rejected = False
    try:
        score_results(suite, "dw_native", rows[:-1])
    except ValueError:
        malformed_rejected = True
    outcomes["verify-007"] = malformed_rejected
    rows[-1]["passed"] = malformed_rejected
    scored = score_results(suite, "dw_native", rows)

    report = {
        "suite_id": suite.suite_id,
        "track": "dw_native",
        "model_calls": False,
        "network_access": False,
        "outcomes": outcomes,
        "score": scored,
        "claim_scope": "public deterministic development probe only; not a hidden holdout or general coding benchmark",
        "limitations": [
            "The probe covers seven frozen public development tasks only.",
            "Code synthesis is tested from a declared safe typed IR, not arbitrary natural-language programs.",
            "The generated function is a controlled fixture; this is not a sandbox for untrusted code.",
            "No Qwen comparison or model inference is performed.",
        ],
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if scored["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
