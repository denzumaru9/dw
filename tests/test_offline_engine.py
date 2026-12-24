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

    def test_android_contracts_reject_missing_task_service_appcompat_and_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "src/android/app"
            source_dir = app / "src/main/java/com/dw/app"
            source_dir.mkdir(parents=True)
            (app / "build.gradle").write_text("dependencies { implementation 'androidx.room:room-runtime:2.6.1' }", encoding="utf-8")
            candidate = [{"path": "src/android/app/src/main/java/com/dw/app/DwControlActivity.java",
                          "content": "package com.dw.app;\nimport androidx.appcompat.app.AppCompatActivity;\nimport com.dw.app.services.TaskService;\nclass DwControlActivity extends AppCompatActivity { int x = R.layout.activity_dw_control; }\n"}]
            error = gemini_runner.validate_android_contracts(candidate, root=root)
            self.assertTrue(
                "unresolved project import" in error
                or "undeclared AndroidX AppCompat dependency" in error
                or "missing Android layout resource" in error
            )


    def test_external_providers_are_off_by_default(self):
        env = {"GEMINI_API_KEY": "present", "GROQ_API_KEY": "present"}
        self.assertEqual(llm_provider.configured_providers(env), [])

    def test_local_reviewer_uses_distinct_model_setting(self):
        env = {"DW_LOCAL_MODEL": "local-coder", "DW_REVIEW_LOCAL_MODEL": "local-reviewer"}
        self.assertEqual(llm_provider.model_for("local", env, review=True), "local-reviewer")

    def test_local_runtime_rejects_malformed_port(self):
        with self.assertRaises(llm_provider.ProviderError):
            llm_provider._openai_request("local", "hello", "model", {"DW_LOCAL_MODEL_URL": "http://localhost:notaport/v1/chat/completions"}, False)

    def test_local_runtime_rejects_redirects(self):
        handler = llm_provider._RejectRedirects()
        self.assertIsNone(handler.redirect_request(None, None, 302, "Found", {}, "https://example.com/steal"))

    def test_local_runtime_rejects_remote_endpoint(self):
        with self.assertRaises(llm_provider.ProviderError):
            llm_provider._openai_request(
                "local", "hello", "model",
                {"DW_LOCAL_MODEL_URL": "https://example.com/v1/chat/completions"},
                False,
            )

    @patch("llm_provider.build_opener")
    def test_local_runtime_uses_loopback_without_api_key(self, mocked_build_opener):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size=-1): return b'{"choices":[{"message":{"content":"local result"}}]}'
        mocked_build_opener.return_value.open.return_value = Response()
        result = llm_provider._openai_request(
            "local", "hello", "local-coder",
            {"DW_LOCAL_MODEL_URL": "http://localhost:8080/v1/chat/completions"},
            False,
        )
        self.assertEqual(result, "local result")
        request = mocked_build_opener.return_value.open.call_args.args[0]
        self.assertNotIn("Authorization", request.headers)
        mocked_build_opener.assert_called_once()

if __name__ == "__main__":
    unittest.main()



class DeterministicRecoveryTests(unittest.TestCase):
    def test_patch_generation_exhaustion_is_non_retryable_and_keeps_local_policy(self):
        report = recovery_agent.classify_failure(
            {"worker": "PATCH_GENERATION_FAILED: bounded local attempts exhausted"},
            env={"DW_EXTERNAL_AI_ENABLED": "false"},
            coder_provider="local",
        )
        self.assertEqual(report["failure_category"], "local_patch_generation_exhausted")
        self.assertFalse(report["retryable"])
        self.assertFalse(report["provider_fallback_allowed"])
        self.assertIn("blocked", report["recommended_next_step"].lower())

    def test_local_transport_timeout_is_not_misclassified_as_patch_quality(self):
        report = recovery_agent.classify_failure(
            {"worker": "LLM provider=local failed: local: network error: timed out\\nPATCH_GENERATION_FAILED: attempts exhausted"},
            env={"DW_EXTERNAL_AI_ENABLED": "false"},
            coder_provider="local",
        )
        self.assertEqual("local_runtime_unavailable", report["failure_category"])
        self.assertTrue(report["retryable"])
        self.assertFalse(report["provider_fallback_allowed"])

    def test_default_recovery_writes_report_without_invoking_any_model(self):
        import os
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (
                patch.object(recovery_agent, "ROOT", root),
                patch.object(recovery_agent, "read_tail", side_effect=lambda name: "Coder provider=local\nPATCH_GENERATION_FAILED: candidate rejected" if name == "worker-output.log" else ""),
                patch.object(recovery_agent.subprocess, "run", return_value=SimpleNamespace(stdout="", returncode=0)),
                patch.object(recovery_agent, "generate_text") as generate,
                patch.dict(os.environ, {"DW_EXTERNAL_AI_ENABLED": "false"}, clear=False),
            ):
                result = recovery_agent.main([])
            generate.assert_not_called()
            self.assertEqual(result, 0)
            saved = json.loads((root / "recovery-report.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["recovery_provider"], "deterministic")
            self.assertIsNone(saved["recovery_model"])
            self.assertEqual(saved["failure_category"], "local_patch_generation_exhausted")
