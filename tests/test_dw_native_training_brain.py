import tempfile
import unittest
from pathlib import Path
from dw_engine.runtime import Runtime, RuntimeConfig

class NativeTrainingBrainTests(unittest.TestCase):
    def test_brain_routes_training_evaluation_checkpoint_and_version_control(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            state = Path(directory) / "state"
            state.mkdir()
            runtime = Runtime(RuntimeConfig(root, state / "memory.sqlite3"))
            brain = runtime.brain

            trained = brain.invoke("native_training", "train_model", texts=["dw learns safely"])
            self.assertTrue(trained.success, trained.reason)
            self.assertEqual(trained.output["operation"], "train")

            status = brain.invoke("native_training", "get_training_status")
            self.assertTrue(status.success, status.reason)
            self.assertEqual(status.output["backend"], "native_character_ngram")
            self.assertFalse(status.output["transformer_finetuning"])

            evaluated = brain.invoke("native_training", "evaluate_model", held_out_texts=["dw learns locally"])
            self.assertTrue(evaluated.success, evaluated.reason)
            self.assertGreater(evaluated.output["coverage"], 0.0)

            saved = brain.invoke("native_training", "save_checkpoint", name="candidate")
            self.assertTrue(saved.success, saved.reason)
            self.assertTrue(Path(saved.output["path"]).is_file())

            fine_tuned = brain.invoke("native_training", "fine_tune_model", texts=["dw learns reliably"])
            self.assertTrue(fine_tuned.success, fine_tuned.reason)
            resumed = brain.invoke("native_training", "resume_checkpoint", path=saved.output["path"])
            self.assertTrue(resumed.success, resumed.reason)
            self.assertEqual(resumed.output["training_steps"], trained.output["steps_after"])

            registered = brain.invoke("native_training", "register_model_version",
                                      version="v1", evaluation_score=0.9)
            self.assertTrue(registered.success, registered.reason)
            promoted = brain.invoke("native_training", "promote_model_version",
                                    version="v1", minimum_score=0.8)
            self.assertTrue(promoted.success, promoted.reason)
            self.assertEqual(promoted.output["active_version"], "v1")
            rolled_back = brain.invoke("native_training", "rollback_model_version", version="v1")
            self.assertTrue(rolled_back.success, rolled_back.reason)
            self.assertEqual(rolled_back.output["active_version"], "v1")

            denied = brain.invoke("native_training", "train_model", risk="critical", texts=["unsafe"])
            self.assertFalse(denied.success)
            self.assertIn("High/critical-risk", denied.reason)

            offline_only = brain.invoke(
                "native_training", "train_transformer_lora_adapter",
                base_model_path="organization/remote-model",
                train_texts=["local training example"], eval_texts=["held out example"],
            )
            self.assertFalse(offline_only.success)
            self.assertIn("remote model IDs are prohibited", offline_only.reason)

            health = {item["name"]: item for item in brain.orchestrator.health_report()}
            self.assertEqual(health["native_training"]["unbound_operations"], [])

if __name__ == "__main__":
    unittest.main()
