import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("dw_hosted_gguf", ROOT / "scripts" / "dw_hosted_gguf.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class HostedGGUFVariantTests(unittest.TestCase):
    def test_15b_variant_pins_upstream_q4_k_m_and_apache_license(self):
        config = MODULE.get_model_config("1.5b")
        self.assertEqual(config["repo"], "Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF")
        self.assertEqual(config["file"], "qwen2.5-coder-1.5b-instruct-q4_k_m.gguf")
        self.assertEqual(config["license"], "Apache-2.0")
        self.assertGreaterEqual(config["min_size"], 1_000_000_000)

    def test_15b_instruct_variant_pins_official_gguf_and_apache_license(self):
        config = MODULE.get_model_config("1.5b-instruct")
        self.assertEqual(config["repo"], "Qwen/Qwen2.5-1.5B-Instruct-GGUF")
        self.assertEqual(config["file"], "qwen2.5-1.5b-instruct-q4_k_m.gguf")
        self.assertEqual(config["license"], "Apache-2.0")
        self.assertGreaterEqual(config["min_size"], 1_050_000_000)
        self.assertLessEqual(config["max_size"], 1_200_000_000)

    def test_3b_variant_pins_upstream_q4_k_m_and_research_license(self):
        config = MODULE.get_model_config("3b")
        self.assertEqual(config["repo"], "Qwen/Qwen2.5-Coder-3B-Instruct-GGUF")
        self.assertEqual(config["file"], "qwen2.5-coder-3b-instruct-q4_k_m.gguf")
        self.assertEqual(config["license"], "qwen-research")
        self.assertEqual(config["expected_size_bytes"], 2_104_932_800)
        self.assertEqual(config["sha256"], "724fb256bec1ff062b2f65e4569e871ad2e95ab2a3989723d1769c54294730b7")
        self.assertEqual(config["source_revision"], "f74adce6aa16316c625447af059dbebe4983757c")
        self.assertGreaterEqual(config["min_size"], 1_900_000_000)

    def test_default_variant_is_qwen_15b_and_05b_is_removed(self):
        config = MODULE.get_model_config()
        self.assertEqual(config["variant"], "1.5b")
        self.assertEqual(config["repo"], "Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF")
        with self.assertRaises(RuntimeError):
            MODULE.get_model_config("0.5b")

    def test_unknown_variant_is_rejected(self):
        with self.assertRaises(RuntimeError):
            MODULE.get_model_config("9b")

    def test_verify_checks_variant_size_and_sha256(self):
        config = {"variant": "test", "file": "model.gguf", "min_size": 1, "max_size": 20}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.gguf"
            path.write_bytes(b"test-model")
            manifest = {
                "model_variant": "test",
                "model": {
                    "model.gguf": {
                        "size_bytes": path.stat().st_size,
                        "sha256": MODULE.digest(path),
                    }
                },
            }
            result = MODULE.verify(path, manifest, config)
            self.assertEqual(result["file"], "model.gguf")
            manifest["model"]["model.gguf"]["sha256"] = "0" * 64
            with self.assertRaises(RuntimeError):
                MODULE.verify(path, manifest, config)

    def test_verify_rejects_variant_confusion(self):
        config = {"variant": "1.5b", "file": "model.gguf", "min_size": 1, "max_size": 20}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.gguf"
            path.write_bytes(b"test-model")
            manifest = {"model_variant": "0.5b", "model": {}}
            with self.assertRaises(RuntimeError):
                MODULE.verify(path, manifest, config)


if __name__ == "__main__":
    unittest.main()
