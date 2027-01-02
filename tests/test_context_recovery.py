import json
import os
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
