import json
import os
import hashlib
import subprocess
from pathlib import Path
import tempfile
import unittest

from dw_engine.context_recovery import (
    CheckpointError,
    DEFAULT_CHECKPOINT_PATH,
    load_checkpoint,
    recover_checkpoint,
    save_checkpoint,
    validate_checkpoint,
)
from dw_engine.runtime import Runtime, RuntimeConfig


def sample_checkpoint():
    return {
        "project": {"name": "DW", "repository": "denzumaru9/dw"},
        "goal": "Recover verified project context before continuing work.",
        "roadmap": {"active_phase": 7, "accepted_phases": [0]},
        "implementation": {"status": "in_progress"},
        "integration": {"status": "partially_integrated"},
        "git": {"branch": "main", "commit": "a" * 40},
        "validation": {"passed": ["unit"], "pending": ["acceptance"]},
        "decisions": ["Do not infer status from stale memory."],
        "permissions": {"approved_scope": ["context checkpoint module"]},
        "next_tasks": ["Compare checkpoint with current repository."],
        "unknowns": ["End-to-end runtime timing is not yet measured."],
    }


class ContextRecoveryTests(unittest.TestCase):
    def test_round_trip_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            saved = save_checkpoint(Path(directory), sample_checkpoint())
            loaded = load_checkpoint(Path(directory))
        self.assertEqual(1, saved["schema_version"])
        self.assertEqual(sample_checkpoint(), loaded["state"])
        self.assertTrue(loaded["updated_at"])

    def test_recovery_reports_repository_and_roadmap_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            save_checkpoint(Path(directory), sample_checkpoint())
            report = recover_checkpoint(
                Path(directory), current_git_commit="b" * 40, current_active_phase=8
            )
        self.assertFalse(report.safe_to_resume)
        self.assertEqual(2, len(report.mismatches))

    def test_matching_live_state_is_safe_to_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            save_checkpoint(Path(directory), sample_checkpoint())
            report = recover_checkpoint(
                Path(directory), current_git_commit="a" * 40, current_active_phase=7
            )
        self.assertTrue(report.safe_to_resume)
        self.assertEqual((), report.mismatches)

    def test_checkpoint_updates_archive_previous_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            save_checkpoint(root, sample_checkpoint())
            target = root / DEFAULT_CHECKPOINT_PATH
            previous = target.read_bytes()
            changed = sample_checkpoint()
            changed["goal"] = "Updated verified goal."
            save_checkpoint(root, changed)
            archives = list((target.parent / "archive").glob("checkpoint-*.json"))
            self.assertEqual(1, len(archives))
            self.assertEqual(previous, archives[0].read_bytes())
            self.assertEqual(changed, load_checkpoint(root)["state"])

    def test_existing_checkpoint_directory_must_be_private(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            private_root = root / ".dw"
            private_root.mkdir(mode=0o755)
            os.chmod(private_root, 0o755)
            with self.assertRaisesRegex(CheckpointError, "directories must be private"):
                save_checkpoint(root, sample_checkpoint())

    def test_recovery_detects_branch_and_worktree_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoint = sample_checkpoint()
            checkpoint["git"]["working_tree_clean"] = True
            save_checkpoint(root, checkpoint)
            report = recover_checkpoint(
                root,
                current_git_commit="a" * 40,
                current_active_phase=7,
                current_git_branch="feature/recovery",
                current_working_tree_clean=False,
            )
        self.assertFalse(report.safe_to_resume)
        self.assertEqual(2, len(report.mismatches))
        self.assertTrue(any("git.branch" in item for item in report.mismatches))
        self.assertTrue(any("working_tree_clean" in item for item in report.mismatches))

    def test_runtime_checkpoint_is_integrated_and_does_not_store_raw_request(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            (root / "roadmap_execution.json").write_text(
                json.dumps({"active_phase": 7, "accepted_phases": [0], "roadmap_status": "active"}),
                encoding="utf-8",
            )
            (root / "source.py").write_text("value = 1\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "baseline"], cwd=root, check=True)
            state_dir = Path(directory) / "state"
            state_dir.mkdir(mode=0o700)
            runtime = Runtime(RuntimeConfig(root, state_dir / "memory.sqlite3"))
            request = "private prompt must never be stored"
            saved = runtime.save_context_checkpoint(
                lifecycle_status="task_running",
                request_sha256=hashlib.sha256(request.encode("utf-8")).hexdigest(),
                request_chars=len(request),
                task_id="safe-task",
            )
            loaded = load_checkpoint(root)["state"]
        self.assertEqual(".dw/context/checkpoint.json", saved["path"])
        self.assertEqual(7, loaded["roadmap"]["active_phase"])
        self.assertEqual("task_running", loaded["implementation"]["status"])
        self.assertEqual(hashlib.sha256(request.encode("utf-8")).hexdigest(), loaded["goal"]["request_sha256"])
        self.assertFalse(loaded["goal"]["raw_request_stored"])
        self.assertFalse(loaded["permissions"]["checkpoint_is_authorization"])
        self.assertNotIn(request, json.dumps(loaded))

    def test_runtime_recovery_detects_worktree_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            (root / "roadmap_execution.json").write_text(
                json.dumps({"active_phase": 7, "accepted_phases": [0]}), encoding="utf-8"
            )
            source = root / "source.py"
            source.write_text("value = 1\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "baseline"], cwd=root, check=True)
            state_dir = Path(directory) / "state"
            state_dir.mkdir(mode=0o700)
            runtime = Runtime(RuntimeConfig(root, state_dir / "memory.sqlite3"))
            runtime.save_context_checkpoint(lifecycle_status="before_task")
            source.write_text("value = 2\n", encoding="utf-8")
            report = runtime.recover_context_checkpoint()
        self.assertIsNotNone(report)
        self.assertFalse(report.safe_to_resume)
        self.assertTrue(any("working_tree_clean" in item for item in report.mismatches))

    def test_runtime_execute_request_writes_pre_and_post_lifecycle_checkpoints(self):
        from dw_engine.contracts import Task
        from dw_engine.patches import FilePatch, NEW_FILE_PRECONDITION

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            (root / "tests").mkdir(parents=True)
            (root / "roadmap_execution.json").write_text(
                json.dumps({"active_phase": 7, "accepted_phases": [0]}), encoding="utf-8"
            )
            (root / "tests" / "baseline.py").write_text("BASELINE = True\\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "baseline"], cwd=root, check=True)
            state_dir = Path(directory) / "state"
            state_dir.mkdir(mode=0o700)
            runtime = Runtime(RuntimeConfig(root, state_dir / "memory.sqlite3"))
            task = Task(
                id="checkpoint-task",
                title="Add checkpoint integration test fixture",
                allowed_paths=("tests/test_runtime_checkpoint_fixture.py",),
            )
            patch = FilePatch(
                path="tests/test_runtime_checkpoint_fixture.py",
                expected_sha256=NEW_FILE_PRECONDITION,
                content="VALUE = 1\n",
            )
            result = runtime.execute_request(
                "Create a bounded test fixture.",
                [task],
                {task.id: [patch]},
            )
            checkpoint = load_checkpoint(root)["state"]
            ledger_record = runtime.task_ledger.get(task.id)
        self.assertTrue(result["quality"]["passed"])
        self.assertEqual("completed", ledger_record["status"])
        self.assertEqual("request_completed", checkpoint["implementation"]["status"])
        self.assertEqual("passed", checkpoint["validation"]["status"])
        self.assertFalse(checkpoint["goal"]["raw_request_stored"])

    def test_missing_required_section_is_rejected(self):
        checkpoint = sample_checkpoint()
        del checkpoint["validation"]
        with self.assertRaises(CheckpointError):
            validate_checkpoint(checkpoint)

    def test_credential_like_fields_are_rejected(self):
        checkpoint = sample_checkpoint()
        checkpoint["integration"]["api_key"] = "must-not-be-stored"
        with self.assertRaises(CheckpointError):
            validate_checkpoint(checkpoint)

    def test_path_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(CheckpointError):
                save_checkpoint(Path(directory), sample_checkpoint(), relative_path="../checkpoint.json")

    def test_symlink_target_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            outside = root / "outside.json"
            outside.write_text("{}", encoding="utf-8")
            link = root / "checkpoint.json"
            link.symlink_to(outside)
            with self.assertRaises(CheckpointError):
                save_checkpoint(root, sample_checkpoint(), relative_path="checkpoint.json")

    def test_checkpoint_file_is_owner_only(self):
        with tempfile.TemporaryDirectory() as directory:
            save_checkpoint(Path(directory), sample_checkpoint())
            mode = os.stat(Path(directory) / DEFAULT_CHECKPOINT_PATH).st_mode & 0o777
        self.assertEqual(0o600, mode)

    def test_corrupt_or_future_schema_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / DEFAULT_CHECKPOINT_PATH
            target.parent.mkdir(parents=True)
            target.write_text(json.dumps({"schema_version": 999, "updated_at": "now", "state": {}}), encoding="utf-8")
            with self.assertRaises(CheckpointError):
                load_checkpoint(Path(directory))


if __name__ == "__main__":
    unittest.main()
