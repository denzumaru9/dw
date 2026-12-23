import tempfile
import unittest
from pathlib import Path

from dw_engine.search import search_repository


class RepositorySearchTests(unittest.TestCase):
    def test_search_is_bounded_and_returns_relative_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "app.py").write_text("def calculate_total():\n    return 42\n", encoding="utf-8")
            result = search_repository(root, "calculate_total")
            self.assertEqual(1, result["match_count"])
            self.assertEqual("src/app.py", result["matches"][0]["path"])
            self.assertEqual(1, result["matches"][0]["line"])

    def test_path_prefix_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                search_repository(Path(tmp), "needle", path_prefix="../outside")

    def test_secret_like_content_is_redacted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "settings.py").write_text('TOKEN = "ghp_' + "A" * 36 + '"\n', encoding="utf-8")
            result = search_repository(root, "ghp_")
            self.assertEqual("[redacted: sensitive-looking content]", result["matches"][0]["excerpt"])

    def test_secret_files_are_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "private.key").write_text("private material", encoding="utf-8")
            result = search_repository(root, "private")
            self.assertEqual(0, result["match_count"])


    def test_path_prefix_limits_search_to_subtree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "docs").mkdir()
            (root / "src" / "app.py").write_text("NEEDLE = 1\n", encoding="utf-8")
            (root / "docs" / "notes.py").write_text("NEEDLE = 2\n", encoding="utf-8")
            result = search_repository(root, "NEEDLE", path_prefix="src")
            self.assertEqual(["src/app.py"], [item["path"] for item in result["matches"]])
