import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import local_coding_engine as engine
import gemini_runner
import llm_provider
import recovery_agent


class OfflineEngineTests(unittest.TestCase):
    def test_repository_index_and_python_ast_symbols(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sample.py").write_text("class Worker:\n    def run(self):\n        return 1\n", encoding="utf-8")
            index = engine.repository_index(root)
            self.assertEqual(index["file_count"], 1)
            self.assertIn({"path": "sample.py", "name": "Worker", "kind": "ClassDef", "line": 1}, index["python_symbols"])
            self.assertTrue(any(item["name"] == "run" for item in index["python_symbols"]))

    def test_acceptance_blocks_when_validators_were_not_run(self):
        gate = engine.acceptance_gate({"file_count": 1}, [], [])
        self.assertEqual(gate["verdict"], "BLOCKED")
        self.assertEqual(gate["criteria"][-1]["status"], "NOT_RUN")

    def test_python_syntax_error_is_blocking(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "broken.py").write_text("def broken(:\n", encoding="utf-8")
            findings = engine.analyze_python(root)
            self.assertEqual(findings[0].code, "PYTHON_SYNTAX")
            self.assertEqual(findings[0].severity, "HIGH")

    def test_offline_mode_excludes_every_external_provider(self):
        env = {
            "DW_EXTERNAL_AI_ENABLED": "false",
            "DW_LOCAL_MODEL_URL": "http://127.0.0.1:8080/v1/chat/completions",
            "GEMINI_API_KEY": "must-not-be-used",
            "GROQ_API_KEY": "must-not-be-used",
            "OPENROUTER_API_KEY": "must-not-be-used",
            "INFERWAY_API_KEY": "must-not-be-used",
        }
        # An endpoint alone is not enough: coder inference requires an explicit
        # model name, and API keys must never enable hosted providers.
        self.assertEqual(llm_provider.configured_providers(env), [])
        configured = {**env, "DW_LOCAL_MODEL": "offline-coder-test"}
        self.assertEqual(llm_provider.configured_providers(configured), ["local"])
        self.assertEqual(llm_provider.configured_providers({**configured, "DW_LOCAL_MODEL_URL": ""}), [])


    def test_android_context_bundle_includes_manifest_dependencies_and_sibling_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "src/android/app"
            source_dir = app / "src/main/java/com/dw/app"
            source_dir.mkdir(parents=True)
            (app / "src/main/AndroidManifest.xml").write_text("<manifest />", encoding="utf-8")
            (app / "build.gradle").write_text("implementation 'androidx.room:room-runtime:2.6.1'", encoding="utf-8")
            (source_dir / "MainActivity.java").write_text("package com.dw.app; class MainActivity {}", encoding="utf-8")
            (source_dir / "GitHubTokenStore.java").write_text("package com.dw.app; class GitHubTokenStore {}", encoding="utf-8")
            context = gemini_runner.android_context_bundle(root, "src/android/app/src/main/java/com/dw/app/MainActivity.java")
            self.assertIn("AndroidManifest.xml", context)
            self.assertIn("androidx.room:room-runtime", context)
            self.assertIn("GitHubTokenStore.java", context)

    def test_patch_locality_rejects_destructive_whole_file_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "src/android/app/src/main/java/com/dw/app/DwControlActivity.java"
            path.parent.mkdir(parents=True)
            original = "\n".join(f"    existingMethod{i}();" for i in range(180)) + "\n"
            path.write_text(original, encoding="utf-8")
            candidate = [{"path": "src/android/app/src/main/java/com/dw/app/DwControlActivity.java",
                          "content": "package com.dw.app;\nclass DwControlActivity {}\n"}]
            error = gemini_runner.validate_patch_locality(candidate, root=root)
            self.assertIn("whole-file rewrite rejected", error)
