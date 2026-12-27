import tempfile
import unittest
from pathlib import Path
from dw_training import (
    CheckpointError, ModelRegistry, NativeNgramLanguageModel, PromotionRejected, TransformerTrainingError, train_lora_adapter,
    fine_tune, load_checkpoint, save_checkpoint, train, NativeTrainingService,
)

class TrainingPipelineTests(unittest.TestCase):
    def test_training_learns_and_generates(self):
        model = NativeNgramLanguageModel(order=2)
        report = train(model, ["dw learns safely", "dw learns locally"], epochs=2)
        self.assertEqual(report.operation, "train")
        self.assertGreater(report.steps_after, report.steps_before)
        self.assertTrue(model.next_token_probabilities("dw"))
        self.assertTrue(model.generate("dw", max_new_tokens=5).startswith("dw"))
        self.assertEqual(len(report.dataset_sha256), 64)

    def test_fine_tuning_preserves_and_updates_existing_parameters(self):
        model = NativeNgramLanguageModel(order=2)
        train(model, ["dw learns safely"])
        previous = model.transitions["dw"][" "]
        previous_samples = model.samples_seen
        report = fine_tune(model, ["dw learns reliably"])
        self.assertEqual(report.operation, "fine_tune")
        self.assertGreater(model.transitions["dw"][" "], previous)
        self.assertEqual(model.samples_seen, previous_samples + 1)

    def test_fine_tune_requires_pretrained_model(self):
        with self.assertRaises(ValueError):
            fine_tune(NativeNgramLanguageModel(), ["new data"])

    def test_checkpoint_round_trip_and_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.dwckpt"
            model = NativeNgramLanguageModel()
            train(model, ["checkpoint resume works"])
            digest = save_checkpoint(model, path, metadata={"run": "unit"})
            restored, metadata = load_checkpoint(path)
            self.assertEqual(metadata, {"run": "unit"})
            self.assertEqual(restored.to_dict(), model.to_dict())
            self.assertEqual(save_checkpoint(restored, path, metadata=metadata), digest)
            fine_tune(restored, ["and continues"])
            self.assertGreater(restored.training_steps, model.training_steps)

    def test_held_out_evaluation_reports_accuracy_coverage_and_loss(self):
        from dw_training import evaluate
        model = NativeNgramLanguageModel(order=2)
        train(model, ["dw learns safely"])
        report = evaluate(model, ["dw learns locally"])
        self.assertEqual(report.samples, 1)
        self.assertGreater(report.coverage, 0.0)
        self.assertGreaterEqual(report.next_character_accuracy, 0.0)
        self.assertLessEqual(report.next_character_accuracy, 1.0)
        self.assertGreaterEqual(report.mean_negative_log_likelihood, 0.0)

    def test_corrupt_checkpoint_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.dwckpt"
            path.write_text('{"sha256":"bad","payload":{}}')
            with self.assertRaises(CheckpointError):
                load_checkpoint(path)

    def test_symlink_checkpoint_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            real, link = root / "real.dwckpt", root / "link.dwckpt"
            save_checkpoint(NativeNgramLanguageModel(), real)
            link.symlink_to(real)
            with self.assertRaises(CheckpointError):
                load_checkpoint(link)

    def test_registry_requires_evaluation_and_supports_rollback(self):
        with tempfile.TemporaryDirectory() as directory:
            registry = ModelRegistry(directory)
            first = NativeNgramLanguageModel()
            train(first, ["first version"])
            registry.register("v1", first, evaluation_score=0.9)
            registry.promote("v1")
            second = NativeNgramLanguageModel()
            train(second, ["second version"])
            registry.register("v2", second, evaluation_score=0.5)
            with self.assertRaises(PromotionRejected):
                registry.promote("v2")
            registry.rollback("v1")
            self.assertEqual(registry.load_active().to_dict(), first.to_dict())

    def test_transformer_adapter_registry_promotes_and_rolls_back_verified_versions(self):
        from dw_training.adapter_registry import AdapterRegistryError, TransformerAdapterRegistry
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "adapter-one"
            first.mkdir()
            (first / "adapter_config.json").write_text('{"rank": 8}')
            (first / "adapter_model.safetensors").write_bytes(b"adapter-weights-one")
            registry = TransformerAdapterRegistry(root / "registry")
            registered = registry.register("v1", first, evaluation_score=0.9)
            self.assertEqual(registered["version"], "v1")
            promoted = registry.promote("v1")
            self.assertEqual(promoted["active_version"], "v1")
            self.assertEqual(Path(registry.active_path()).name, "v1")
            second = root / "adapter-two"
            second.mkdir()
            (second / "adapter_config.json").write_text('{"rank": 8}')
            (second / "adapter_model.safetensors").write_bytes(b"adapter-weights-two")
            registry.register("v2", second, evaluation_score=0.5)
            with self.assertRaises(AdapterRegistryError):
                registry.promote("v2")
            rolled_back = registry.rollback("v1")
            self.assertEqual(rolled_back["active_version"], "v1")

    def test_transformer_backend_rejects_remote_model_identifiers(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(TransformerTrainingError):
                train_lora_adapter(
                    base_model_path="organization/model-name",
                    train_texts=["training sample"], eval_texts=["held out sample"],
                    output_adapter_path=Path(directory) / "adapter",
                )

    def test_transformer_backend_rejects_train_eval_leakage(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / "base"
            base.mkdir()
            (base / "config.json").write_text("{}")
            with self.assertRaises(ValueError):
                train_lora_adapter(
                    base_model_path=base,
                    train_texts=["duplicate sample"], eval_texts=["duplicate sample"],
                    output_adapter_path=Path(directory) / "adapter",
                )

    def test_training_service_rejects_checkpoint_path_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            service = NativeTrainingService(Path(directory) / "training")
            with self.assertRaises(ValueError):
                service.save("../outside")

    def test_registry_rejects_non_finite_score(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                ModelRegistry(directory).register("nan", NativeNgramLanguageModel(), evaluation_score=float("nan"))

if __name__ == "__main__":
    unittest.main()
