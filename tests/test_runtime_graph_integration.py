import tempfile
import unittest
from pathlib import Path

from dw_engine.patches import FilePatch, PatchError, apply_patches, sha256_text
from dw_engine.runtime import Runtime, RuntimeConfig


MODULE_CONTENT = "def work(): return 1\n"


class RuntimeGraphIntegrationTests(unittest.TestCase):
    def test_discovery_returns_and_journals_graph(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "module.py").write_text(MODULE_CONTENT, encoding="utf-8")
            runtime = Runtime(RuntimeConfig(root, root / ".dw" / "memory.sqlite"))

            result = runtime.discover()

            self.assertIn("graph", result)
            self.assertTrue(any(node["kind"] == "symbol" for node in result["graph"]["nodes"]))
            events = runtime.memory.events(10)
            event = next(item for item in events if item["kind"] == "repository_inventory")
            self.assertGreaterEqual(event["payload"]["graph_nodes"], 2)

    def test_file_patch_applies_only_with_matching_sha256_precondition(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "module.py"
            target.write_text(MODULE_CONTENT, encoding="utf-8")
            replacement = "def helper(): return 42\n"

            changed = apply_patches(
                root,
                [FilePatch(
                    path="module.py",
                    expected_sha256=sha256_text(MODULE_CONTENT),
                    content=replacement,
                )],
            )

            self.assertEqual(changed, ["module.py"])
            self.assertEqual(target.read_text(encoding="utf-8"), replacement)

    def test_file_patch_rejects_stale_sha256_without_mutating_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "module.py"
            target.write_text(MODULE_CONTENT, encoding="utf-8")

            with self.assertRaisesRegex(PatchError, "Stale patch precondition"):
                apply_patches(
                    root,
                    [FilePatch(
                        path="module.py",
                        expected_sha256="0" * 64,
                        content="def helper(): return 42\n",
                    )],
                )

            self.assertEqual(target.read_text(encoding="utf-8"), MODULE_CONTENT)


if __name__ == "__main__":
    unittest.main()
