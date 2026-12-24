"""Bounded differential and property checks for algorithm implementations.

This module compares already-callable implementations. It does not load or execute
source files, spawn subprocesses, or claim a time limit for arbitrary callables.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable, Sequence

PropertyCheck = tuple[str, Callable[[tuple[Any, ...], Any], bool]]


def _short(value: Any, limit: int = 500) -> str:
    try:
        rendered = repr(value)
    except Exception as exc:  # pragma: no cover - defensive representation path
        rendered = f"<unrepresentable: {type(exc).__name__}>"
    return rendered[:limit]


def verify_algorithm(
    candidate: Callable[..., Any],
    oracle: Callable[..., Any],
    cases: Sequence[tuple[Any, ...]],
    *,
    properties: Sequence[PropertyCheck] = (),
    max_cases: int = 500,
    max_failures: int = 20,
    check_immutability: bool = True,
) -> dict[str, Any]:
    """Compare candidate results with an independent oracle over bounded cases.

    Each case is a tuple of positional arguments. Property callbacks receive
    (original_args, candidate_result) and must return a bool. Inputs are copied
    independently for candidate and oracle calls. Callable execution is trusted
    to the caller and is not time- or memory-sandboxed by this helper.
    """
    if not callable(candidate) or not callable(oracle):
        raise TypeError("candidate and oracle must be callable")
    if not isinstance(cases, Sequence) or isinstance(cases, (str, bytes)):
        raise TypeError("cases must be a finite sequence of argument tuples")
    if not 1 <= max_cases <= 10000:
        raise ValueError("max_cases must be between 1 and 10000")
    if not 1 <= max_failures <= 100:
        raise ValueError("max_failures must be between 1 and 100")
    if not isinstance(properties, Sequence):
        raise TypeError("properties must be a sequence")
    for item in properties:
        if (not isinstance(item, tuple) or len(item) != 2
                or not isinstance(item[0], str) or not item[0]
                or not callable(item[1])):
            raise TypeError("each property must be a (non-empty name, callable) tuple")

    selected = cases[:max_cases]
    failures: list[dict[str, Any]] = []
    failure_total = 0
    checked = 0

    def record(index: int, kind: str, detail: str) -> None:
        nonlocal failure_total
        failure_total += 1
        if len(failures) < max_failures:
            failures.append({"case_index": index, "kind": kind, "detail": detail[:1000]})

    for index, args in enumerate(selected):
        if not isinstance(args, tuple):
            raise TypeError(f"case {index} must be a tuple of positional arguments")
        try:
            candidate_args = deepcopy(args)
            oracle_args = deepcopy(args)
            original_args = deepcopy(args)
            candidate_before = deepcopy(candidate_args)
            oracle_before = deepcopy(oracle_args)
        except Exception as exc:
            record(index, "INPUT_COPY_ERROR", f"{type(exc).__name__}: {exc}")
            continue

        try:
            actual = candidate(*candidate_args)
        except Exception as exc:
            record(index, "CANDIDATE_EXCEPTION", f"{type(exc).__name__}: {exc}")
            continue

        if check_immutability and candidate_args != candidate_before:
            record(index, "CANDIDATE_MUTATED_INPUT", "Candidate changed its input arguments.")

        try:
            expected = oracle(*oracle_args)
        except Exception as exc:
            record(index, "ORACLE_EXCEPTION", f"{type(exc).__name__}: {exc}")
            continue

        if check_immutability and oracle_args != oracle_before:
            record(index, "ORACLE_MUTATED_INPUT", "Oracle changed its input arguments.")

        try:
            equal = actual == expected
            if not isinstance(equal, bool):
                equal = bool(equal)
        except Exception as exc:
            record(index, "COMPARISON_ERROR", f"{type(exc).__name__}: {exc}")
            equal = False
        if not equal:
            record(index, "DIFFERENTIAL_MISMATCH",
                   f"candidate={_short(actual)}; oracle={_short(expected)}")

        for name, check in properties:
            try:
                valid = check(deepcopy(original_args), deepcopy(actual))
                if not isinstance(valid, bool):
                    valid = bool(valid)
                if not valid:
                    record(index, "PROPERTY_FAILED", name)
            except Exception as exc:
                record(index, "PROPERTY_EXCEPTION", f"{name}: {type(exc).__name__}: {exc}")
        checked += 1

    total = len(cases)
    truncated = max(0, total - len(selected))
    status = "FAIL" if failure_total else ("INCOMPLETE" if truncated or checked != total else "PASS")
    return {
        "schema": 1,
        "status": status,
        "checked_cases": checked,
        "total_cases": total,
        "truncated_cases": truncated,
        "failure_count": failure_total,
        "failures_truncated": failure_total > len(failures),
        "failures": failures,
        "immutability_checked": check_immutability,
        "execution_sandboxed": False,
        "time_limit_enforced": False,
    }
