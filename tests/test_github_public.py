from __future__ import annotations

import base64
import io
import json
import unittest
from urllib.error import HTTPError
from unittest.mock import patch

from dw_engine.github_public import read_public_github


class _Response:
    def __init__(self, payload):
        self.body = json.dumps(payload).encode()
    def __enter__(self):
        return self
    def __exit__(self, *_args):
        return False
    def read(self, limit=-1):
        return self.body[:limit]


class PublicGithubReadTests(unittest.TestCase):
    def test_rejects_traversal_and_backslash_paths(self):
        for path in ("../secret", "src/../../secret", r"src\\secret", "/etc/passwd"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                read_public_github("octocat/hello-world", path=path)

    def test_repository_read_is_unauthenticated_get_only(self):
        payload = {"private": False, "full_name": "octocat/hello-world",
                   "default_branch": "main", "description": "Example"}
        with patch("dw_engine.github_public.build_opener") as opener:
            opener.return_value.open.return_value = _Response(payload)
            result = read_public_github("octocat/hello-world")
        request = opener.return_value.open.call_args.args[0]
        self.assertEqual("GET", request.get_method())
        self.assertEqual("https://api.github.com/repos/octocat/hello-world", request.full_url)
        self.assertNotIn("Authorization", request.headers)
        self.assertEqual("repository", result["kind"])

    def test_file_read_resolves_head_to_default_branch(self):
        metadata = {"private": False, "default_branch": "main"}
        file_payload = {"type": "file", "encoding": "base64",
                        "content": base64.b64encode(b"# runbook").decode()}
        with patch("dw_engine.github_public.build_opener") as opener:
            opener.return_value.open.side_effect = [_Response(metadata), _Response(file_payload)]
            result = read_public_github("octocat/hello-world", path="docs/RUNBOOK.md")
        requests = [call.args[0] for call in opener.return_value.open.call_args_list]
        self.assertEqual(2, len(requests))
        self.assertEqual("https://api.github.com/repos/octocat/hello-world", requests[0].full_url)
        self.assertEqual(
            "https://api.github.com/repos/octocat/hello-world/contents/docs/RUNBOOK.md?ref=main",
            requests[1].full_url,
        )
        self.assertTrue(all(request.get_method() == "GET" for request in requests))
        self.assertTrue(all("Authorization" not in request.headers for request in requests))
        self.assertEqual("main", result["ref"])
        self.assertEqual("# runbook", result["content"])

    def test_file_read_with_explicit_ref_uses_contents_endpoint(self):
        file_payload = {"type": "file", "encoding": "base64",
                        "content": base64.b64encode(b"# readme").decode()}
        with patch("dw_engine.github_public.build_opener") as opener:
            opener.return_value.open.return_value = _Response(file_payload)
            result = read_public_github("octocat/hello-world", path="README.md", ref="main")
        request = opener.return_value.open.call_args.args[0]
        self.assertEqual(
            "https://api.github.com/repos/octocat/hello-world/contents/README.md?ref=main",
            request.full_url,
        )
        self.assertEqual("# readme", result["content"])

    def test_repository_404_is_identified_as_metadata_failure(self):
        error = HTTPError("https://api.github.com/repos/octocat/missing", 404, "Not Found", {},
                          io.BytesIO(b'{"message":"Not Found"}'))
        with patch("dw_engine.github_public.build_opener") as opener:
            opener.return_value.open.side_effect = error
            with self.assertRaisesRegex(RuntimeError, "repository metadata.*HTTP 404.*Not Found"):
                read_public_github("octocat/missing")

    def test_file_404_is_identified_as_contents_failure(self):
        error = HTTPError("https://api.github.com/repos/octocat/hello-world/contents/missing", 404,
                          "Not Found", {}, io.BytesIO(b'{"message":"Not Found"}'))
        with patch("dw_engine.github_public.build_opener") as opener:
            opener.return_value.open.side_effect = [
                _Response({"private": False, "default_branch": "main"}), error,
            ]
            with self.assertRaisesRegex(RuntimeError, "file contents.*HTTP 404.*Not Found"):
                read_public_github("octocat/hello-world", path="missing")


if __name__ == "__main__":
    unittest.main()
