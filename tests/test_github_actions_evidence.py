import hashlib
import io
import json
import re
import unittest
import urllib.request
import zipfile
from pathlib import Path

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


def make_fixture(*, owner_opt_in=False):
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
        "capability_probe_status": "not_run",
        "coding_benchmark_status": "completed" if owner_opt_in else "not_run",
        "coding_benchmark_blockers": [],
        "coding_benchmark_is_score": owner_opt_in,
        "coding_benchmark_score": ({"attempted": 12, "passed": 12, "failed": 0, "pass_rate": 1.0} if owner_opt_in else {}),
        "suite_sha256": "a" * 64,
        "steps": [
            {"step_id": step_id, "command": "python -m unittest",
             "outcome": ("skipped" if step_id == "capability_probe" or (step_id == "coding_benchmark" and not owner_opt_in) else "success")}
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
        "head_sha": HEAD, "head_branch": ("fix/native-coding-docker-sandbox-fixture" if owner_opt_in else "feature/ordinary"), "run_attempt": 1,
        "html_url": manifest["run_url"],
    }
    pr = {
        "number": PR, "state": "open", "merge_commit_sha": "b" * 40,
        "head": {"sha": HEAD, "repo": {"full_name": REPO}},
        "base": {"sha": "b" * 40, "ref": "main"},
    }
    jobs = {"jobs": [{
        "id": 456, "run_id": RUN_ID, "name": "native-engineering",
        "status": "completed", "conclusion": "success",
        "steps": [
            {"name": name, "status": "completed",
             "conclusion": ("skipped" if name == "Run deterministic capability probe (explicit opt-in)" or (name == "Run DW through production Brain and isolated coding benchmark" and not owner_opt_in) else "success")}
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
        f"https://api.github.com/repos/{REPO}/commits/{MERGE}": {
            "sha": MERGE, "parents": [{"sha": HEAD}, {"sha": "b" * 40}],
        },
        f"https://api.github.com/repos/{REPO}/branches/main": {
            "commit": {"sha": "b" * 40},
        },
        f"https://api.github.com/repos/{REPO}/compare/{'b' * 40}...{'b' * 40}": {"status": "identical"},
        f"https://api.github.com/repos/{REPO}/compare/{'f' * 40}...{'b' * 40}": {"status": "diverged"},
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
        self.assertEqual(result["pull_request_test_merge_sha"], MERGE)
        self.assertEqual(len(result["verified_steps"]), len(STEP_NAMES) - 2)
        self.assertEqual(len(result["verified_skipped_steps"]), 2)


    def test_accepts_owner_opt_in_only_when_all_twelve_tasks_pass(self):
        get_json, get_bytes, _, _ = make_fixture(owner_opt_in=True)
        result = verify_github_actions_evidence(
            REPO, RUN_ID, PR, get_json=get_json, get_bytes=get_bytes
        )
        self.assertIn('coding_benchmark', result['verified_steps'])
        self.assertEqual(result['verified_skipped_steps'], ['capability_probe'])
    def test_rejects_owner_opt_in_score_below_twelve_passes(self):
        get_json, get_bytes, _, archive = make_fixture(owner_opt_in=True)
        with zipfile.ZipFile(io.BytesIO(archive)) as source:
            manifest = json.loads(source.read('dw-native-ci-evidence.json'))
        manifest['coding_benchmark_score']['passed'] = 11
        manifest['coding_benchmark_score']['failed'] = 1
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as target:
            target.writestr('dw-native-ci-evidence.json', json.dumps(manifest))
        changed = stream.getvalue()
        digest = 'sha256:' + hashlib.sha256(changed).hexdigest()
        get_json(f'https://api.github.com/repos/{REPO}/actions/runs/{RUN_ID}/artifacts')['artifacts'][0]['digest'] = digest
        with self.assertRaisesRegex(EvidenceVerificationError, '12/12'):
            verify_github_actions_evidence(
                REPO, RUN_ID, PR, get_json=get_json, get_bytes=lambda _: changed
            )
    def test_rejects_benchmark_execution_on_pull_request(self):
        get_json, get_bytes, payloads, _ = make_fixture()
        jobs_url = f"https://api.github.com/repos/{REPO}/actions/runs/{RUN_ID}/jobs"
        benchmark_name = "Run DW through production Brain and isolated coding benchmark"
        for step in payloads[jobs_url]["jobs"][0]["steps"]:
            if step["name"] == benchmark_name:
                step["conclusion"] = "success"
        with self.assertRaisesRegex(EvidenceVerificationError, "unexpected outcome: coding_benchmark"):
            verify_github_actions_evidence(
                REPO, RUN_ID, PR, get_json=get_json, get_bytes=get_bytes
            )

    def test_rejects_capability_probe_execution_on_pull_request(self):
        get_json, get_bytes, payloads, _ = make_fixture()
        jobs_url = f"https://api.github.com/repos/{REPO}/actions/runs/{RUN_ID}/jobs"
        probe_name = "Run deterministic capability probe (explicit opt-in)"
        for step in payloads[jobs_url]["jobs"][0]["steps"]:
            if step["name"] == probe_name:
                step["conclusion"] = "success"
        with self.assertRaisesRegex(EvidenceVerificationError, "unexpected outcome: capability_probe"):
            verify_github_actions_evidence(
                REPO, RUN_ID, PR, get_json=get_json, get_bytes=get_bytes
            )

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


    def test_rejects_test_merge_commit_with_wrong_parent(self):
        get_json, get_bytes, payloads, _ = make_fixture()
        payloads[f"https://api.github.com/repos/{REPO}/commits/{MERGE}"]["parents"] = [
            {"sha": HEAD}, {"sha": "f" * 40}
        ]
        with self.assertRaisesRegex(EvidenceVerificationError, "not an ancestor of the current pull-request base"):
            verify_github_actions_evidence(
                REPO, RUN_ID, PR, get_json=get_json, get_bytes=get_bytes
            )

    def test_accepts_test_merge_when_pr_base_metadata_is_stale_but_parent_is_current_ancestor(self):
        get_json, get_bytes, payloads, _ = make_fixture()
        payloads[f"https://api.github.com/repos/{REPO}/pulls/{PR}"]["base"]["sha"] = "a" * 40
        result = verify_github_actions_evidence(
            REPO, RUN_ID, PR, get_json=get_json, get_bytes=get_bytes
        )
        self.assertEqual(result["pull_request_test_merge_sha"], MERGE)

    def test_rejects_workflow_sha_that_differs_from_tested_source_sha(self):
        get_json, get_bytes, _, archive = make_fixture()
        with zipfile.ZipFile(io.BytesIO(archive)) as source:
            manifest = json.loads(source.read("dw-native-ci-evidence.json"))
        manifest["workflow_sha"] = "d" * 40
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as target:
            target.writestr("dw-native-ci-evidence.json", json.dumps(manifest))
        changed = stream.getvalue()
        payloads = get_json(f"https://api.github.com/repos/{REPO}/actions/runs/{RUN_ID}/artifacts")
        payloads["artifacts"][0]["digest"] = "sha256:" + hashlib.sha256(changed).hexdigest()
        with self.assertRaisesRegex(EvidenceVerificationError, "workflow SHA"):
            verify_github_actions_evidence(
                REPO, RUN_ID, PR, get_json=get_json, get_bytes=lambda _: changed
            )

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


class NativeBenchmarkOptInWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = (
            Path(__file__).resolve().parents[1]
            / ".github" / "workflows" / "dw-native-engineering.yml"
        ).read_text(encoding="utf-8")

    def step(self, name):
        match = re.search(
            rf"(?ms)^      - name: {re.escape(name)}\n(.*?)(?=^      - name: |^  verify-evidence:)",
            self.workflow,
        )
        self.assertIsNotNone(match, f"workflow step missing: {name}")
        return match.group(1)

    def test_manual_dispatch_input_is_boolean_and_defaults_false(self):
        dispatch = re.search(
            r"(?ms)^  workflow_dispatch:\n(.*?)(?=^permissions:)",
            self.workflow,
        )
        self.assertIsNotNone(dispatch)
        self.assertIn("run_capability_benchmark:", dispatch.group(1))
        self.assertIn("default: false", dispatch.group(1))
        self.assertIn("type: boolean", dispatch.group(1))

    def test_capability_probe_requires_manual_dispatch_and_true_opt_in(self):
        block = self.step("Run deterministic capability probe (explicit opt-in)")
        self.assertIn(
            "if: github.event_name == 'workflow_dispatch' && inputs.run_capability_benchmark == true",
            block,
        )

    def test_coding_benchmark_requires_isolated_owner_opt_in_branch(self):
        block = self.step("Run DW through production Brain and isolated coding benchmark")
        self.assertIn("startsWith(github.head_ref, 'fix/native-coding-docker-sandbox-')", block)
        self.assertIn('score.get("passed") != 12', block)

    def test_docker_sandbox_image_is_preloaded_before_execution(self):
        block = self.step("Prepare hardened Docker sandbox image")
        self.assertIn("docker info", block)
        self.assertIn("docker pull python:3.12.16-slim", block)

    def test_capability_probe_command_is_in_its_gated_step(self):
        block = self.step("Run deterministic capability probe (explicit opt-in)")
        self.assertIn("run: python scripts/dw_native_capability_probe.py", block)

    def test_coding_benchmark_command_is_in_its_gated_step(self):
        block = self.step("Run DW through production Brain and isolated coding benchmark")
        self.assertIn("python scripts/dw_native_benchmark.py --track dw_native", block)

    def test_suite_validation_does_not_execute_capability_probe(self):
        block = self.step("Validate frozen suite and scoring CLI")
        self.assertNotIn("python scripts/dw_native_capability_probe.py", block)

    def test_normal_pull_request_and_push_triggers_remain_enabled(self):
        self.assertRegex(self.workflow, r"(?m)^  pull_request:$")
        self.assertRegex(self.workflow, r"(?m)^  push:$")
        self.assertIn("tests/test_github_actions_evidence.py", self.workflow)

    def test_full_regression_is_not_gated_by_benchmark_opt_in(self):
        block = self.step("Run full repository regression suite")
        self.assertIn("python -m unittest discover -s tests -v", block)
        self.assertNotIn("\n        if:", block)

    def test_skipped_benchmarks_get_explicit_not_run_evidence(self):
        block = self.step("Record skipped benchmark evidence")
        self.assertIn("steps.capability_probe.outcome == 'skipped'", block)
        self.assertIn("steps.coding_benchmark.outcome == 'skipped'", block)
        self.assertIn('"status": "not_run"', block)
        self.assertIn('"reason": "owner_opt_in_not_granted"', block)

    def test_skipped_evidence_writer_uses_valid_json_whitespace(self):
        block = self.step("Record skipped benchmark evidence")
        self.assertIn('sort_keys=True) + "\\n"', block)
        self.assertNotIn('sort_keys=True) + "\\\\n"', block)

    def test_capability_probe_outcome_is_recorded_in_manifest(self):
        self.assertIn("CAPABILITY_PROBE_OUTCOME: ${{ steps.capability_probe.outcome }}", self.workflow)
        self.assertIn('"capability_probe": "CAPABILITY_PROBE_OUTCOME"', self.workflow)
        self.assertIn('"capability_probe_status": capability_probe.get(', self.workflow)

    def test_coding_benchmark_manifest_defaults_to_not_run(self):
        self.assertIn('"coding_benchmark_status": benchmark_run.get("status", "not_run")', self.workflow)

    def test_artifact_upload_keeps_both_evidence_files(self):
        block = self.step("Upload CI evidence artifact")
        self.assertIn("dw-native-capability-probe.json", block)
        self.assertIn("dw-native-coding-run.json", block)

    def test_ci_permissions_are_not_expanded(self):
        permissions = re.search(r"(?ms)^permissions:\n(.*?)(?=^concurrency:)", self.workflow)
        self.assertIsNotNone(permissions)
        self.assertEqual(permissions.group(1).strip(), "contents: read")

    def test_benchmark_opt_in_is_not_implicitly_enabled(self):
        self.assertNotRegex(self.workflow, r"(?m)^        default: true$")
        self.assertEqual(
            self.workflow.count("inputs.run_capability_benchmark == true"),
            2,
        )



if __name__ == "__main__":
    unittest.main(verbosity=2)
