"""Explicit Owner Terminal coding route with bounded execution and PR-only persistence."""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .contracts import Task
from .execution import _CORE_SECURITY_PATHS, dw_self_modification_paths, is_dw_repository
from .patches import FilePatch

_REPO = "denzumaru9/dw"
_COMMAND = re.compile(r"^/code\\s+--paths\\s+([A-Za-z0-9_./,-]{1,600})\\s+--\\s+(.{1,3000})$", re.DOTALL)
_SESSION = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-[89ab][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$")
_TASK_PREFIX = "[DW_TASK_ID=phase-07-task-01] [ROADMAP_PHASE=7] "
_MAX_PATHS = 4


@dataclass(frozen=True)
class TerminalCodingRequest:
    message_id: int
    session_id: str
    instruction: str
    task_text: str
    target_paths: tuple[str, ...]


def is_terminal_coding_command(message: str) -> bool:
    return isinstance(message, str) and message.lstrip().startswith("/code")


def _parse_command(message: str) -> tuple[tuple[str, ...], str]:
    match = _COMMAND.fullmatch(message.strip())
    if not match:
        raise ValueError("Format perintah: /code --paths dw_engine/file.py,tests/test_file.py -- instruksi coding.")
    paths = tuple(item.strip() for item in match.group(1).split(","))
    instruction = match.group(2).strip()
    if not paths or len(paths) > _MAX_PATHS or len(set(paths)) != len(paths):
        raise ValueError("Target harus 1–4 path unik.")
    if not instruction or len(instruction) > 3000:
        raise ValueError("Instruksi coding harus berisi 1–3000 karakter.")
    protected = set(_CORE_SECURITY_PATHS)
    for raw in paths:
        candidate = PurePosixPath(raw)
        if (candidate.is_absolute() or ".." in candidate.parts or not candidate.parts
                or candidate.as_posix() != raw or "*" in raw or "?" in raw
                or raw.startswith(".github/") or raw in protected
                or any(part.lower() in {"auth", "authentication", "authorization", "security", "permissions", "crypto", "secrets", "credentials"} for part in candidate.parts)
                or candidate.suffix.lower() in {".pem", ".key", ".p12", ".pfx"}):
            raise ValueError("Target path termasuk area terlarang atau bukan path file eksplisit.")
    return paths, instruction


def prepare_terminal_coding_request(root: Path, claimed: dict) -> TerminalCodingRequest | None:
    """Prepare a command before Runtime/Brain construction so policy sees the Owner grant."""
    message = claimed.get("text", "")
    if not is_terminal_coding_command(message):
        return None
    message_id = claimed.get("id")
    session_id = claimed.get("session_id")
    if isinstance(message_id, bool) or not isinstance(message_id, int) or message_id <= 0:
        raise ValueError("Identitas pesan coding tidak valid.")
    if not isinstance(session_id, str) or not _SESSION.fullmatch(session_id):
        raise PermissionError("Perintah coding hanya tersedia dari sesi Owner Terminal yang terautentikasi.")
    if not is_dw_repository(root):
        raise PermissionError("Target bukan checkout repository DW kanonis.")
    paths, instruction = _parse_command(message)
    task_text = _TASK_PREFIX + instruction
    from .workflow import _configure_owner_approved_dw_scope
    if not _configure_owner_approved_dw_scope(root, task_text):
        raise PermissionError("Owner roadmap grant Phase 7 atau implementation queue tidak memenuhi syarat.")
    # Narrow the broad durable grant to only the exact files named in this command.
    os.environ["DW_SELF_MODIFICATION_PATHS"] = ",".join(paths)
    if not dw_self_modification_paths():
        raise PermissionError("Target path tidak tercakup oleh allowlist Owner.")
    for raw in paths:
        candidate = root / raw
        cursor = candidate
        while cursor != root:
            if cursor.is_symlink():
                raise PermissionError("Symlink target tidak diizinkan.")
            cursor = cursor.parent
        if not candidate.is_file():
            raise ValueError("Semua target harus berupa file yang sudah ada: " + raw)
    return TerminalCodingRequest(message_id, session_id, instruction, task_text, paths)


def _github_request(token: str, method: str, path: str, payload: dict | None = None) -> dict:
    body = None if payload is None else json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    request = urllib.request.Request(
        "https://api.github.com/repos/" + _REPO + path,
        data=body,
        method=method,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "DW-Terminal-PR/1.0",
            **({"Content-Type": "application/json"} if body is not None else {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read(1_000_001)
            if len(raw) > 1_000_000:
                raise RuntimeError("GitHub API response exceeded the configured limit.")
            parsed = json.loads(raw.decode("utf-8")) if raw else {}
            if not isinstance(parsed, dict) and not isinstance(parsed, list):
                raise RuntimeError("GitHub API returned an invalid response.")
            return {"data": parsed, "status": response.status}
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GitHub PR persistence failed (HTTP {exc.code}).") from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        raise RuntimeError("GitHub PR persistence transport failed.") from None


def _persist_changes_as_pr(root: Path, paths: tuple[str, ...], summary: str, evidence: dict,
                            message_id: int, token: str) -> dict:
    if not token or len(token) < 20 or os.environ.get("GITHUB_REPOSITORY", _REPO).lower() != _REPO:
        raise PermissionError("GitHub PR write token or canonical repository context is unavailable.")
    local_head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True, timeout=10
    ).stdout.strip()
    ref = _github_request(token, "GET", "/git/ref/heads/main")["data"]
    base_sha = ref.get("object", {}).get("sha") if isinstance(ref, dict) else None
    if not isinstance(base_sha, str) or base_sha != local_head:
        raise RuntimeError("main changed during coding; refusing to publish a stale proposal.")
    open_prs = _github_request(token, "GET", "/pulls?state=open&per_page=100")["data"]
    if not isinstance(open_prs, list):
        raise RuntimeError("Cannot verify the single-active-PR constraint.")
    if open_prs:
        raise RuntimeError("PR baru diblokir karena repository sudah memiliki PR terbuka.")
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=root, capture_output=True, text=True, check=True, timeout=10,
    ).stdout.splitlines()
    changed = sorted({line[3:] for line in status if len(line) >= 4})
    if not changed or changed != sorted(paths):
        raise RuntimeError("Working tree contains unexpected paths; PR creation is blocked.")
    tree_items = []
    for path in changed:
        content = (root / path).read_bytes()
        blob = _github_request(token, "POST", "/git/blobs", {
            "content": base64.b64encode(content).decode("ascii"), "encoding": "base64",
        })["data"]
        tree_items.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
    base_commit = _github_request(token, "GET", "/git/commits/" + base_sha)["data"]
    base_tree_sha = base_commit.get("tree", {}).get("sha")
    if not isinstance(base_tree_sha, str):
        raise RuntimeError("Cannot resolve the main commit tree.")
    tree = _github_request(token, "POST", "/git/trees", {
        "base_tree": base_tree_sha, "tree": tree_items,
    })["data"]
    commit = _github_request(token, "POST", "/git/commits", {
        "message": f"feat(phase7): Terminal coding task {message_id}",
        "tree": tree["sha"], "parents": [base_sha],
    })["data"]
    branch = f"dw/terminal/phase7-{message_id}"
    ref_created = False
    try:
        _github_request(token, "POST", "/git/refs", {
            "ref": "refs/heads/" + branch, "sha": commit["sha"],
        })
        ref_created = True
        body = "\n".join([
            "## Summary",
            summary[:300],
            "",
            "## Runtime evidence",
            f"- TaskLedger completed tasks: {evidence.get('completed_tasks', 0)}",
            f"- Runtime quality gate: {'PASS' if evidence.get('quality_passed') is True else 'FAIL'}",
            "- Changes were generated by the local DW inference route and applied through Runtime.execute_request().",
            "- No merge or deployment was performed.",
            "",
            "## Changed paths",
            *[f"- {path}" for path in changed],
        ])
        pull = _github_request(token, "POST", "/pulls", {
            "title": f"feat(phase7): {summary[:150]}",
            "head": branch, "base": "main", "body": body,
            "maintainer_can_modify": False,
        })["data"]
        if not isinstance(pull, dict) or not isinstance(pull.get("html_url"), str):
            raise RuntimeError("GitHub did not return a valid pull request URL.")
        return {"number": pull.get("number"), "url": pull["html_url"], "branch": branch, "head_sha": commit["sha"]}
    except Exception:
        if ref_created:
            try:
                _github_request(token, "DELETE", "/git/refs/heads/" + branch)
            except Exception:
                pass
        raise


def execute_terminal_coding_request(runtime, root: Path, request: TerminalCodingRequest,
                                    *, github_token: str) -> str:
    """Generate, execute, validate and persist one explicitly requested Owner coding task."""
    try:
        target_paths = request.target_paths
        allowed, reason = runtime.brain.policy.authorize_owner_task(
            owner_authenticated=True, operation="write_worker_repository",
            target_repository=runtime.brain.policy.repository_id,
            target_paths=target_paths, risk="normal", estimated_cost=0.0,
        )
        if not allowed:
            return "Perintah coding diblokir oleh OwnerPolicy: " + reason[:240]
        assessment = runtime.brain.invoke(
            "native_engineering", "assess_self_development", task=request.task_text,
        )
        if not assessment.success or not assessment.output.get("eligible"):
            return "Perintah coding diblokir oleh pemeriksaan roadmap/allowlist Owner."
        generated = runtime.brain.invoke(
            "generative_engineering", "synthesize_self_development",
            task=request.task_text, target_paths=list(target_paths),
        )
        if not generated.success or not isinstance(generated.output, dict):
            return "DW gagal menghasilkan proposal coding melalui inference lokal."
        payload = generated.output
        proposal = payload.get("proposal")
        if payload.get("status") != "proposal_ready" or not isinstance(proposal, dict):
            return "Proposal coding tidak lolos pemeriksaan sumber dan format."
        changes = proposal.get("changes")
        source_hashes = proposal.get("source_sha256")
        if not isinstance(changes, list) or not changes or not isinstance(source_hashes, dict):
            return "Proposal tidak memiliki patch dan hash sumber yang valid."
        patches = []
        for item in changes:
            if not isinstance(item, dict) or item.get("path") not in target_paths:
                return "Proposal melampaui target path yang disetujui."
            path = item["path"]
            content = item.get("content")
            digest = source_hashes.get(path)
            if not isinstance(content, str) or not isinstance(digest, str):
                return "Payload patch tidak valid."
            patches.append(FilePatch(path=path, expected_sha256=digest, content=content))
        task = Task(
            id=f"terminal-{request.message_id}",
            title=("Phase 7 Terminal: " + request.instruction[:100]),
            description=request.instruction[:1000],
            allowed_paths=target_paths,
            acceptance=("Runtime quality gate passes", "TaskLedger records completion", "PR created without merge"),
            risk="normal",
        )
        graph = runtime.execute_request(
            request.task_text, [task], {task.id: patches},
            self_modification_authorized=True,
        )
        quality = graph.get("quality", {}) if isinstance(graph, dict) else {}
        evidence = graph.get("evidence", {}) if isinstance(graph, dict) else {}
        if (quality.get("passed") is not True or evidence.get("completed_tasks") != 1
                or sorted(quality.get("changed_paths", [])) != sorted(item.path for item in patches)):
            return "Perubahan tidak dipublikasikan: Runtime validation atau TaskLedger belum lulus."
        pull = _persist_changes_as_pr(
            root, tuple(sorted(item.path for item in patches)),
            str(proposal.get("summary", "DW Terminal coding task")),
            evidence, request.message_id, github_token,
        )
        runtime.memory.append("terminal_coding_pr_persisted", {
            "message_id": request.message_id, "pr_number": pull["number"],
            "branch": pull["branch"], "changed_paths": list(target_paths),
            "quality_passed": True, "merged": False, "deployed": False,
        })
        return (
            "Phase 7 coding selesai dan hasil sudah dipersistenkan sebagai PR.\n"
            f"PR: {pull['url']}\n"
            f"TaskLedger completed: {evidence.get('completed_tasks', 0)}; "
            f"Runtime quality gate: PASS.\n"
            "PR belum di-merge dan tidak ada deployment."
        )
    except Exception as exc:
        return f"Perintah coding dihentikan dengan aman ({type(exc).__name__}). Tidak ada klaim PR berhasil."
