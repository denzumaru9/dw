from pathlib import Path
import os
import tempfile
import unittest

from dw_engine.knowledge_paths import checked_knowledge_path


class CheckedKnowledgePathTests(unittest.TestCase):
    def test_rejects_group_writable_ancestor(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "private"
            nested.mkdir(mode=0o700)
            target = nested / "knowledge.sqlite3"
            target.write_bytes(b"fixture")
            root.chmod(0o770)
            try:
                with self.assertRaisesRegex(ValueError, "writable directory"):
                    checked_knowledge_path(target)
            finally:
                root.chmod(0o700)

    def test_allows_sticky_shared_ancestor_with_private_child(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "private"
            nested.mkdir(mode=0o700)
            target = nested / "knowledge.sqlite3"
            target.write_bytes(b"fixture")
            root.chmod(0o1777)
            try:
                self.assertEqual(target, checked_knowledge_path(target))
            finally:
                root.chmod(0o700)

    def test_rejects_non_directory_ancestor(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            not_directory = root / "not-a-directory"
            not_directory.write_text("fixture", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "ancestors must be directories"):
                checked_knowledge_path(not_directory / "knowledge.sqlite3", allow_missing=True)

    def test_rejects_non_regular_final_component(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "knowledge.sqlite3"
            target.mkdir()
            with self.assertRaisesRegex(ValueError, "regular file"):
                checked_knowledge_path(target)


if __name__ == "__main__":
    unittest.main()
