from __future__ import annotations

import json
import unittest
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


if __name__ == "__main__":
    unittest.main()
