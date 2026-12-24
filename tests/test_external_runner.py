import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dw_engine.runner import resolve_memory_path, run_external, state_directory


def make_repo(root: Path) -> Path:
    root.mkdir(parents=True)
    (root / "src").mkdir()
    source = root / "src" / "app.py"
    source.write_text("VALUE = 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.email", "runner@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.name", "Runner Test"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "baseline"], check=True)
    return source


class ExternalRunnerTests(unittest.TestCase):
    def test_memory_is_stable_private_and_outside_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            target = base / "target"
            make_repo(target)
            home = base / "home"
            with patch("dw_engine.runner.Path.home", return_value=home):
                state = state_directory(target)
                memory = resolve_memory_path(target)
                self.assertEqual(state, state_directory(target))
                self.assertTrue(memory.is_relative_to(state))
                self.assertFalse(memory.is_relative_to(target))
                if os.name == "posix":
                    self.assertEqual(state.stat().st_mode & 0o777, 0o700)

    def test_explicit_memory_inside_target_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target"
            make_repo(target)
            with patch("dw_engine.runner.Path.home", return_value=Path(tmp) / "home"):
                with self.assertRaisesRegex(RuntimeError, "outside the target checkout"):
                    resolve_memory_path(target, target / ".dw" / "memory.sqlite")

    def test_dirty_target_is_rejected_before_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target"
            source = make_repo(target)
            source.write_text("VALUE = 2\n", encoding="utf-8")
            with patch("dw_engine.runner.Path.home", return_value=Path(tmp) / "home"):
                with self.assertRaisesRegex(RuntimeError, "clean working tree"):
                    run_external(target, "Update value")

    def test_dw_repository_is_never_an_external_target(self):
        root = Path(__file__).resolve().parents[1]
        with self.assertRaisesRegex(RuntimeError, "self-modification is disabled"):
            run_external(root, "Modify DW")

    def test_exports_validated_patch_without_modifying_target_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            target = base / "target"
            source = make_repo(target)
            home = base / "home"

            def fake_generate(worktree, memory, *, task, run_id):
                path = worktree / "src" / "app.py"
                path.write_text("VALUE = 2\n", encoding="utf-8")
                diff = subprocess.run(
                    ["git", "diff", "--binary", "HEAD", "--"],
                    cwd=worktree, capture_output=True, check=True,
                ).stdout
                return {
                    "diff_sha256": hashlib.sha256(diff).hexdigest(),
                    "changed_paths": ["src/app.py"],
                }

            with patch("dw_engine.runner.Path.home", return_value=home), \
                 patch("dw_engine.workflow.generate", side_effect=fake_generate):
                result = run_external(target, "Change VALUE to 2")

            self.assertEqual(result["status"], "validated_patch_ready")
            self.assertFalse(result["applied"])
            self.assertFalse(result["committed"])
            self.assertFalse(result["pushed"])
            self.assertEqual(source.read_text(encoding="utf-8"), "VALUE = 1\n")
            self.assertNotIn("reviewed_paths", result)
            self.assertTrue(Path(result["patch_file"]).is_file())
            self.assertTrue(Path(result["report_file"]).is_file())
            report = json.loads(Path(result["report_file"]).read_text(encoding="utf-8"))
            self.assertEqual(report["diff_sha256"], result["diff_sha256"])
            if os.name == "posix":
                self.assertEqual(Path(result["patch_file"]).stat().st_mode & 0o777, 0o600)
            worktrees = subprocess.run(
                ["git", "worktree", "list", "--porcelain"],
                cwd=target, capture_output=True, text=True, check=True,
            ).stdout
            self.assertEqual(worktrees.count("worktree "), 1)


if __name__ == "__main__":
    unittest.main()
