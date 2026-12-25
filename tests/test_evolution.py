import hashlib
import tempfile
import unittest
from pathlib import Path

from dw_engine.evolution import (
    EvolutionEvidenceError,
    evaluate_release_gate,
    record_phase_evidence,
)


class MemoryStub:
    def __init__(self):
        self.events = []

    def append(self, kind, payload):
        self.events.append({"seq": len(self.events) + 1, "kind": kind, "payload": payload})
        return "event-hash"

    def verify(self):
        return len(self.events)

    def events_page(self, *, after_seq=0, limit=1000):
        return [item for item in self.events if item["seq"] > after_seq][:limit]


class EvolutionEvidenceTests(unittest.TestCase):
    def test_missing_phases_are_not_ready_and_no_score_is_awarded(self):
        memory = MemoryStub()
        report = evaluate_release_gate(memory, expected_commit_sha="a" * 40)
        self.assertEqual("not_ready", report["status"])
        self.assertEqual(list(range(10)), report["missing_phases"])
        self.assertIsNone(report["score"])
        self.assertEqual("not_evaluated", report["score_status"])

    def test_complete_references_only_wait_for_final_owner_validation(self):
        memory = MemoryStub()
        for phase in range(10):
            record_phase_evidence(
                memory,
                phase=phase,
                commit_sha="a" * 40,
                artifact_sha256=hashlib.sha256(f"artifact-{phase}".encode()).hexdigest(),
                before_sha256=hashlib.sha256(f"before-{phase}".encode()).hexdigest(),
                after_sha256=hashlib.sha256(f"after-{phase}".encode()).hexdigest(),
                validation_run_id=f"run-{phase}",
                validation_passed=True,
                independent_review_ref=None,
                risk_review_ref=f"risk-{phase}",
                cost_review_ref=f"cost-{phase}",
                owner_approval_ref=f"owner-approval:{phase}",
            )
        report = evaluate_release_gate(memory, expected_commit_sha="a" * 40)
        self.assertEqual("evidence_complete_awaiting_owner_final_validation", report["status"])
        self.assertIsNone(report["score"])
        self.assertEqual(100, sum(report["score_weights"].values()))
        self.assertEqual("owner_authorized_roadmap_only", report["hard_gates"]["worker_self_modification"])

    def test_owner_approval_reference_is_not_stored_raw(self):
        memory = MemoryStub()
        record_phase_evidence(
            memory, phase=0, commit_sha="a" * 40,
            artifact_sha256="b" * 64, before_sha256="c" * 64, after_sha256="d" * 64,
            validation_run_id=None, validation_passed=None,
            independent_review_ref=None, risk_review_ref=None, cost_review_ref=None,
            owner_approval_ref="owner-approval:private-reference",
        )
        payload = memory.events[0]["payload"]
        self.assertNotIn("owner-approval:private-reference", str(payload))
        self.assertIn("owner_approval_ref_sha256", payload)

    def test_invalid_commit_or_digest_is_rejected(self):
        with self.assertRaises(EvolutionEvidenceError):
            record_phase_evidence(
                MemoryStub(), phase=0, commit_sha="bad",
                artifact_sha256="b" * 64, before_sha256="c" * 64, after_sha256="d" * 64,
                validation_run_id=None, validation_passed=None,
                independent_review_ref=None, risk_review_ref=None, cost_review_ref=None,
                owner_approval_ref=None,
            )

    def test_corrupt_journal_blocks_evidence_readiness(self):
        class BrokenMemory(MemoryStub):
            def verify(self):
                raise ValueError("broken")
        report = evaluate_release_gate(BrokenMemory(), expected_commit_sha="a" * 40)
        self.assertEqual("journal_integrity_failed", report["status"])
        self.assertIsNone(report["score"])
