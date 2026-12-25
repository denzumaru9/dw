import hashlib
import io
import json
import unittest
import urllib.request
import zipfile

from scripts.verify_github_actions_evidence import (
    EvidenceVerificationError,
    STEP_NAMES,
    _SafeRedirectHandler,
    verify_github_actions_evidence,
)

REPO = "denzumaru9/dw"
HEAD = "9" * 40
MERGE = "c" * 40
RUN_ID = 12345
PR = 118


def make_fixture():
    manifest = {
        "schema": "dw-native-ci-evidence-v1",
        "repository": REPO,
        "workflow": "DW Native Engineering Validation",
        "workflow_ref": f"{REPO}/.github/workflows/dw-native-engineering.yml@refs/pull/{PR}/merge",
        "workflow_sha": MERGE,
        "run_id": RUN_ID,
        "run_attempt": 1,
        "run_url": f"https://github.com/{REPO}/actions/runs/{RUN_ID}",
        "event_name": "pull_request",
        "source_commit_sha": MERGE,
        "job": "native-engineering",
        "job_outcome": "success",
        "suite_id": "dw-native-coding-v1",
        "coding_benchmark_status": "blocked",
        "coding_benchmark_blockers": ["environment_blocked"],
        "coding_benchmark_is_score": False,
        "suite_sha256": "a" * 64,
        "steps": [
            {"step_id": step_id, "command": "python -m unittest", "outcome": "success"}
            for step_id in STEP_NAMES
        ],
    }
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("dw-native-ci-evidence.json", json.dumps(manifest))
    archive_bytes = stream.getvalue()
    digest = "sha256:" + hashlib.sha256(archive_bytes).hexdigest()
    run = {
        "id": RUN_ID, "name": "DW Native Engineering Validation",
        "repository": {"full_name": REPO}, "status": "completed",
        "conclusion": "success", "event": "pull_request",
        "pull_requests": [{"number": PR}],
        "path": ".github/workflows/dw-native-engineering.yml",
        "head_sha": HEAD, "run_attempt": 1,
        "html_url": manifest["run_url"],
    }
    pr = {
        "number": PR, "state": "open", "merge_commit_sha": MERGE,
        "head": {"sha": HEAD, "repo": {"full_name": REPO}},
    }
    jobs = {"jobs": [{
        "id": 456, "run_id": RUN_ID, "name": "native-engineering",
        "status": "completed", "conclusion": "success",
        "steps": [
            {"name": name, "status": "completed", "conclusion": "success"}
            for name in STEP_NAMES.values()
        ],
    }]}
    artifacts = {"artifacts": [{
        "id": 789, "name": "dw-native-ci-evidence", "expired": False,
        "digest": digest, "archive_download_url": f"https://api.github.com/repos/{REPO}/actions/artifacts/789/zip",
        "workflow_run": {"id": RUN_ID, "head_sha": HEAD},
    }]}
    payloads = {
        f"https://api.github.com/repos/{REPO}/actions/runs/{RUN_ID}": run,
        f"https://api.github.com/repos/{REPO}/pulls/{PR}": pr,
        f"https://api.github.com/repos/{REPO}/actions/runs/{RUN_ID}/jobs": jobs,
        f"https://api.github.com/repos/{REPO}/actions/runs/{RUN_ID}/artifacts": artifacts,
    }

    def get_json(url):
        return payloads[url]

    def get_bytes(url):
        if url != f"https://api.github.com/repos/{REPO}/actions/artifacts/789/zip":
            raise AssertionError(url)
        return archive_bytes

    return get_json, get_bytes, payloads, archive_bytes


class GitHubActionsEvidenceTests(unittest.TestCase):

    def test_redirect_handler_strips_token_on_cross_host_redirect(self):
        request = urllib.request.Request(
            "https://api.github.com/repos/example/repo/actions/artifacts/1/zip",
            headers={"Authorization": "Bearer test-token"},
        )
        redirected = _SafeRedirectHandler().redirect_request(
            request, None, 302, "Found", {}, "https://blob.example/storage/artifact"
        )
        self.assertIsNotNone(redirected)
        self.assertIsNone(redirected.get_header("Authorization"))

    def test_verifies_api_metadata_and_artifact_digest(self):
        get_json, get_bytes, _, _ = make_fixture()
        result = verify_github_actions_evidence(
            REPO, RUN_ID, PR, get_json=get_json, get_bytes=get_bytes
        )
        self.assertEqual(result["status"], "verified_from_github_api")
        self.assertEqual(result["trust_level"], "github_api_and_artifact_consistent")
        self.assertEqual(len(result["verified_steps"]), len(STEP_NAMES))


    def test_allows_in_progress_run_only_when_explicitly_enabled(self):
        get_json, get_bytes, payloads, _ = make_fixture()
        run_url = f"https://api.github.com/repos/{REPO}/actions/runs/{RUN_ID}"
        payloads[run_url]["status"] = "in_progress"
        payloads[run_url]["conclusion"] = None
        with self.assertRaisesRegex(EvidenceVerificationError, "neither completed"):
            verify_github_actions_evidence(REPO, RUN_ID, PR, get_json=get_json, get_bytes=get_bytes)
        result = verify_github_actions_evidence(
            REPO, RUN_ID, PR, get_json=get_json, get_bytes=get_bytes,
            allow_in_progress_run=True,
        )
        self.assertEqual(result["status"], "verified_from_github_api")

    def test_rejects_failed_job(self):
        get_json, get_bytes, payloads, _ = make_fixture()
        payloads[f"https://api.github.com/repos/{REPO}/actions/runs/{RUN_ID}/jobs"]["jobs"][0]["conclusion"] = "failure"
        with self.assertRaisesRegex(EvidenceVerificationError, "job did not succeed"):
            verify_github_actions_evidence(REPO, RUN_ID, PR, get_json=get_json, get_bytes=get_bytes)

    def test_rejects_head_commit_mismatch(self):
        get_json, get_bytes, payloads, _ = make_fixture()
        payloads[f"https://api.github.com/repos/{REPO}/pulls/{PR}"]["head"]["sha"] = "e" * 40
        with self.assertRaisesRegex(EvidenceVerificationError, "head SHA"):
            verify_github_actions_evidence(REPO, RUN_ID, PR, get_json=get_json, get_bytes=get_bytes)

    def test_rejects_artifact_digest_mismatch(self):
        get_json, get_bytes, payloads, _ = make_fixture()
        payloads[f"https://api.github.com/repos/{REPO}/actions/runs/{RUN_ID}/artifacts"]["artifacts"][0]["digest"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(EvidenceVerificationError, "digest"):
            verify_github_actions_evidence(REPO, RUN_ID, PR, get_json=get_json, get_bytes=get_bytes)

    def test_rejects_manifest_source_commit_mismatch(self):
        get_json, get_bytes, payloads, archive = make_fixture()
        # Replace the archive with a manifest claiming a different merge commit.
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as zipped:
            manifest = json.loads(zipfile.ZipFile(io.BytesIO(archive)).read("dw-native-ci-evidence.json"))
            manifest["source_commit_sha"] = "d" * 40
            zipped.writestr("dw-native-ci-evidence.json", json.dumps(manifest))
        changed = stream.getvalue()
        artifact = payloads[f"https://api.github.com/repos/{REPO}/actions/runs/{RUN_ID}/artifacts"]["artifacts"][0]
        artifact["digest"] = "sha256:" + hashlib.sha256(changed).hexdigest()
        with self.assertRaisesRegex(EvidenceVerificationError, "source commit"):
            verify_github_actions_evidence(
                REPO, RUN_ID, PR, get_json=get_json, get_bytes=lambda _: changed
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
