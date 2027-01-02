#!/usr/bin/env python3
"""Verify DW native CI evidence against live, read-only GitHub Actions metadata.

This adapter is intentionally separate from the offline native engine. It reads
public GitHub REST endpoints and an Actions artifact; it never dispatches runs,
writes repository state, or executes code from the artifact.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
import zipfile
from urllib.parse import quote, urlparse
from typing import Any, Callable

API = "https://api.github.com"
WORKFLOW_PATH = ".github/workflows/dw-native-engineering.yml"
ARTIFACT_NAME = "dw-native-ci-evidence"
STEP_NAMES = {
    "compile": "Compile native engineering modules",
    "native_tests": "Run focused native engineering tests",
    "patch_tests": "Run focused patch proposal tests",
    "impact_tests": "Run focused patch impact tests",
    "review_tests": "Run focused composed patch review tests",
    "evidence_tests": "Run focused regression evidence tests",
    "learning_tests": "Run IEC-8 learning and capability evaluation tests",
    "conversation_acceptance": "Run integrated Brain conversation acceptance",
    "runtime_callers": "Verify cross-language runtime caller edges",
    "github_evidence_tests": "Run GitHub Actions evidence verifier tests",
    "suite_validation": "Validate frozen suite and scoring CLI",
    "capability_probe": "Run deterministic capability probe (explicit opt-in)",
    "coding_benchmark": "Run DW through production Brain and isolated coding benchmark",
    "full_regression": "Run full repository regression suite",
}
OPTIONAL_BENCHMARK_STEP_IDS = {"capability_probe", "coding_benchmark"}
SHA = re.compile(r"[0-9a-f]{40}\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")


class EvidenceVerificationError(ValueError):
    """GitHub Actions metadata or its evidence artifact did not match."""


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Do not forward GitHub credentials to the external artifact storage host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected and urlparse(req.full_url).netloc != urlparse(newurl).netloc:
            redirected.remove_header("Authorization")
        return redirected


def _http_bytes(url: str) -> bytes:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "dw-ci-evidence-verifier",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers)
    try:
        opener = urllib.request.build_opener(_SafeRedirectHandler())
        with opener.open(request, timeout=30) as response:
            return response.read()
    except (urllib.error.URLError, TimeoutError) as exc:
        raise EvidenceVerificationError("GitHub read failed: " + str(exc)) from exc


def _http_json(url: str) -> dict[str, Any]:
    try:
        value = json.loads(_http_bytes(url))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise EvidenceVerificationError("GitHub returned invalid JSON") from exc
    if not isinstance(value, dict):
        raise EvidenceVerificationError("GitHub JSON response must be an object")
    return value


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise EvidenceVerificationError(message)


def verify_github_actions_evidence(
    repository: str,
    run_id: int,
    pull_number: int,
    *,
    get_json: Callable[[str], dict[str, Any]] = _http_json,
    get_bytes: Callable[[str], bytes] = _http_bytes,
    allow_in_progress_run: bool = False,
) -> dict[str, Any]:
    """Cross-check a downloaded artifact against GitHub's run/job/PR metadata.

    The result means API/artifact consistency was verified at retrieval time.
    It is not a cryptographic workflow attestation and does not prove semantic
    correctness of the software under test.
    """
    _require(bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository)),
             "repository must use owner/name form")
    _require(isinstance(run_id, int) and run_id > 0, "run_id must be positive")
    _require(isinstance(pull_number, int) and pull_number > 0,
             "pull_number must be positive")

    root = f"{API}/repos/{repository}"
    run = get_json(f"{root}/actions/runs/{run_id}")
    owner_opt_in_coding = (
        run.get("event") == "pull_request"
        and isinstance(run.get("head_branch"), str)
        and run["head_branch"].startswith("fix/native-coding-docker-sandbox-")
    )
    _require(run.get("id") == run_id, "run ID mismatch")
    _require(run.get("repository", {}).get("full_name", repository) == repository,
             "run repository mismatch")
    completed_success = run.get("status") == "completed" and run.get("conclusion") == "success"
    pending_success = allow_in_progress_run and run.get("status") == "in_progress" and run.get("conclusion") is None
    _require(completed_success or pending_success,
             "workflow run is neither completed successfully nor an allowed in-progress verification run")
    _require(run.get("event") == "pull_request", "run event must be pull_request")
    linked_prs = run.get("pull_requests", [])
    _require(any(item.get("number") == pull_number for item in linked_prs),
             "workflow run is not associated with the requested pull request")
    _require(run.get("path") == WORKFLOW_PATH, "unexpected workflow path")
    _require(run.get("name") == "DW Native Engineering Validation",
             "unexpected workflow name")
    head_sha = run.get("head_sha", "")
    _require(isinstance(head_sha, str) and SHA.fullmatch(head_sha) is not None,
             "run head SHA is invalid")

    pr = get_json(f"{root}/pulls/{pull_number}")
    _require(pr.get("number") == pull_number, "pull request number mismatch")
    _require(pr.get("state") == "open", "pull request is not open")
    _require(pr.get("head", {}).get("repo", {}).get("full_name") == repository,
             "pull request head repository mismatch")
    _require(pr.get("head", {}).get("sha") == head_sha,
             "run head SHA does not match pull request head")
    base_sha = pr.get("base", {}).get("sha", "")
    _require(isinstance(base_sha, str) and SHA.fullmatch(base_sha) is not None,
             "pull request base SHA is invalid")
    expected_ref = f"{repository}/{WORKFLOW_PATH}@refs/pull/{pull_number}/merge"

    jobs_payload = get_json(f"{root}/actions/runs/{run_id}/jobs")
    jobs = jobs_payload.get("jobs", [])
    matching_jobs = [job for job in jobs if job.get("name") == "native-engineering"]
    _require(len(matching_jobs) == 1, "expected exactly one native-engineering job")
    job = matching_jobs[0]
    _require(job.get("status") == "completed" and job.get("conclusion") == "success",
             "native-engineering job did not succeed")
    _require(job.get("run_id") == run_id, "job belongs to another run")
    job_steps = {step.get("name"): step for step in job.get("steps", [])}
    for step_id, name in STEP_NAMES.items():
        step = job_steps.get(name)
        _require(step is not None, "required workflow step is missing: " + name)
        expected_conclusion = (
            "skipped" if step_id == "capability_probe"
            else "success" if step_id == "coding_benchmark" and owner_opt_in_coding
            else "skipped" if step_id == "coding_benchmark"
            else "success"
        )
        _require(
            step.get("status") == "completed" and step.get("conclusion") == expected_conclusion,
            "workflow step has unexpected outcome: " + step_id,
        )

    artifacts_payload = get_json(f"{root}/actions/runs/{run_id}/artifacts")
    artifacts = [
        item for item in artifacts_payload.get("artifacts", [])
        if item.get("name") == ARTIFACT_NAME
    ]
    _require(len(artifacts) == 1, "expected exactly one DW native CI evidence artifact")
    artifact = artifacts[0]
    _require(not artifact.get("expired", True), "evidence artifact is expired")
    _require(artifact.get("workflow_run", {}).get("id") == run_id,
             "artifact belongs to another workflow run")
    _require(artifact.get("workflow_run", {}).get("head_sha") == head_sha,
             "artifact head SHA does not match workflow run")
    digest = artifact.get("digest", "")
    _require(isinstance(digest, str) and digest.startswith("sha256:"),
             "artifact SHA-256 digest is unavailable")

    archive_url = artifact.get("archive_download_url", "")
    parsed_archive_url = urlparse(archive_url)
    artifact_id = artifact.get("id")
    _require(isinstance(artifact_id, int) and artifact_id > 0, "artifact ID is invalid")
    expected_archive_path = f"/repos/{repository}/actions/artifacts/{artifact_id}/zip"
    _require(parsed_archive_url.scheme == "https" and parsed_archive_url.netloc == "api.github.com"
             and parsed_archive_url.path == expected_archive_path,
             "artifact download URL is not the expected GitHub API endpoint")
    archive = get_bytes(archive_url)
    actual_digest = "sha256:" + hashlib.sha256(archive).hexdigest()
    _require(actual_digest == digest, "downloaded artifact digest does not match GitHub API")
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
            names = [name for name in zipped.namelist()
                     if name == "dw-native-ci-evidence.json"]
            _require(len(names) == 1, "artifact must contain exactly one evidence manifest")
            manifest = json.loads(zipped.read(names[0]).decode("utf-8"))
    except (zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise EvidenceVerificationError("evidence artifact is not a valid manifest ZIP") from exc

    _require(isinstance(manifest, dict), "manifest must be a JSON object")
    _require(manifest.get("schema") == "dw-native-ci-evidence-v1", "manifest schema mismatch")
    _require(manifest.get("repository") == repository, "manifest repository mismatch")
    _require(manifest.get("run_id") == run_id, "manifest run ID mismatch")
    _require(manifest.get("run_attempt") == run.get("run_attempt"),
             "manifest run attempt mismatch")
    _require(manifest.get("run_url") == run.get("html_url"),
             "manifest run URL mismatch")
    _require(manifest.get("event_name") == "pull_request", "manifest event mismatch")
    _require(manifest.get("workflow") == run.get("name"), "manifest workflow mismatch")
    _require(manifest.get("workflow_ref") == expected_ref, "manifest workflow ref mismatch")
    source_sha = manifest.get("source_commit_sha", "")
    workflow_sha = manifest.get("workflow_sha", "")
    _require(isinstance(source_sha, str) and SHA.fullmatch(source_sha) is not None,
             "manifest source commit SHA is invalid")
    _require(workflow_sha == source_sha,
             "manifest workflow SHA does not match the tested source commit")
    tested_commit = get_json(f"{root}/commits/{source_sha}")
    _require(tested_commit.get("sha") == source_sha,
             "tested source commit is unavailable from GitHub")
    parent_shas = {
        parent.get("sha") for parent in tested_commit.get("parents", [])
        if isinstance(parent, dict)
    }
    _require(head_sha in parent_shas and len(parent_shas) == 2,
             "tested source commit is not a two-parent GitHub pull-request test merge")
    merge_base_parents = parent_shas - {head_sha}
    _require(len(merge_base_parents) == 1,
             "tested source commit has an ambiguous pull-request base parent")
    merge_base_sha = next(iter(merge_base_parents))
    if merge_base_sha != base_sha:
        # GitHub's PR payload can retain the base SHA from the last PR sync,
        # while the generated test-merge commit uses a newer base-branch tip.
        # Accept that newer parent only when GitHub confirms it is an ancestor
        # of the current target branch; reject unrelated or diverged commits.
        base_ref = pr.get("base", {}).get("ref", "")
        _require(isinstance(base_ref, str) and bool(base_ref),
                 "pull request base branch is invalid")
        branch_payload = get_json(f"{root}/branches/{quote(base_ref, safe='')}")
        current_base_sha = branch_payload.get("commit", {}).get("sha", "")
        _require(isinstance(current_base_sha, str) and SHA.fullmatch(current_base_sha) is not None,
                 "current pull-request base branch SHA is invalid")
        comparison = get_json(
            f"{root}/compare/{merge_base_sha}...{current_base_sha}"
        )
        _require(comparison.get("status") in {"ahead", "identical"},
                 "tested source commit base parent is not an ancestor of the current pull-request base")
    _require(manifest.get("job") == "native-engineering", "manifest job mismatch")
    _require(manifest.get("job_outcome") == "success", "manifest job outcome is not success")
    _require(manifest.get("suite_id") == "dw-native-coding-v1", "unexpected benchmark suite")
    _require(isinstance(manifest.get("suite_sha256"), str)
             and SHA256.fullmatch(manifest["suite_sha256"]) is not None,
             "manifest suite SHA-256 is invalid")
    capability_status = manifest.get("capability_probe_status")
    _require(capability_status == "not_run",
             "capability probe must remain not_run on pull-request validation")
    benchmark_status = manifest.get("coding_benchmark_status")
    _require(benchmark_status in {"not_run", "completed", "blocked", "failed"},
             "coding benchmark status is missing or invalid")
    _require(isinstance(manifest.get("coding_benchmark_blockers"), list),
             "coding benchmark blockers must be a list")
    _require(manifest.get("coding_benchmark_is_score") is (benchmark_status == "completed"),
             "coding benchmark score flag contradicts run status")
    if owner_opt_in_coding:
        _require(benchmark_status == "completed",
                 "owner-opt-in coding benchmark must complete before evidence is accepted")
        _require(not manifest["coding_benchmark_blockers"],
                 "completed benchmark cannot contain blockers")
        score = manifest.get("coding_benchmark_score")
        _require(isinstance(score, dict), "coding benchmark score is missing")
        _require(score.get("attempted") == 12 and score.get("passed") == 12
                 and score.get("failed") == 0 and score.get("pass_rate") == 1.0,
                 "coding benchmark must prove 12/12 passing tasks")
    else:
        _require(benchmark_status == "not_run",
                 "coding benchmark may run only on the explicit owner-opt-in branch")
        _require(not manifest["coding_benchmark_blockers"],
                 "not-run benchmark cannot contain environment blockers")

    steps = manifest.get("steps")
    _require(isinstance(steps, list), "manifest steps must be a list")
    by_id = {item.get("step_id"): item for item in steps if isinstance(item, dict)}
    _require(set(by_id) == set(STEP_NAMES), "manifest step IDs do not match required set")
    for step_id, expected_name in STEP_NAMES.items():
        item = by_id[step_id]
        expected_outcome = (
            "skipped" if step_id == "capability_probe"
            else "success" if step_id == "coding_benchmark" and owner_opt_in_coding
            else "skipped" if step_id == "coding_benchmark"
            else "success"
        )
        _require(item.get("outcome") == expected_outcome,
                 "manifest reports an unexpected outcome: " + step_id)
        _require(isinstance(item.get("command"), str) and bool(item["command"].strip()),
                 "manifest command is missing: " + step_id)

    return {
        "status": "verified_from_github_api",
        "trust_level": "github_api_and_artifact_consistent",
        "repository": repository,
        "run_id": run_id,
        "run_attempt": run.get("run_attempt"),
        "run_head_sha": head_sha,
        "pull_request": pull_number,
        "pull_request_test_merge_sha": source_sha,
        "workflow_path": WORKFLOW_PATH,
        "job": "native-engineering",
        "job_conclusion": job.get("conclusion"),
        "artifact_id": artifact.get("id"),
        "artifact_sha256": actual_digest,
        "suite_id": manifest["suite_id"],
        "suite_sha256": manifest["suite_sha256"],
        "verified_steps": sorted((set(STEP_NAMES) - OPTIONAL_BENCHMARK_STEP_IDS) | ({"coding_benchmark"} if owner_opt_in_coding else set())),
        "verified_skipped_steps": sorted({"capability_probe"} | (set() if owner_opt_in_coding else {"coding_benchmark"})),
        "limitations": [
            "This verifies consistency with live GitHub API metadata and the artifact digest at retrieval time.",
            "It is not a cryptographic workflow attestation and does not prove semantic correctness.",
            "A verifier must have network access to GitHub; the DW-native synthesis engine remains offline.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--run-id", required=True, type=int)
    parser.add_argument("--pull-number", required=True, type=int)
    parser.add_argument("--allow-in-progress", action="store_true",
                        help="allow verification after the native job succeeds but before the overall run completes")
    args = parser.parse_args()
    try:
        result = verify_github_actions_evidence(
            args.repository, args.run_id, args.pull_number,
            allow_in_progress_run=args.allow_in_progress,
        )
    except EvidenceVerificationError as exc:
        print(json.dumps({"status": "rejected", "reason": str(exc)}, indent=2))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
