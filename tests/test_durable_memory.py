import gzip,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from dw_engine.github_memory import _checkpoint,restore,save,DurableMemoryError
from dw_engine.memory import EngineeringMemory

class DurableMemoryTests(unittest.TestCase):
    def test_conversation_feedback_is_summarized_without_storing_response_text(self):
        with tempfile.TemporaryDirectory() as d:
            memory = EngineeringMemory(Path(d) / "memory.sqlite")
            memory.append("conversation_feedback", {
                "rating": "too_long",
                "response_sha256": "a" * 64,
                "response_chars": 1800,
            })
            context = memory.learning_context(limit=3, max_chars=1200)
            self.assertIn("owner_conversation_feedback_summary", context)
            self.assertIn("prefer shorter answers", context)
            self.assertNotIn("response text", context)

    def test_checkpoint_compresses_verified_hash_chain(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"memory.sqlite"; memory=EngineeringMemory(db); memory.append("event",{"n":1})
            packed=_checkpoint(db)
            snapshot=Path(d)/"snapshot.sqlite"; snapshot.write_bytes(gzip.decompress(packed))
            self.assertEqual(EngineeringMemory(snapshot).verify(),1)

    @patch.dict("os.environ",{"GITHUB_REPOSITORY":"denzumaru9/dw","GH_TOKEN":"test"})
    @patch("dw_engine.github_memory._request",return_value=(200,{"private":False}))
    def test_restore_is_blocked_for_public_repository(self,request):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(DurableMemoryError,"repository is private"):
                restore(Path(d)/"memory.sqlite")
            request.assert_called_once()

    @patch.dict("os.environ",{"GITHUB_REPOSITORY":"denzumaru9/dw","GH_TOKEN":"test"})
    @patch("dw_engine.github_memory._request",return_value=(200,{"private":False}))
    def test_save_is_blocked_for_public_repository(self,request):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"memory.sqlite"; EngineeringMemory(db).append("local",{})
            with self.assertRaisesRegex(DurableMemoryError,"repository is private"):
                save(db)
            request.assert_called_once()

if __name__=="__main__": unittest.main()
