#!/usr/bin/env python3
"""Short local-model benchmark using held-out algorithm instances and DW retrieval.

Generated source is written only inside disposable temporary Git workspaces.
Execution is bounded by subprocess timeouts, but this is not an OS sandbox.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
GENERATOR = ROOT / "gemini_runner.py"
from dw_engine.knowledge_retrieval import retrieve_technical_knowledge

TASKS = (
    {
        "name": "sliding-window-k-distinct",
        "signature": "longest_window_at_most_k_distinct(values, k)",
        "stub": "def longest_window_at_most_k_distinct(values, k):\n    raise NotImplementedError\n",
        "description": (
            "Implement longest_window_at_most_k_distinct(values, k) in src/solution.py. "
            "Return the maximum length of a contiguous subarray containing at most k distinct "
            "integer values. k is a non-negative integer; k == 0 or an empty input returns 0. "
            "Do not mutate values. Target O(n) time and O(min(n,k)) auxiliary space. "
            "Use a correct sliding-window invariant and handle negative values and duplicates."
        ),
        "test": r'''
import random
from solution import longest_window_at_most_k_distinct

def oracle(values, k):
    best = 0
    for left in range(len(values)):
        counts = {}
        for right in range(left, len(values)):
            counts[values[right]] = counts.get(values[right], 0) + 1
            if len(counts) <= k:
                best = max(best, right - left + 1)
            else:
                break
    return best

rng = random.Random(SEED)
cases = [([], 0), ([], 3), ([1, 1, 1], 1), ([1, 2, 1, 2, 3], 2),
         ([-1, -2, -1, 3], 2), ([4, 5, 6], 0)]
for _ in range(70):
    values = [rng.randrange(-8, 9) for _ in range(rng.randrange(0, 45))]
    k = rng.randrange(0, 7)
    cases.append((values, k))
for values, k in cases:
    original = list(values)
    actual = longest_window_at_most_k_distinct(values, k)
    assert actual == oracle(values, k), (values, k, actual, oracle(values, k))
    assert values == original, "input was mutated"
''',
    },
    {
        "name": "minimum-coin-count",
        "signature": "minimum_coin_count(coins, target)",
        "stub": "def minimum_coin_count(coins, target):\n    raise NotImplementedError\n",
        "description": (
            "Implement minimum_coin_count(coins, target) in src/solution.py for unlimited "
            "use of each positive integer denomination. Return the minimum number of coins "
            "needed to make target, or None when impossible. target == 0 returns 0. "
            "Reject non-positive denominations and negative targets with ValueError. "
            "Do not mutate coins. Use a correct dynamic-programming solution with explicit "
            "state, transition and base case; aim for O(len(coins) * target) time."
        ),
        "test": r'''
import random
from solution import minimum_coin_count

def oracle(coins, target):
    unreachable = target + 1
    dp = [0] + [unreachable] * target
    for amount in range(1, target + 1):
        for coin in coins:
            if coin <= amount:
                dp[amount] = min(dp[amount], dp[amount - coin] + 1)
    return None if dp[target] == unreachable else dp[target]

rng = random.Random(SEED)
cases = [([], 0), ([], 7), ([1], 9), ([1, 3, 4], 6),
         ([2, 5, 7], 1), ([2, 5, 7], 17), ([1, 1, 3], 8)]
for _ in range(70):
    coins = sorted(set(rng.sample(range(1, 14), rng.randrange(1, 6))))
    target = rng.randrange(0, 55)
    cases.append((coins, target))
for coins, target in cases:
    original = list(coins)
    actual = minimum_coin_count(coins, target)
    assert actual == oracle(coins, target), (coins, target, actual, oracle(coins, target))
    assert coins == original, "input was mutated"
for bad_coins, bad_target in [([0, 2], 4), ([-1, 3], 5), ([1, 2], -1)]:
    try:
        minimum_coin_count(bad_coins, bad_target)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid denomination/target must raise ValueError")
''',
    },
    {
        "name": "directed-topological-order",
        "signature": "topological_order(node_count, edges)",
        "stub": "def topological_order(node_count, edges):\n    raise NotImplementedError\n",
        "description": (
            "Implement topological_order(node_count, edges) in src/solution.py. "
            "The directed graph has vertices 0..node_count-1 and edges are (u, v) pairs. "
            "Return a list containing every vertex exactly once such that u appears before v "
            "for every edge. Use Kahn's algorithm: build adjacency lists and indegrees, process "
            "zero-indegree vertices, and raise ValueError if fewer than node_count vertices are "
            "processed. Also reject negative node_count, malformed edges, and out-of-range "
            "vertices. Handle disconnected graphs, isolated vertices and duplicate edges. "
            "Do not mutate edges. Use O(V + E) time."
        ),
        "test": r'''
import random
from solution import topological_order

def assert_valid_order(node_count, edges, order):
    assert isinstance(order, list)
    assert len(order) == node_count
    assert set(order) == set(range(node_count))
    position = {node: index for index, node in enumerate(order)}
    assert all(position[u] < position[v] for u, v in edges)

rng = random.Random(SEED)
for node_count in range(0, 18):
    for _ in range(8):
        permutation = list(range(node_count))
        rng.shuffle(permutation)
        edges = []
        for left in range(node_count):
            for right in range(left + 1, node_count):
                if rng.random() < 0.16:
                    edges.append((permutation[left], permutation[right]))
                    if rng.random() < 0.08:
                        edges.append((permutation[left], permutation[right]))
        original = list(edges)
        result = topological_order(node_count, edges)
        assert_valid_order(node_count, edges, result)
        assert edges == original, "input edges were mutated"

for node_count, edges in [
    (3, [(0, 1), (1, 2), (2, 0)]),
    (4, [(0, 1), (1, 2), (2, 1)]),
    (1, [(0, 0)]),
]:
    try:
        topological_order(node_count, edges)
    except ValueError:
        pass
    else:
        raise AssertionError("cyclic graph must raise ValueError")
for node_count, edges in [(-1, []), (2, [(0, 2)]), (2, [(0,)])]:
    try:
        topological_order(node_count, edges)
    except (ValueError, TypeError):
        pass
    else:
        raise AssertionError("invalid graph must be rejected")
''',
    },
)


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True,
        timeout=15, check=False,
    )
    if result.returncode:
        raise RuntimeError("git operation failed")
    return result.stdout.strip()


def emit_report(report: dict, output_dir: Path) -> int:
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / "report.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["status"] == "PASS" else 2 if report["status"] == "BLOCKED" else 1


def run_one(task: dict, seed: int, generation_timeout: int) -> dict:
    started = time.monotonic()
    knowledge = retrieve_technical_knowledge(
        task["description"] + " algorithm design data structure correctness complexity",
        db_path=Path("/missing/dw-heldout-assessment-knowledge.sqlite3"),
        max_chars=3500,
    )
    domains = re.findall(r"BUILT-IN DOMAIN REFERENCE: ([^;]+)", knowledge)
    result = {
        "name": task["name"],
        "status": "FAIL",
        "backend": "local",
        "model": os.getenv("DW_LOCAL_MODEL", "unknown"),
        "knowledge_chars": len(knowledge),
        "knowledge_domains": domains,
        "attempts": 0,
    }
    with tempfile.TemporaryDirectory(prefix="dw-unseen-algorithm-") as directory:
        root = Path(directory)
        (root / "src").mkdir()
        (root / "tests").mkdir()
        (root / "README.md").write_text(
            "Disposable held-out algorithm assessment. Implement only the specified target.\n",
            encoding="utf-8",
        )
        (root / "src" / "solution.py").write_text(
            "# Implement the requested function below.\n\n" + task["stub"],
            encoding="utf-8",
        )
        test_source = task["test"].replace("SEED", str(seed))
        test_path = root / "tests" / "acceptance.py"
        test_path.write_text(test_source, encoding="utf-8")
        git(root, "init", "-q")
        git(root, "config", "user.email", "dw-benchmark@example.invalid")
        git(root, "config", "user.name", "DW Benchmark")
        git(root, "add", ".")
        git(root, "commit", "-m", "protected held-out acceptance fixture")

        base_env = os.environ.copy()
        base_env["DW_CAPABILITY_ASSESSMENT"] = "1"
        base_env["DW_LOCAL_CONTEXT_CHARS"] = "6000"
        base_env["DW_LOCAL_MEMORY_CHARS"] = "1000"
        base_env["DW_MAX_OUTPUT_TOKENS"] = "1200"
        base_env["DW_LOCAL_TIMEOUT_SECONDS"] = str(min(generation_timeout, 240))
        base_env["PYTHONPATH"] = str(ROOT) + os.pathsep + base_env.get("PYTHONPATH", "")
        base_env["USER_TASK"] = (
            f"[DW_TASK_ID=capability-unseen-{task['name']}] "
            + task["description"]
            + " Use the retrieved DW algorithm, data-structure, correctness and complexity references. "
              "Only edit src/solution.py."
        )
        test_env = os.environ.copy()
        test_env["PYTHONPATH"] = str(root / "src")
        failure = ""
        for attempt in range(2):
            env = base_env.copy()
            if attempt:
                env["USER_TASK"] = (
                    f"[DW_TASK_ID=capability-unseen-{task['name']}-repair] "
                    "Repair the current implementation in src/solution.py for the exact protected "
                    "acceptance failure below. Preserve the original API and requirements. "
                    "Do not edit tests. Only edit src/solution.py. Failure: " + failure[-1800:]
                )
                env["VALIDATION_FEEDBACK"] = failure[-1800:]
                env["DW_LOCAL_FEEDBACK_CHARS"] = "1800"
            result["attempts"] = attempt + 1
            try:
                generated = subprocess.run(
                    [sys.executable, str(GENERATOR)],
                    cwd=root, env=env, capture_output=True, text=True,
                    timeout=generation_timeout, check=False,
                )
            except subprocess.TimeoutExpired:
                failure = "model_generation_timeout"
                break
            if generated.returncode != 0:
                failure = "model_generation_rejected"
                break
            changed = git(root, "diff", "--name-only", "HEAD").splitlines()
            if changed != ["src/solution.py"]:
                failure = "unexpected_modified_paths"
                break
            compiled = subprocess.run(
                [sys.executable, "-m", "py_compile", "src/solution.py"],
                cwd=root, capture_output=True, text=True, timeout=10, check=False,
            )
            if compiled.returncode != 0:
                failure = "generated_source_compile_failed"
                continue
            tested = subprocess.run(
                [sys.executable, str(test_path)],
                cwd=root, env=test_env, capture_output=True, text=True,
                timeout=15, check=False,
            )
            if tested.returncode == 0:
                result["status"] = "PASS"
                failure = ""
                break
            failure = (tested.stderr or tested.stdout or "protected_acceptance_failed")[-1800:]
        if failure:
            result["failure_category"] = (
                "timeout" if failure == "model_generation_timeout" else
                "generation_rejected" if failure == "model_generation_rejected" else
                "scope_violation" if failure == "unexpected_modified_paths" else
                "acceptance_failed"
            )
            result["failure_detail"] = failure[:1800]
    result["elapsed_seconds"] = round(time.monotonic() - started, 2)
    return result


def main() -> int:
    output_dir = Path(os.getenv("DW_UNSEEN_BENCHMARK_DIR", ".dw/unseen-algorithm-benchmark")).expanduser()
    if not os.getenv("DW_LOCAL_MODEL_URL", "").strip() or not os.getenv("DW_LOCAL_MODEL", "").strip():
        return emit_report({
            "schema": 1, "status": "BLOCKED", "reason": "local_model_endpoint_not_configured",
            "external_fallback": False, "execution_sandboxed": False,
        }, output_dir)
    seed_source = os.getenv("GITHUB_RUN_ID", "local-unseen-benchmark")
    seed = int.from_bytes(hashlib.sha256(seed_source.encode("utf-8")).digest()[:4], "big")
    timeout = int(os.getenv("DW_UNSEEN_GENERATION_TIMEOUT_SECONDS", "180"))
    timeout = max(30, min(timeout, 240))
    report = {
        "schema": 1,
        "status": "IN_PROGRESS",
        "benchmark": "held-out algorithm task specifications with run-specific hidden random instances",
        "seed": seed,
        "backend": "local",
        "model": os.getenv("DW_LOCAL_MODEL", "unknown"),
        "external_fallback": False,
        "execution_sandboxed": False,
        "generation_timeout_seconds": timeout,
        "tasks": [],
    }
    for task in TASKS:
        item = run_one(task, seed, timeout)
        report["tasks"].append(item)
        print(json.dumps(item, ensure_ascii=False))
    report["passed"] = sum(1 for item in report["tasks"] if item["status"] == "PASS")
    report["total"] = len(TASKS)
    report["status"] = "PASS" if report["passed"] == report["total"] else "FAIL"
    return emit_report(report, output_dir)


if __name__ == "__main__":
    raise SystemExit(main())
