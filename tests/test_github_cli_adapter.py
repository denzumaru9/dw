import json
import os
import unittest
from unittest.mock import patch
from dw_engine.github_cli import create_or_update_pull_request,GitHubAdapterError

class GitHubAdapterTests(unittest.TestCase):
    @patch("dw_engine.github_cli._run")
    def test_creates_and_verifies_exact_head(self,run):
        run.side_effect=[
            "[]",
            "",
            json.dumps({"number":7,"url":"https://github.com/denzumaru9/dw/pull/7"}),
            json.dumps({"number":7,"url":"https://github.com/denzumaru9/dw/pull/7","headRefOid":"a"*40,"headRefName":"dw/worker-7","baseRefName":"main"}),
            "a"*40,
        ]
        with patch.dict(os.environ,{"GH_TOKEN":"test-token"}):
            result=create_or_update_pull_request(repository="denzumaru9/dw",head="dw/worker-7",base="main",title="T",body="B")
        self.assertEqual(result.number,7)
        self.assertEqual(result.action,"created")
    @patch("dw_engine.github_cli._run")
    def test_refuses_overlapping_worker_pr(self,run):
        run.return_value=json.dumps([{"number":2,"headRefName":"dw/worker-old"}])
        with patch.dict(os.environ,{"GH_TOKEN":"test-token"}):
            with self.assertRaises(GitHubAdapterError):
                create_or_update_pull_request(repository="denzumaru9/dw",head="dw/worker-new",base="main",title="T",body="B")
    def test_rejects_external_repository(self):
        with self.assertRaises(GitHubAdapterError):
            create_or_update_pull_request(repository="someone/else",head="dw/x",base="main",title="T",body="B")

if __name__=="__main__": unittest.main()
