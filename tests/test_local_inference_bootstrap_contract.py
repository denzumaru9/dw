from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class LocalInferenceBootstrapContractTests(unittest.TestCase):
    def test_bootstrap_honors_workflow_model_and_runtime_cache_paths(self):
        script = (ROOT / "scripts/prepare_local_inference.sh").read_text()
        workflow = (ROOT / ".github/workflows/dw-terminal-runner.yml").read_text()
        acceptance_workflow = (ROOT / ".github/workflows/dw-local-inference-acceptance.yml").read_text()
        self.assertIn('DW_OLLAMA_MODELS:-${OLLAMA_MODELS:-$HOME/.ollama/models}', script)
        self.assertIn('DW_OLLAMA_RUNTIME_DIR:-$HOME/.local/share/dw/ollama-runtime', script)
        self.assertIn('export OLLAMA_MODELS="$OLLAMA_MODELS_VALUE"', script)
        self.assertIn('OLLAMA_RUNTIME_DIR/bin/ollama', script)
        self.assertIn('DW_OLLAMA_RUNTIME_DIR: ${{ github.workspace }}/.dw-ollama-runtime', workflow)
        self.assertGreaterEqual(workflow.count('${{ github.workspace }}/.dw-ollama-runtime'), 3)
        self.assertGreaterEqual(workflow.count('${{ github.workspace }}/.dw-ollama-models'), 3)
        self.assertIn('DW_OLLAMA_RUNTIME_DIR: ${{ github.workspace }}/.dw-ollama-runtime', acceptance_workflow)
        self.assertIn('${{ github.workspace }}/.dw-ollama-runtime', acceptance_workflow)

    def test_runtime_cache_install_uses_official_linux_archive(self):
        script = (ROOT / "scripts/prepare_local_inference.sh").read_text()
        self.assertIn("https://ollama.com/download/ollama-linux-amd64.tar.zst", script)
        self.assertIn('zstd -d "$archive" -c | tar -xf - -C "$OLLAMA_RUNTIME_DIR"', script)
        self.assertIn('PATH="$OLLAMA_RUNTIME_DIR/bin:$PATH"', script)

    def test_all_local_coder_bootstraps_select_qwen_15b(self):
        standard = (ROOT / "scripts/prepare_local_inference.sh").read_text()
        gguf = (ROOT / "scripts/prepare_gguf_local_inference.sh").read_text()
        terminal = (ROOT / ".github/workflows/dw-terminal-runner.yml").read_text()
        acceptance = (ROOT / ".github/workflows/dw-local-inference-acceptance.yml").read_text()
        relay = (ROOT / ".github/workflows/dw-model-relay.yml").read_text()
        hosted = (ROOT / ".github/workflows/dw-private-gguf-acceptance.yml").read_text()
        self.assertIn('qwen2.5-coder:1.5b-instruct-q5_0', standard)
        self.assertIn('qwen2.5-coder:1.5b-instruct-q5_0', terminal)
        self.assertIn('qwen2.5-coder:1.5b-instruct-q5_0', acceptance)
        self.assertIn('qwen2.5-coder-1.5b-instruct-q4_k_m.gguf', gguf)
        self.assertIn('Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF', relay)
        self.assertIn('DW_MODEL_VARIANT: "1.5b"', hosted)
        self.assertIn('qwen2.5-coder-1.5b-instruct-q4_k_m', hosted)
        self.assertFalse((ROOT / "scripts/prepare_low_memory_local_inference.sh").exists())


if __name__ == "__main__":
    unittest.main()
