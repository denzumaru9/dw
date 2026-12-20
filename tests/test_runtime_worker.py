import tempfile,unittest,subprocess
from pathlib import Path
from dw_engine.worker import run_registered_task,WorkerTaskError

class RuntimeWorkerTests(unittest.TestCase):
    def test_registered_task_runs_through_transaction_engine(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); target=root/"module.py"; target.write_text("VALUE = 1\n")
            subprocess.run(["git","init","-q",str(root)],check=True)
            subprocess.run(["git","-C",str(root),"config","user.email","worker@example.invalid"],check=True)
            subprocess.run(["git","-C",str(root),"config","user.name","Worker Test"],check=True)
            subprocess.run(["git","-C",str(root),"add","module.py"],check=True)
            manifest=root/"tasks.json"
            manifest.write_text('{"tasks":[{"id":"change-value","path":"module.py","before":"VALUE = 1","after":"VALUE = 2","expected_occurrences":1}]}')
            result=run_registered_task(root,manifest)
            self.assertEqual(result["status"],"applied")
            self.assertEqual(target.read_text(),"VALUE = 2\n")
            from dw_engine.memory import EngineeringMemory
            self.assertGreaterEqual(EngineeringMemory(root/".dw"/"engineering-memory.sqlite").verify(),2)
    def test_registered_task_creates_new_helloworld_file(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/"module.py").write_text("VALUE = 1\\n")
            subprocess.run(["git","init","-q",str(root)],check=True)
            subprocess.run(["git","-C",str(root),"config","user.email","worker@example.invalid"],check=True)
            subprocess.run(["git","-C",str(root),"config","user.name","Worker Test"],check=True)
            subprocess.run(["git","-C",str(root),"add","module.py"],check=True)
            manifest=root/"tasks.json"
            manifest.write_text("{\"tasks\":[{\"id\":\"create-helloworld\",\"path\":\"helloworld.txt\",\"before\":\"\",\"after\":\"Hello World!\\\\n\",\"expected_occurrences\":1,\"summary\":\"Create hello world file\"}]}")
            result=run_registered_task(root,manifest)
            created=root/"helloworld.txt"
            self.assertEqual(result["status"],"applied")
            self.assertTrue(created.is_file())
            self.assertEqual(created.read_text(encoding="utf-8"),"Hello World!\\n")
            status=subprocess.run(["git","-C",str(root),"status","--porcelain"],capture_output=True,text=True,check=True).stdout
            self.assertIn("?? helloworld.txt",status)
    def test_registered_task_rejects_path_escape(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); subprocess.run(["git","init","-q",str(root)],check=True)
            outside=root.parent/"outside-dw-task.py"; outside.write_text("x")
            manifest=root/"tasks.json"
            manifest.write_text('{"tasks":[{"id":"bad","path":"../outside-dw-task.py","before":"x","after":"y"}]}')
            with self.assertRaises((WorkerTaskError,ValueError,OSError)):
                run_registered_task(root,manifest)
            outside.unlink()
if __name__=="__main__": unittest.main()
