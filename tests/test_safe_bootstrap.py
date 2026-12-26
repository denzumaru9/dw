import json
import tempfile
import unittest
from pathlib import Path

from dw_engine.contracts import Task
from dw_engine.execution import execute_task_patches
from dw_engine.patches import FilePatch, NEW_FILE_PRECONDITION, PatchError
from dw_engine.safe_bootstrap import is_authorized_new_file, parse_bootstrap_allowed_paths
import gemini_runner


class SafeBootstrapAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "src" / "features").mkdir(parents=True)

    def tearDown(self):
        self.temp.cleanup()

    def parse(self, paths):
        return parse_bootstrap_allowed_paths(json.dumps(paths), self.root)

    def test_exact_path_is_authorized_only_while_absent(self):
        grants, error = self.parse(["src/features/generated.py"])
        self.assertIsNone(error)
        self.assertTrue(is_authorized_new_file("src/features/generated.py", self.root, grants))
        self.assertFalse(is_authorized_new_file("src/features/other.py", self.root, grants))
        (self.root / "src/features/generated.py").write_text("existing", encoding="utf-8")
        self.assertFalse(is_authorized_new_file("src/features/generated.py", self.root, grants))

    def test_runner_accepts_only_the_pre_authorized_new_path(self):
        grants, error = self.parse(["src/features/generated.py"])
        self.assertIsNone(error)
        candidate = {
            "summary": "Creates a focused production helper module for the assigned task.",
            "changes": [{"path": "src/features/generated.py", "content": "def ready():\n    return True\n"}],
        }
        changes, rejection = gemini_runner.inspect_candidate(
            candidate, [], root=self.root, task="Create a ready helper",
            allowed_targets=set(grants), allowed_new_paths=grants,
        )
        self.assertIsNone(rejection)
        self.assertEqual("src/features/generated.py", changes[0]["path"])

    def test_runner_rejects_model_expansion_beyond_the_grant(self):
        grants, error = self.parse(["src/features/generated.py"])
        self.assertIsNone(error)
        candidate = {
            "summary": "Creates a focused production helper module for the assigned task.",
            "changes": [{"path": "src/features/other.py", "content": "def ready():\n    return True\n"}],
        }
        changes, rejection = gemini_runner.inspect_candidate(
            candidate, [], root=self.root, task="Create a ready helper",
            allowed_targets=set(grants), allowed_new_paths=grants,
        )
        self.assertIsNone(changes)
        self.assertIn("not relevant to this task", rejection)

    def test_empty_grant_means_no_new_files(self):
        grants, error = parse_bootstrap_allowed_paths("", self.root)
        self.assertIsNone(error)
        self.assertEqual(frozenset(), grants)
        self.assertFalse(is_authorized_new_file("src/features/new.py", self.root, grants))

    def test_invalid_json_and_non_list_fail_closed(self):
        for raw in ("not-json", "{}", '"src/features/new.py"', "[]"):
            grants, error = parse_bootstrap_allowed_paths(raw, self.root)
            self.assertIsNotNone(error)
            self.assertEqual(frozenset(), grants)

    def test_rejects_wildcards_traversal_and_non_normalized_paths(self):
        for path in ("src/features/*.py", "src/../outside.py", "src//features/new.py", "src\\features\\new.py", "/tmp/new.py"):
            grants, error = self.parse([path])
            self.assertIsNotNone(error, path)
            self.assertEqual(frozenset(), grants)

    def test_rejects_sensitive_paths_extensions_and_manifests(self):
        for path in (
            "src/auth/handler.py",
            "src/auth.py",
            "src/security/policy.py",
            "src/credentials/token.json",
            "src/features/secret_config.py",
            "src/features/private.key",
            "src/features/.env",
            "src/features/package.json",
            "src/features/yarn.lock",
            "src/features/deploy.py",
            "src/features/new.exe",
        ):
            grants, error = self.parse([path])
            self.assertIsNotNone(error, path)
            self.assertEqual(frozenset(), grants)

    def test_rejects_existing_target_and_missing_parent(self):
        (self.root / "src/features/existing.py").write_text("x", encoding="utf-8")
        for path in ("src/features/existing.py", "src/missing/new.py"):
            grants, error = self.parse([path])
            self.assertIsNotNone(error, path)
            self.assertEqual(frozenset(), grants)

    def test_rejects_symlinked_parent(self):
        import shutil
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside)
        link = self.root / "src" / "linked"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are unavailable on this platform")
        grants, error = self.parse(["src/linked/new.py"])
        self.assertIsNotNone(error)
        self.assertEqual(frozenset(), grants)

    def test_actual_dw_patch_engine_creates_only_the_granted_new_file(self):
        import subprocess
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        task = Task(
            id="safe-bootstrap-test",
            title="Create one pre-authorized implementation file",
            allowed_paths=("src/features/generated.py",),
        )
        patch = FilePatch(
            path="src/features/generated.py",
            expected_sha256=NEW_FILE_PRECONDITION,
            content="def ready():\n    return True\n",
        )
        changed = execute_task_patches(self.root, task, [patch])
        self.assertEqual(["src/features/generated.py"], changed)
        created = self.root / "src/features/generated.py"
        self.assertEqual("def ready():\n    return True\n", created.read_text(encoding="utf-8"))
        with self.assertRaises(PatchError):
            execute_task_patches(self.root, task, [patch])
        self.assertEqual("def ready():\n    return True\n", created.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
