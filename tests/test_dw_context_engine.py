import tempfile
import unittest
from pathlib import Path

from dw_context_engine import (
    build_roadmap_context, analyze_task_intent, extract_task_metadata,
    infer_domains, rank_repository_targets, render_context_report, tokenize,
)


class DwContextEngineTests(unittest.TestCase):
    def test_extracts_task_and_phase_metadata(self):
        data = extract_task_metadata(
            "[DW_TASK_ID=phase-03-task-01] [ROADMAP_PHASE=3] Improve repository indexing"
        )
        self.assertEqual("phase-03-task-01", data["task_id"])
        self.assertEqual(3, data["phase"])
        self.assertIn("Improve repository indexing", data["text"])

    def test_roadmap_context_resolves_dw_phase_and_worker_state(self):
        roadmap = """A. GRAFIK ROADMAP RESMI
Fase 0 — Bootstrap
Fase 3 — Task Planning & Dispatch
STATUS ROADMAP
WORK BREAKDOWN PER FASE
FASE 3 — Task Planning
- Implement deterministic task selection
- Add dependency ordering regression tests
ATURAN DEPENDENCY DAN ANTI-DEVIASI
"""
        context = build_roadmap_context(
            "[DW_TASK_ID=phase-03-task-02] [ROADMAP_PHASE=3] Add dependency tests",
            roadmap,
            {"accepted_phases": [0, 1], "authorized_phases": [3]},
            {"records": [{"status": "merged", "task": "[DW_TASK_ID=phase-03-task-01] merged"}],
             "blocked_task_ids": ["phase-03-task-01"]},
        )
        self.assertEqual("Task Planning", context["official_phase_name"])
        self.assertEqual(2, len(context["phase_work_items"]))
        self.assertIn(3, context["authorized_phases"])
        self.assertIn("phase-03-task-01", context["merged_task_ids"])
        self.assertIn("phase-03-task-01", context["blocked_task_ids"])
        self.assertTrue(context["roadmap_available"])

    def test_roadmap_context_accepts_markdown_tahap_sections(self):
        sections = ["# Roadmap POS"]
        for phase in range(13):
            sections.extend([
                f"## Tahap {phase} — Tahap {phase}",
                f"- Item fase {phase}",
            ])
            if phase == 6:
                sections.extend([
                    "### Aturan durasi penitipan",
                    "- Sisa durasi 6 jam atau lebih menambah satu hari tagihan.",
                ])
        roadmap = "\n".join(sections)
        context = build_roadmap_context(
            "[DW_TASK_ID=pos-phase-06] [ROADMAP_PHASE=6] Perbaiki aturan durasi penitipan",
            roadmap,
            {"accepted_phases": [], "authorized_phases": [6]},
        )
        self.assertEqual("Tahap 6", context["official_phase_name"])
        self.assertTrue(context["roadmap_available"])
        self.assertEqual([6], context["authorized_phases"])
        self.assertIn("Item fase 6", context["phase_work_items"])
        self.assertTrue(any("6 jam" in item.lower() for item in context["phase_work_items"]))
        self.assertNotIn("Item fase 7", context["phase_work_items"])

    def test_task_intent_reports_action_domain_and_missing_acceptance(self):
        brief = analyze_task_intent(
            "[DW_TASK_ID=phase-03-task-01] [ROADMAP_PHASE=3] Implement repository context indexing"
        )
        self.assertIn("implement", brief["actions"])
        self.assertIn("repository_context", brief["domains"])
        self.assertIn("task description does not state an observable expected behavior", brief["ambiguity"])

    def test_tokenizer_splits_camel_and_snake_case_repository_symbols(self):
        tokens = tokenize("repositoryContext provider_endpoint")
        self.assertTrue({"repository", "context", "provider", "endpoint"}.issubset(tokens))

    def test_repository_task_infers_context_domain(self):
        domains = infer_domains("Improve repository context indexing and evidence ranking")
        self.assertIn("repository_context", domains)

    def test_context_ranker_prefers_relevant_engine_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            context = root / "src/context"
            runtime = root / "src/runtime"
            context.mkdir(parents=True)
            runtime.mkdir(parents=True)
            (context / "index.py").write_text(
                "class RepositoryIndex: evidence context index source ranking",
                encoding="utf-8",
            )
            (runtime / "provider_runtime.py").write_text(
                "provider model inference endpoint runtime",
                encoding="utf-8",
            )
            paths = ["src/context/index.py", "src/runtime/provider_runtime.py"]
            result = rank_repository_targets(
                "[DW_TASK_ID=phase-03-task-01] [ROADMAP_PHASE=3] Improve repository context indexing",
                paths, root,
            )
            ranked = [item["path"] for item in result["ranked_targets"]]
            self.assertEqual(paths[0], ranked[0])
            # The evidence is relevant but not strong enough to claim high confidence.
            self.assertEqual("medium", result["confidence"])
            self.assertFalse(result["requires_context_review"])

    def test_dependency_graph_adds_related_read_only_context_without_widening_targets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source_dir = root / "src"
            source_dir.mkdir()
            feature = source_dir / "feature.py"
            dependency = source_dir / "dependency.py"
            unrelated = source_dir / "unrelated.py"
            feature.write_text(
                "from src.dependency import dependency_helper\\n"
                "def build_repository_context():\\n"
                "    return dependency_helper()  # indexing evidence ranking\\n",
                encoding="utf-8",
            )
            dependency.write_text(
                "def dependency_helper():\\n    return 1\\n",
                encoding="utf-8",
            )
            unrelated.write_text("def unrelated():\\n    return 0\\n", encoding="utf-8")
            tracked = [
                "src/feature.py",
                "src/dependency.py",
                "src/unrelated.py",
            ]

            result = rank_repository_targets(
                "Improve repository context indexing and evidence ranking",
                tracked,
                root,
            )

            target_paths = [item["path"] for item in result["ranked_targets"]]
            context_paths = [item["path"] for item in result["graph_related_targets"]]
            self.assertIn("src/feature.py", target_paths)
            self.assertIn("src/dependency.py", context_paths)
            self.assertNotIn("src/unrelated.py", context_paths)
            self.assertNotIn("src/dependency.py", target_paths)
            self.assertEqual("ready", result["graph_ranking_status"])
            report = render_context_report(result)
            self.assertIn("Related dependency context (read-only; not patch targets)", report)
            self.assertIn("src/dependency.py", report)

    def test_low_evidence_is_flagged_instead_of_silent_guess(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "src/random.py"
            path.parent.mkdir(parents=True)
            path.write_text("unrelated = True", encoding="utf-8")
            result = rank_repository_targets("Build an unknown capability", [path.relative_to(root).as_posix()], root)
            self.assertEqual("low", result["confidence"])
            self.assertTrue(result["requires_context_review"])
            self.assertIn("CONTEXT REVIEW REQUIRED", render_context_report(result))


if __name__ == "__main__":
    unittest.main()
