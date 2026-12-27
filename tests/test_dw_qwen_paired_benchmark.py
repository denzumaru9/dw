from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "compare_dw_qwen_benchmark.py"
sys.path.insert(0, str(ROOT))
from dw_engine.native_engine import BenchmarkSuite

class PairedBenchmarkComparatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = BenchmarkSuite.from_dict(json.loads(
            (ROOT / "benchmarks/dw_native_coding_v1/suite.json").read_text(encoding="utf-8")
        ))

    def bundle(self, track, *, passed=True, commit="a" * 40):
        rows = [{"task_id": task_id, "passed": passed, "evidence": "sha256:" + ("b" * 64)}
                for task_id in self.suite.task_categories]
        qwen = track == "qwen_only"
        return {
            "suite_id": self.suite.suite_id,
            "suite_sha256": self.suite.suite_sha256,
            "track": track,
            "status": "completed",
            "commit_sha": commit,
            "model_calls": qwen,
            "network_access": qwen,
            "config": ({"model_id":"qwen2.5-coder:1.5b-instruct-q5_0",
                        "model_digest":"sha256:" + "c" * 64,
                        "endpoint_host":"127.0.0.1"} if qwen else {"orchestration":"native"}),
            "environment": {"python":"3.12","sandbox":"bubblewrap"},
            "results": rows,
        }

    def run_compare(self, dw, qwen):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, bundle in (("dw.json", dw), ("qwen.json", qwen)):
                (root / name).write_text(json.dumps(bundle), encoding="utf-8")
            output = root / "report.json"
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--dw", str(root / "dw.json"),
                 "--qwen", str(root / "qwen.json"), "--output", str(output)],
                cwd=ROOT, capture_output=True, text=True, timeout=30,
            )
            report = json.loads(output.read_text(encoding="utf-8"))
            return result, report

    def test_same_commit_and_suite_are_scored_with_explicit_threshold(self):
        result, report = self.run_compare(self.bundle("dw_native"), self.bundle("qwen_only"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(report["status"], "SCORED")
        self.assertEqual(report["suite_threshold"], "MET")
        self.assertEqual(report["dw_native"]["attempted"], len(self.suite.task_categories))
        self.assertEqual(report["qwen_1_5b"]["attempted"], len(self.suite.task_categories))

    def test_commit_mismatch_is_blocked_not_scored(self):
        result, report = self.run_compare(
            self.bundle("dw_native", commit="a" * 40),
            self.bundle("qwen_only", commit="d" * 40),
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(report["status"], "BLOCKED_NOT_SCORED")
        self.assertEqual(report["parity_claim"], "NOT_ESTABLISHED")

    def test_dw_native_below_qwen_does_not_claim_parity(self):
        dw = self.bundle("dw_native", passed=False)
        qwen = self.bundle("qwen_only", passed=True)
        result, report = self.run_compare(dw, qwen)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(report["suite_threshold"], "NOT_MET")
        self.assertEqual(report["parity_claim"], "NOT_ESTABLISHED")

if __name__ == "__main__":
    unittest.main()
