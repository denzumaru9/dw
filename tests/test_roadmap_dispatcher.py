import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from roadmap_dispatcher import parse_official_phases, parse_phase_work_items, select_next_task, verified_existing_task_ids


def sample_roadmap():
    lines = ["A. GRAFIK ROADMAP RESMI"]
    lines.extend(f"Fase {i} — Phase {i}" for i in range(5))
    lines.extend(["STATUS ROADMAP", "WORK BREAKDOWN PER FASE"])
    for i in range(5):
        lines.extend([f"FASE {i} — Phase {i}", f"Tujuan: Phase {i} goal",
                      f"- Implement behavior {i}.1", f"- Add regression test {i}.2"])
    lines.append("ATURAN DEPENDENCY DAN ANTI-DEVIASI")
    return "\n".join(lines)


def state():
    return {"schema": 1, "accepted_phases": [0, 1, 2], "authorized_phases": list(range(3, 5)),
            "authorization": {"granted": True}}


class RoadmapDispatcherTests(unittest.TestCase):

    def _make_commit_bound_evidence(self, root):
        paths = {
            "src/owner-identity-store.py": "class OwnerIdentityStore:\n    async def bootstrap_owner(self): pass\n    async def revoke_session(self): pass\n\n",
            "src/owner-lifecycle-authorizer.py": "class OwnerLifecycleAuthorizer:\n    async def is_project_owner(self): return True\n\n",
            "tests/test_owner_identity_store.py": "def test_owner_bootstrap_and_revocation_contract():\n    assert True\n\n",
        }
        for relative, content in paths.items():
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        def git(*args):
            return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q")
        git("config", "user.email", "dw-test@example.invalid")
        git("config", "user.name", "DW Test")
        git("add", "src", "tests")
        git("commit", "-m", "test fixture: merged owner identity implementation")
        merge_sha = git("rev-parse", "HEAD")
        blobs = {relative: git("hash-object", "--", relative) for relative in paths}
        return {
            "schema": 1,
            "verified_existing_tasks": [{
                "task_id": "phase-03-task-01",
                "pr_number": 20,
                "merge_commit_sha": merge_sha,
                "files": blobs,
                "required_markers": [
                    {"path": "src/owner-identity-store.py", "contains": "class OwnerIdentityStore"},
                    {"path": "src/owner-lifecycle-authorizer.py", "contains": "class OwnerLifecycleAuthorizer"},
                    {"path": "tests/test_owner_identity_store.py", "contains": "test_owner_bootstrap_and_revocation_contract"},
                ],
                "validation_runs": [{"run_id": 1, "head_sha": "a" * 40, "conclusion": "success"}],
            }],
        }

    def test_verified_commit_bound_evidence_skips_existing_merged_work_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            evidence = self._make_commit_bound_evidence(root)
            self.assertEqual({"phase-03-task-01"}, verified_existing_task_ids(evidence, root))
            result = select_next_task(sample_roadmap(), state(), {"records": []}, evidence, root)
            self.assertEqual("phase-03-task-02", result["task_id"])
            self.assertEqual(["phase-03-task-01"], result["verified_existing_task_ids"])

    def test_changed_source_blob_invalidates_existing_task_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            evidence = self._make_commit_bound_evidence(root)
            source = root / "src/owner-identity-store.py"
            source.write_text(source.read_text(encoding="utf-8") + "// changed after evidence\n", encoding="utf-8")
            self.assertEqual(set(), verified_existing_task_ids(evidence, root))
            result = select_next_task(sample_roadmap(), state(), {"records": []}, evidence, root)
            self.assertEqual("phase-03-task-01", result["task_id"])

    def test_unmerged_commit_cannot_complete_existing_work_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            evidence = self._make_commit_bound_evidence(root)
            evidence["verified_existing_tasks"][0]["merge_commit_sha"] = "b" * 40
            self.assertEqual(set(), verified_existing_task_ids(evidence, root))

    def test_reads_dynamic_official_phase_count(self):
        self.assertEqual(5, len(parse_official_phases(sample_roadmap())))

    def test_selects_first_task_of_first_unaccepted_phase(self):
        result = select_next_task(sample_roadmap(), state(), {"records": []})
        self.assertEqual(("task_assigned", 3, "phase-03-task-01"),
                         (result["status"], result["phase"], result["task_id"]))

    def test_skips_only_merged_tasks(self):
        memory = {"records": [{"status": "merged", "task": "[DW_TASK_ID=phase-03-task-01] done"}]}
        result = select_next_task(sample_roadmap(), state(), memory)
        self.assertEqual("phase-03-task-02", result["task_id"])

    def test_assigns_phase_acceptance_audit_after_all_work_items_merge(self):
        memory = {"records": [
            {"status": "merged", "task": "[DW_TASK_ID=phase-03-task-01] done"},
            {"status": "merged", "task": "[DW_TASK_ID=phase-03-task-02] done"},
        ]}
        result = select_next_task(sample_roadmap(), state(), memory)
        self.assertEqual("phase_acceptance_audit", result["status"])
        self.assertEqual("phase-03-acceptance-review", result["task_id"])
        self.assertIn("Do NOT simply rubber-stamp", result["task"])

    def test_advances_after_dw_phase_acceptance_is_persisted(self):
        memory = {"records": [], "accepted_phases": [3]}
        result = select_next_task(sample_roadmap(), state(), memory)
        self.assertEqual(4, result["phase"])
        self.assertEqual("phase-04-task-01", result["task_id"])

    def test_all_phases_accepted_returns_complete(self):
        memory = {"accepted_phases": list(range(3, 5)), "records": []}
        result = select_next_task(sample_roadmap(), state(), memory)
        self.assertEqual("roadmap_complete", result["status"])

    def test_does_not_start_unauthorized_phase(self):
        restricted = state()
        restricted["authorized_phases"] = []
        result = select_next_task(sample_roadmap(), restricted, {"records": []})
        self.assertEqual("waiting_authorization", result["status"])

    def test_rejects_incomplete_official_roadmap(self):
        with self.assertRaises(ValueError):
            parse_official_phases("A. GRAFIK ROADMAP RESMI\nFase 0 — Zero\nFase 2 — Gap\nSTATUS ROADMAP")

    def test_real_repository_approves_phase_zero_without_acceptance(self):
        root = Path(__file__).resolve().parents[1]
        execution = json.loads((root / "roadmap_execution.json").read_text(encoding="utf-8"))
        evidence = json.loads((root / "roadmap_evidence.json").read_text(encoding="utf-8"))
        self.assertEqual("approved", execution["roadmap_status"])
        self.assertEqual(0, execution["active_phase"])
        self.assertEqual([0], execution["authorized_phases"])
        self.assertEqual([], execution["accepted_phases"])
        self.assertEqual([], evidence["verified_existing_tasks"])
        self.assertEqual([], evidence["phase_acceptance"])
        phase_evidence = evidence["phase_evidence"][0]
        self.assertEqual(0, phase_evidence["phase"])
        self.assertEqual("IN_PROGRESS", phase_evidence["status"])
        self.assertEqual(
            "00f28f9e8db5a2d604dc564ed07e0edebd72f10b",
            phase_evidence["commit_sha"],
        )

    def test_real_repository_dispatches_authorized_phase_zero_from_native_schema_two_roadmap(self):
        root = Path(__file__).resolve().parents[1]
        roadmap = (root / "ROADMAP.txt").read_text(encoding="utf-8")
        execution = json.loads((root / "roadmap_execution.json").read_text(encoding="utf-8"))
        evidence = json.loads((root / "roadmap_evidence.json").read_text(encoding="utf-8"))
        result = select_next_task(roadmap, execution, {"records": []}, evidence, root)
        self.assertEqual("task_assigned", result["status"])
        self.assertEqual(0, result["phase"])
        self.assertEqual("phase-00-task-01", result["task_id"])
        self.assertIn("Acceptance:", result["task"])
        self.assertIn("request-response", result["task"].lower())

    def test_native_roadmap_parser_reads_all_ten_official_phases(self):
        root = Path(__file__).resolve().parents[1]
        roadmap = (root / "ROADMAP.txt").read_text(encoding="utf-8")
        phases = parse_official_phases(roadmap)
        items = parse_phase_work_items(roadmap)
        self.assertEqual(list(range(10)), sorted(phases))
        self.assertEqual("BASELINE, INTEGRASI, DAN KOMUNIKASI TERBUKTI", phases[0])
        self.assertEqual(1, len(items[0]))
        self.assertIn("tepat satu kali", items[0][0].lower())

    def test_real_repository_phase_zero_status_is_not_marked_complete(self):
        root = Path(__file__).resolve().parents[1]
        roadmap = (root / "ROADMAP.txt").read_text(encoding="utf-8")
        self.assertIn("Status saat ini: IN PROGRESS", roadmap)
        self.assertNotIn("Status awal: IN PROGRESS — login berhasil", roadmap)

    def test_does_not_skip_blocker_without_explicit_independence(self):
        memory = {
            "blocked_task_ids": ["phase-03-task-01"],
            "records": [{"status": "blocked", "task": "[DW_TASK_ID=phase-03-task-01] failed"}],
        }
        result = select_next_task(sample_roadmap(), state(), memory)
        self.assertEqual("phase_blocked", result["status"])
        self.assertEqual(["phase-03-task-01"], result["blocked_task_ids"])

    def test_skips_blocker_only_for_explicitly_independent_work(self):
        roadmap = sample_roadmap().replace(
            "- Add regression test 3.2",
            "- [independent] Add regression test 3.2",
        )
        memory = {
            "blocked_task_ids": ["phase-03-task-01"],
            "records": [{"status": "blocked", "task": "[DW_TASK_ID=phase-03-task-01] failed"}],
        }
        result = select_next_task(roadmap, state(), memory)
        self.assertEqual("task_assigned", result["status"])
        self.assertEqual("phase-03-task-02", result["task_id"])
        self.assertIn("Add regression test 3.2", result["task"])
        self.assertNotIn("[independent]", result["task"])

    def test_stops_phase_when_every_remaining_task_is_blocked(self):
        memory = {
            "blocked_task_ids": ["phase-03-task-01", "phase-03-task-02"],
            "records": [],
        }
        result = select_next_task(sample_roadmap(), state(), memory)
        self.assertEqual("phase_blocked", result["status"])
        self.assertEqual("", result["task"])
        self.assertEqual(["phase-03-task-01", "phase-03-task-02"], result["blocked_task_ids"])

    def test_blocked_acceptance_audit_does_not_advance_phase(self):
        memory = {
            "blocked_task_ids": ["phase-03-acceptance-review"],
            "records": [
                {"status": "merged", "task": "[DW_TASK_ID=phase-03-task-01]"},
                {"status": "merged", "task": "[DW_TASK_ID=phase-03-task-02]"},
            ],
        }
        result = select_next_task(sample_roadmap(), state(), memory)
        self.assertEqual("phase_blocked", result["status"])
        self.assertEqual(["phase-03-acceptance-review"], result["blocked_task_ids"])


if __name__ == "__main__":
    unittest.main()
