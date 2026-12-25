import tempfile,unittest
from pathlib import Path
from dw_engine.workflow_memory import restore,checkpoint
class WorkflowMemoryTests(unittest.TestCase):
    def test_legacy_import_survives_runner_restart(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); legacy=root/"engineering-memory.json"
            legacy.write_text('{"schema":1,"records":[{"task":"legacy","status":"merged"}],"accepted_phases":[],"blocked_task_ids":[]}')
            db=root/".dw"/"memory.sqlite"
            self.assertEqual(restore(db,legacy,"run-1","a"*40)["integrity"],"ok")
            second=restore(db,legacy,"run-2","b"*40)
            self.assertEqual(second["legacy_migration"]["reason"],"already_migrated")
            self.assertEqual(checkpoint(db)["events"],3)
if __name__=="__main__": unittest.main()
