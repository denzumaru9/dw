import gzip,base64,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from dw_engine.github_memory import _checkpoint,restore,DurableMemoryError
from dw_engine.memory import EngineeringMemory

class DurableMemoryTests(unittest.TestCase):
    def test_checkpoint_compresses_verified_hash_chain(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"memory.sqlite"; memory=EngineeringMemory(db); memory.append("event",{"n":1})
            packed=_checkpoint(db)
            restored=gzip.decompress(packed)
            snapshot=Path(d)/"snapshot.sqlite"; snapshot.write_bytes(restored)
            self.assertEqual(EngineeringMemory(snapshot).verify(),1)
    @patch.dict("os.environ",{"GITHUB_REPOSITORY":"denzumaru9/dw","GH_TOKEN":"test"})
    @patch("dw_engine.github_memory._request")
    def test_restore_uses_durable_branch_blob(self,request):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/".dw"/"memory.sqlite"
            source=Path(d)/"source.sqlite"; memory=EngineeringMemory(source); memory.append("saved",{"ok":True})
            packed=gzip.compress(source.read_bytes())
            request.return_value=(200,{"content":base64.b64encode(packed).decode(),"sha":"blob"})
            result=restore(db)
            self.assertTrue(result["restored"])
            self.assertEqual(EngineeringMemory(db).verify(),1)
    @patch.dict("os.environ",{"GITHUB_REPOSITORY":"denzumaru9/dw","GH_TOKEN":"test"})
    @patch("dw_engine.github_memory._request",return_value=(404,{}))
    def test_restore_keeps_artifact_fallback_when_branch_missing(self,request):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"memory.sqlite"; EngineeringMemory(db).append("local",{})
            self.assertFalse(restore(db)["restored"])
            self.assertEqual(EngineeringMemory(db).verify(),1)
if __name__=="__main__": unittest.main()
