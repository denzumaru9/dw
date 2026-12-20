import tempfile
import unittest
from pathlib import Path

from dw_context_engine import build_roadmap_context, analyze_task_intent, extract_task_metadata, infer_domains, rank_repository_targets, render_context_report, tokenize


class DwContextEngineTests(unittest.TestCase):
    def test_extracts_task_and_phase_metadata(self):
        data = extract_task_metadata(
            "[DW_TASK_ID=phase-03-task-01] [ROADMAP_PHASE=3] Define creator identity"
        )
        self.assertEqual("phase-03-task-01", data["task_id"])
        self.assertEqual(3, data["phase"])
        self.assertIn("Define creator identity", data["text"])

    def test_roadmap_context_resolves_official_phase_and_worker_state(self):
        roadmap = """A. GRAFIK ROADMAP RESMI
Fase 0 — Stabilization
Fase 3 — Creator Identity & Critical Security
STATUS ROADMAP
WORK BREAKDOWN PER FASE
FASE 3 — Creator Identity
- Define Creator identity and account lifecycle
- Add authorization regression tests
ATURAN DEPENDENCY DAN ANTI-DEVIASI
"""
        context = build_roadmap_context(
            "[DW_TASK_ID=phase-03-task-02] [ROADMAP_PHASE=3] Add authorization tests",
            roadmap,
            {"accepted_phases": [0, 1], "authorized_phases": [3]},
            {"records": [{"status": "merged", "task": "[DW_TASK_ID=phase-03-task-01] merged"}],
             "blocked_task_ids": ["phase-03-task-01"]},
        )
        self.assertEqual("Creator Identity & Critical Security", context["official_phase_name"])
        self.assertEqual(2, len(context["phase_work_items"]))
        self.assertIn(3, context["authorized_phases"])
        self.assertIn("phase-03-task-01", context["merged_task_ids"])
        self.assertIn("phase-03-task-01", context["blocked_task_ids"])
        self.assertTrue(context["roadmap_available"])

    def test_task_intent_reports_action_domain_and_missing_acceptance(self):
        brief = analyze_task_intent(
            "[DW_TASK_ID=phase-03-task-01] [ROADMAP_PHASE=3] Define creator identity and account lifecycle"
        )
        self.assertIn("define", brief["actions"])
        self.assertIn("creator_identity_auth", brief["domains"])
        self.assertIn("task description does not state an observable expected behavior", brief["ambiguity"])

    def test_tokenizer_splits_camel_and_snake_case_repository_symbols(self):
        tokens = tokenize("ownerIdentityStore provider_user_id")
        self.assertTrue({"owner", "identity", "store", "provider", "user", "id"}.issubset(tokens))

    def test_identity_task_infers_auth_domain(self):
        domains = infer_domains("Define Creator identity and account lifecycle with authorization")
        self.assertIn("creator_identity_auth", domains)

    def test_auth_task_ranks_auth_files_above_unrelated_android_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            auth = root / "apps/orchestrator/src/auth"
            android = root / "apps/android/app/src/main/java/com/encep/app"
            auth.mkdir(parents=True)
            android.mkdir(parents=True)
            (auth / "owner-identity-store.ts").write_text(
                "export class OwnerIdentityStore { creator identity lifecycle principal auth }",
                encoding="utf-8",
            )
            (auth / "owner-lifecycle-authorizer.ts").write_text(
                "authorization authorizer account creator owner session identity",
                encoding="utf-8",
            )
            (android / "CoreIntelligenceAnalyzer.java").write_text(
                "Analyze generic application intelligence and screen content",
                encoding="utf-8",
            )
            paths = [
                "apps/orchestrator/src/auth/owner-identity-store.ts",
                "apps/orchestrator/src/auth/owner-lifecycle-authorizer.ts",
                "apps/android/app/src/main/java/com/encep/app/CoreIntelligenceAnalyzer.java",
            ]
            result = rank_repository_targets(
                "[DW_TASK_ID=phase-03-task-01] [ROADMAP_PHASE=3] Define Creator identity and account lifecycle",
                paths, root,
            )
            ranked = [item["path"] for item in result["ranked_targets"]]
            self.assertIn(paths[0], ranked[:2])
            self.assertIn(paths[1], ranked[:2])
            self.assertNotIn(paths[2], ranked[:2])
            self.assertEqual("high", result["confidence"])
            self.assertFalse(result["requires_context_review"])

    def test_low_evidence_is_flagged_instead_of_silent_guess(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "apps/orchestrator/src/random.ts"
            path.parent.mkdir(parents=True)
            path.write_text("export const unrelated = true", encoding="utf-8")
            result = rank_repository_targets("Build the missing capability", [path.relative_to(root).as_posix()], root)
            self.assertEqual("low", result["confidence"])
            self.assertTrue(result["requires_context_review"])
            self.assertIn("CONTEXT REVIEW REQUIRED", render_context_report(result))


if __name__ == "__main__":
    unittest.main()
