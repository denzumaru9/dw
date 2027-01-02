"""Regression tests for canonical Phase 0–9 roadmap consistency."""
from __future__ import annotations

import unittest
from pathlib import Path

from dw_engine.roadmap_integrity import audit_roadmap_integrity, validate_roadmap_files


ROOT = Path(__file__).resolve().parents[1]


def _fixture():
    statuses = {
        0: "COMPLETE",
        **{phase: "IMPLEMENTATION_COMPLETE_ACCEPTANCE_PENDING" for phase in range(1, 8)},
        **{phase: "IN_PROGRESS" for phase in range(8, 10)},
    }
    roadmap = "\n".join(
        f"FASE {phase} — Phase {phase}\n----------------\nStatus: {status}\n"
        for phase, status in statuses.items()
    )
    execution = {
        "schema": 2,
        "roadmap_status": "active",
        "active_phase": 8,
        "accepted_phases": [0],
        "authorized_phases": list(range(1, 10)),
        "implementation_queue": list(range(1, 10)),
        "implementation_completed_phases": list(range(1, 8)),
        "phase_status": [
            {"phase": phase, "status": status}
            for phase, status in statuses.items()
        ],
        "authorization": {"granted": True},
    }
    evidence = {
        "roadmap_status": "active",
        "phase_acceptance": [{
            "phase": 0,
            "status": "ACCEPTED",
            "evidence_id": "phase-0-manual-acceptance",
            "accepted_date": "2026-12-30",
            "acceptance_basis": "Owner confirmed the manual acceptance checklist.",
            "manual_checklist": {"total": 19, "passed": 19, "failed": 0, "not_run": 0},
        }],
    }
    return roadmap, execution, evidence


class RoadmapIntegrityTests(unittest.TestCase):
    def test_current_repository_roadmap_is_consistent(self):
        report = validate_roadmap_files(ROOT)
        self.assertTrue(report["ok"], "\n".join(report["issues"]))
        self.assertEqual([0], report["accepted_phases"])
        self.assertEqual(8, report["active_phase"])

    def test_roadmap_and_execution_status_mismatch_is_detected(self):
        roadmap, execution, evidence = _fixture()
        roadmap = roadmap.replace(
            "Status: IMPLEMENTATION_COMPLETE_ACCEPTANCE_PENDING",
            "Status: IN_PROGRESS",
            1,
        )
        report = audit_roadmap_integrity(roadmap, execution, evidence)
        self.assertFalse(report["ok"])
        self.assertTrue(any("Phase 1 ROADMAP status" in issue for issue in report["issues"]))

    def test_owner_acceptance_ledger_must_match_execution_metadata(self):
        roadmap, execution, evidence = _fixture()
        evidence["phase_acceptance"] = []
        report = audit_roadmap_integrity(roadmap, execution, evidence)
        self.assertFalse(report["ok"])
        self.assertTrue(any("accepted_phases does not match" in issue for issue in report["issues"]))

    def test_implementation_completed_list_must_match_phase_statuses(self):
        roadmap, execution, evidence = _fixture()
        execution["implementation_completed_phases"] = [1, 2, 3, 4, 5]
        report = audit_roadmap_integrity(roadmap, execution, evidence)
        self.assertFalse(report["ok"])
        self.assertTrue(any("implementation_completed_phases does not match" in issue for issue in report["issues"]))

    def test_active_phase_must_be_authorized(self):
        roadmap, execution, evidence = _fixture()
        execution["authorized_phases"] = [1, 2, 3, 4, 5, 6, 7, 9]
        report = audit_roadmap_integrity(roadmap, execution, evidence)
        self.assertFalse(report["ok"])
        self.assertTrue(any("active_phase must be Owner-authorized" in issue for issue in report["issues"]))


if __name__ == "__main__":
    unittest.main()
