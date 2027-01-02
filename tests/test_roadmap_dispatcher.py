import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from roadmap_dispatcher import RoadmapError, parse_official_phases, parse_phase_work_items, phase_file_scope, select_next_task, verified_existing_task_ids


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
            "dw_engine/context_recovery.py": "def save_checkpoint(): pass\n",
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
        git("add", "src", "dw_engine", "tests")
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
                    {"path": "dw_engine/context_recovery.py", "contains": "def save_checkpoint"},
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

    def test_live_inferway_workflow_fetches_history_for_merged_task_evidence(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/dw-inferway-acceptance.yml").read_text(encoding="utf-8")
        live_job = workflow.split("  live-inferway:", 1)[1]
        live_checkout = live_job.split("- uses: actions/setup-python", 1)[0]
        self.assertIn("fetch-depth: 0", live_checkout)
        self.assertIn("persist-credentials: false", live_checkout)
        self.assertEqual(1, live_checkout.count("with:"))

    def test_accepts_current_schema_v2_execution_and_evidence_files(self):
        execution = state()
        execution["schema"] = 2
        evidence = {"schema": 2, "roadmap_status": "initialized",
                    "verified_existing_tasks": [], "phase_acceptance": []}
        result = select_next_task(sample_roadmap(), execution, {"records": []}, evidence)
        self.assertEqual("task_assigned", result["status"])
        self.assertEqual("phase-03-task-01", result["task_id"])

    def test_rejects_unknown_roadmap_schema_versions(self):
        execution = state()
        execution["schema"] = 3
        with self.assertRaisesRegex(ValueError, "schema 1 or 2"):
            select_next_task(sample_roadmap(), execution, {"records": []})
        with self.assertRaisesRegex(ValueError, "schema 1 or 2"):
            verified_existing_task_ids({"schema": 3, "verified_existing_tasks": []})

    def test_selects_first_task_of_first_unaccepted_phase(self):
        result = select_next_task(sample_roadmap(), state(), {"records": []})
        self.assertEqual(("task_assigned", 3, "phase-03-task-01"),
                         (result["status"], result["phase"], result["task_id"]))

    def test_skips_only_merged_tasks(self):
        memory = {"records": [{"status": "merged", "task": "[DW_TASK_ID=phase-03-task-01] done"}]}
        result = select_next_task(sample_roadmap(), state(), memory)
        self.assertEqual("phase-03-task-02", result["task_id"])

    def test_assigns_phase_acceptance_validation_after_all_work_items_merge(self):
        memory = {"records": [
            {"status": "merged", "task": "[DW_TASK_ID=phase-03-task-01] done"},
            {"status": "merged", "task": "[DW_TASK_ID=phase-03-task-02] done"},
        ]}
        result = select_next_task(sample_roadmap(), state(), memory)
        self.assertEqual("phase_acceptance_validation", result["status"])
        self.assertEqual("phase-03-acceptance-validation", result["task_id"])
        self.assertIn("Run the phase acceptance and integration test suite", result["task"])
        self.assertIn("No independent-review task", result["task"])
        self.assertNotIn("Independently inspect", result["task"])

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

    def test_real_repository_records_owner_accepted_phase_zero_without_completing_queue(self):
        root = Path(__file__).resolve().parents[1]
        roadmap = (root / "ROADMAP.txt").read_text(encoding="utf-8")
        execution = json.loads((root / "roadmap_execution.json").read_text(encoding="utf-8"))
        evidence = json.loads((root / "roadmap_evidence.json").read_text(encoding="utf-8"))
        self.assertEqual("active", execution["roadmap_status"])
        self.assertEqual(2, execution["schema"])
        self.assertEqual("implementation_queue", execution["dispatch_mode"])
        self.assertEqual(8, execution["active_phase"])
        self.assertEqual(list(range(1, 10)), execution["implementation_queue"])
        self.assertEqual([1, 2, 3, 4, 5, 6, 7], execution["implementation_completed_phases"])
        self.assertEqual(list(range(1, 10)), execution["authorized_phases"])
        self.assertEqual([0], execution["accepted_phases"])
        self.assertEqual(
            ["phase-07-task-01", "phase-07-task-02"],
            [item["task_id"] for item in evidence["verified_existing_tasks"]],
        )
        self.assertEqual(1, len(evidence["phase_acceptance"]))
        self.assertEqual(0, evidence["phase_acceptance"][0]["phase"])
        self.assertEqual("ACCEPTED", evidence["phase_acceptance"][0]["status"])
        self.assertEqual(19, evidence["phase_acceptance"][0]["manual_checklist"]["passed"])
        self.assertEqual("COMPLETE", next(p["status"] for p in execution["phase_status"] if p["phase"] == 0))
        result = select_next_task(roadmap, execution, {"records": []}, evidence, root)
        self.assertEqual("task_assigned", result["status"])
        self.assertEqual(8, result["phase"])
        self.assertEqual("phase-08-task-01", result["task_id"])
        self.assertEqual(
            ["phase-07-task-01", "phase-07-task-02"],
            result["verified_existing_task_ids"],
        )
        self.assertEqual([0], execution["accepted_phases"])

    def test_phase_file_scope_extracts_only_contract_source_and_test_paths(self):
        root = Path(__file__).resolve().parents[1]
        roadmap = (root / "ROADMAP.txt").read_text(encoding="utf-8")
        paths = phase_file_scope(roadmap, 7)
        self.assertIn("dw_engine/runtime.py", paths)
        self.assertIn("dw_engine/brain/controller.py", paths)
        self.assertIn("tests/test_runtime_graph_integration.py", paths)
        self.assertNotIn("docs/OPERATIONS_RUNBOOK.md", paths)
        self.assertNotIn("dw_engine/identity.py", paths)

    def test_real_repository_roadmap_task_is_explicit_code_intent(self):
        from dw_engine.intent import classify_task_intent
        root = Path(__file__).resolve().parents[1]
        roadmap = (root / "ROADMAP.txt").read_text(encoding="utf-8")
        execution = json.loads((root / "roadmap_execution.json").read_text(encoding="utf-8"))
        evidence = json.loads((root / "roadmap_evidence.json").read_text(encoding="utf-8"))
        result = select_next_task(roadmap, execution, {"records": []}, evidence, root)
        self.assertEqual("task_assigned", result["status"])
        self.assertEqual("code", classify_task_intent(result["task"])["intent"])
        self.assertIn("dw_engine/health.py", result["task"])
        self.assertIn("tests/test_runtime_health.py", result["task"])
        self.assertIn("Do not edit documentation or runbooks.", result["task"])
        self.assertIn("Use the read-only supporting API context", result["task"])
        self.assertIn("Do not invent module-level APIs or duplicate Runtime methods.", result["task"])

    def test_real_repository_roadmap_dispatches_next_uncompleted_implementation_phase(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        roadmap = (root / "ROADMAP.txt").read_text(encoding="utf-8")
        execution = json.loads((root / "roadmap_execution.json").read_text(encoding="utf-8"))
        self.assertEqual("active", execution["roadmap_status"])
        self.assertEqual("implementation_queue", execution["dispatch_mode"])
        self.assertEqual(8, execution["active_phase"])
        self.assertEqual(list(range(1, 10)), execution["authorized_phases"])
        self.assertEqual([1, 2, 3, 4, 5, 6, 7], execution["implementation_completed_phases"])
        evidence = json.loads((root / "roadmap_evidence.json").read_text(encoding="utf-8"))
        result = select_next_task(roadmap, execution, {"records": []}, evidence, root)
        self.assertEqual("task_assigned", result["status"])
        self.assertEqual(8, result["phase"])
        self.assertEqual("phase-08-task-01", result["task_id"])
        self.assertEqual(
            ["phase-07-task-01", "phase-07-task-02"],
            result["verified_existing_task_ids"],
        )
        self.assertEqual([0], execution["accepted_phases"])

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

    def test_blocked_acceptance_validation_does_not_advance_phase(self):
        memory = {
            "blocked_task_ids": ["phase-03-acceptance-validation"],
            "records": [
                {"status": "merged", "task": "[DW_TASK_ID=phase-03-task-01]"},
                {"status": "merged", "task": "[DW_TASK_ID=phase-03-task-02]"},
            ],
        }
        result = select_next_task(sample_roadmap(), state(), memory)
        self.assertEqual("phase_blocked", result["status"])
        self.assertEqual(["phase-03-acceptance-validation"], result["blocked_task_ids"])


    def test_official_roadmap_format_is_consumable_by_dispatcher(self):
        root = Path(__file__).resolve().parents[1]
        roadmap = (root / "ROADMAP.txt").read_text(encoding="utf-8")
        phases = parse_official_phases(roadmap)
        self.assertEqual(list(range(14)), sorted(phases))
        self.assertEqual("FONDASI KOMUNIKASI DAN RUNTIME", phases[0])
        work_items = parse_phase_work_items(roadmap)
        # Every numbered phase has a parseable contract. Dispatch eligibility is
        # controlled by implementation_queue, not by the presence of work items.
        self.assertEqual(list(range(14)), sorted(work_items))
        self.assertTrue(all(work_items[number] for number in range(14)))

    def test_phase_seven_execution_graph_task_uses_existing_runtime_brain_and_integration_tests(self):
        root = Path(__file__).resolve().parents[1]
        roadmap = (root / "ROADMAP.txt").read_text(encoding="utf-8")
        phase_seven_items = parse_phase_work_items(roadmap)[7]
        execution_graph_item = next(
            item for item in phase_seven_items
            if item.startswith("deliverable:") and "execution graph" in item.lower()
        )
        self.assertIn("Runtime", execution_graph_item)
        self.assertIn("UnifiedBrain", execution_graph_item)
        self.assertIn("helper graph terpisah", execution_graph_item)
        self.assertIn("dw_engine/domain_knowledge.py", execution_graph_item)
        self.assertIn("tidak memiliki method get_knowledge", execution_graph_item)
        self.assertIn("handler nyata", execution_graph_item)
        self.assertIn("tests/test_runtime_graph_integration.py", execution_graph_item)
        self.assertIn("request, tasks, task_patches", execution_graph_item)
        self.assertIn("Runtime.execute_request", execution_graph_item)
        self.assertIn("context=", execution_graph_item)
        self.assertIn("TaskLedger", execution_graph_item)
        self.assertIn('self.brain.invoke("task_lifecycle", "get_task"', execution_graph_item)
        self.assertIn("execution graph dan evidence", execution_graph_item)
        self.assertIn("Jangan edit dw_engine/brain/controller.py", execution_graph_item)
        self.assertIn("auth/authz", execution_graph_item)

    def test_phase_one_cognitive_subphases_do_not_change_official_phase_dispatch(self):
        root = Path(__file__).resolve().parents[1]
        roadmap = (root / "ROADMAP.txt").read_text(encoding="utf-8")
        execution = json.loads((root / "roadmap_execution.json").read_text(encoding="utf-8"))

        self.assertEqual(list(range(14)), sorted(parse_official_phases(roadmap)))
        for subphase in (
            "SUB-PHASE 1.A — SEMANTIC REQUEST UNDERSTANDING",
            "SUB-PHASE 1.B — CONVERSATION STATE DAN CONTEXT MANAGEMENT",
            "SUB-PHASE 1.C — HYBRID SEMANTIC MEMORY RETRIEVAL",
            "SUB-PHASE 1.D — MULTI-STEP REASONING DAN ANSWER VERIFICATION",
        ):
            self.assertIn(subphase, roadmap)

        # The sub-phases are backlog under Phase 1, not new dispatcher phases
        # and must not reopen implementation-complete Phase 1 or move Phase 8.
        self.assertEqual(8, execution["active_phase"])
        self.assertEqual(list(range(1, 10)), execution["implementation_queue"])
        self.assertEqual([1, 2, 3, 4, 5, 6, 7], execution["implementation_completed_phases"])
        self.assertEqual([0], execution["accepted_phases"])
        phase_one_items = parse_phase_work_items(roadmap)[1]
        self.assertTrue(any(item.startswith("acceptance:") for item in phase_one_items))
        self.assertFalse(any("SUB-PHASE 1." in item for item in phase_one_items))

    def test_native_roadmap_field_variants_are_parsed_without_cross_field_leakage(self):
        roadmap = """FASE 0 — Contract test
Tujuan: prove parser compatibility.
Ruang lingkup: bounded runtime.
Validasi implementasi: regression tests and
    request-response evidence.
Acceptance implementasi fase: exactly-once reply.
Status saat ini: IN PROGRESS.
"""
        items = parse_phase_work_items(roadmap)[0]
        self.assertEqual(3, len(items))
        self.assertTrue(items[0].startswith("ruang lingkup:"))
        self.assertTrue(items[1].startswith("validasi:"))
        self.assertIn("request-response evidence", items[1])
        self.assertTrue(items[2].startswith("acceptance:"))
        self.assertNotIn("Status saat ini", " ".join(items))

    def test_native_phase_heading_summary_does_not_override_detailed_contract(self):
        roadmap = """FASE 0 — Summary heading
Operational preamble only.
FASE 0 — Canonical phase title
Tujuan: prove canonical title.
Ruang lingkup: runtime.
Deliverable: contract.
Validasi: tests.
Acceptance: exact behavior.
"""
        self.assertEqual("Canonical phase title", parse_official_phases(roadmap)[0])
        self.assertEqual(4, len(parse_phase_work_items(roadmap)[0]))

    def test_explicitly_authorized_phase_zero_selects_its_first_work_item(self):
        execution = {
            "schema": 1,
            "roadmap_status": "initialized",
            "accepted_phases": [],
            "active_phase": 0,
            "authorized_phases": [0],
            "authorization": {
                "granted": True,
                "scope": "test fixture only: phase 0 task selection",
            },
        }
        result = select_next_task(sample_roadmap(), execution, {"records": []})
        self.assertEqual("task_assigned", result["status"])
        self.assertEqual(0, result["phase"])
        self.assertEqual("phase-00-task-01", result["task_id"])
        self.assertIn("roadmap phase 0", result["task"].lower())


    def test_durable_ledger_completion_skips_roadmap_task(self):
        result = select_next_task(sample_roadmap(), state(), {"records": []},
                                  completed_task_ids={"phase-03-task-01"})
        self.assertEqual("phase-03-task-02", result["task_id"])

    def test_durable_ledger_blocker_prevents_implicit_retry(self):
        result = select_next_task(sample_roadmap(), state(), {"records": []},
                                  ledger_blocked_task_ids={"phase-03-task-01"})
        self.assertEqual("phase_blocked", result["status"])
        self.assertEqual(["phase-03-task-01"], result["blocked_task_ids"])


    def test_owner_authorized_implementation_queue_dispatches_phase_one_without_accepting_phase_zero(self):
        root = Path(__file__).resolve().parents[1]
        roadmap = (root / "ROADMAP.txt").read_text(encoding="utf-8")
        execution = {
            "schema": 2, "roadmap_status": "active", "dispatch_mode": "implementation_queue",
            "accepted_phases": [], "active_phase": 1,
            "implementation_queue": [1, 2, 3, 4, 5, 6, 7, 8, 9],
            "authorized_phases": [1, 2, 3, 4, 5, 6, 7, 8, 9],
            "authorization": {"granted": True},
        }
        result = select_next_task(roadmap, execution, {"records": []},
                                  {"schema": 2, "verified_existing_tasks": []}, root)
        self.assertEqual("task_assigned", result["status"])
        self.assertEqual(1, result["phase"])
        self.assertEqual("phase-01-task-01", result["task_id"])
        self.assertEqual([], execution["accepted_phases"])
        self.assertIn("implementation-only", result["task"])

    def test_implementation_completed_phases_are_skipped_without_accepting_them(self):
        execution = {
            "schema": 2,
            "roadmap_status": "active",
            "dispatch_mode": "implementation_queue",
            "accepted_phases": [],
            "active_phase": 3,
            "implementation_queue": [1, 2, 3, 4],
            "implementation_completed_phases": [1, 2],
            "authorized_phases": [1, 2, 3, 4],
            "authorization": {"granted": True},
        }
        result = select_next_task(sample_roadmap(), execution, {"records": []})
        self.assertEqual("task_assigned", result["status"])
        self.assertEqual(3, result["phase"])
        self.assertEqual("phase-03-task-01", result["task_id"])
        self.assertEqual([], execution["accepted_phases"])

    def test_implementation_completed_phase_list_must_be_sorted_unique_and_authorized(self):
        execution = {
            "schema": 2,
            "roadmap_status": "active",
            "dispatch_mode": "implementation_queue",
            "accepted_phases": [],
            "active_phase": 3,
            "implementation_queue": [1, 2, 3],
            "implementation_completed_phases": [2, 1],
            "authorized_phases": [1, 2, 3],
            "authorization": {"granted": True},
        }
        with self.assertRaisesRegex(RoadmapError, "implementation_completed_phases"):
            select_next_task(sample_roadmap(), execution, {"records": []})

    def test_implementation_queue_does_not_dispatch_unauthorized_phase(self):
        execution = {
            "schema": 2, "roadmap_status": "active", "dispatch_mode": "implementation_queue",
            "accepted_phases": [], "implementation_queue": [2],
            "authorized_phases": [1], "authorization": {"granted": True},
        }
        result = select_next_task(sample_roadmap(), execution, {"records": []})
        self.assertEqual("waiting_authorization", result["status"])
        self.assertEqual(2, result["phase"])

    def test_implementation_queue_skips_only_merged_tasks_and_never_accepts_phases(self):
        roadmap = sample_roadmap()
        execution = {
            "schema": 2, "roadmap_status": "active", "dispatch_mode": "implementation_queue",
            "accepted_phases": [], "implementation_queue": [3, 4],
            "authorized_phases": [3, 4], "authorization": {"granted": True},
        }
        memory = {"records": [
            {"status": "merged", "task": "[DW_TASK_ID=phase-03-task-01] completed"},
            {"status": "merged", "task": "[DW_TASK_ID=phase-03-task-02] completed"},
        ]}
        result = select_next_task(roadmap, execution, memory)
        self.assertEqual("task_assigned", result["status"])
        self.assertEqual(4, result["phase"])
        self.assertEqual([], execution["accepted_phases"])

if __name__ == "__main__":
    unittest.main()
