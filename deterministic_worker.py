#!/usr/bin/env python3
"""Apply pre-authored deterministic source patches without an AI provider."""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

ALLOWED_ROOT_FILES = {"engineering_memory.py", "deterministic_worker.py", "gemini_runner.py", "llm_provider.py", "local_coding_engine.py", "roadmap_dispatcher.py", "dw_context_engine.py", "independent_reviewer.py", "recovery_agent.py"}
ALLOWED_PREFIXES = ("src/", "app/", "lib/", "tests/", "docs/", "scripts/")
ALLOWED_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".kt", ".java"}


class TaskError(RuntimeError):
    pass


def _safe_target(root: Path, relative: str) -> Path:
    rel = PurePosixPath(relative)
    if rel.is_absolute() or not relative or ".." in rel.parts:
        raise TaskError(f"Unsafe task path: {relative!r}")
    normalized = rel.as_posix()
    if not (normalized in ALLOWED_ROOT_FILES or normalized.startswith(ALLOWED_PREFIXES)):
        raise TaskError(f"Task path is outside the source allowlist: {relative}")
    if Path(normalized).suffix.lower() not in ALLOWED_SUFFIXES:
        raise TaskError(f"Unsupported source extension: {relative}")
    target = root / normalized
    if target.is_symlink() or not target.is_file():
        raise TaskError(f"Target must be an existing regular file: {relative}")
    if root.resolve() not in target.resolve().parents:
        raise TaskError(f"Target escapes repository root: {relative}")
    tracked = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--error-unmatch", normalized],
        capture_output=True, text=True, check=False,
    )
    if tracked.returncode != 0:
        raise TaskError(f"Target is not tracked by Git: {relative}")
    return target


def _atomic_write(path: Path, content: str) -> None:
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", newline="\n", dir=path.parent,
        prefix=f".{path.name}.", delete=False,
    ) as handle:
        temp_path = Path(handle.name)
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp_path, path)


def apply_next_task(root: Path, task_file: Path, task_id: str | None = None):
    root = root.resolve()
    manifest = json.loads(task_file.read_text(encoding="utf-8"))
    tasks = manifest.get("tasks") if isinstance(manifest, dict) else None
    if not isinstance(tasks, list):
        raise TaskError("DW task manifest must contain a tasks array.")
    for task in tasks:
        if not isinstance(task, dict):
            raise TaskError("Every task must be an object.")
        if task_id and task.get("id") != task_id:
            continue
        required = ("id", "path", "before", "after")
        if any(not isinstance(task.get(key), str) or not task[key] for key in required):
            raise TaskError("Task is missing a valid id/path/before/after field.")
        target = _safe_target(root, task["path"])
        original = target.read_text(encoding="utf-8")
        occurrences = original.count(task["before"])
        expected = task.get("expected_occurrences", 1)
        if not isinstance(expected, int) or expected < 1:
            raise TaskError(f"Invalid expected_occurrences in task {task['id']}.")
        if occurrences == 0:
            if task_id:
                return {"status": "stale", "task_id": task["id"], "path": task["path"]}
            continue
        if occurrences != expected:
            raise TaskError(
                f"Task {task['id']} expected {expected} exact match(es), found {occurrences}."
            )
        updated = original.replace(task["before"], task["after"])
        if updated == original:
            raise TaskError(f"Task {task['id']} would be a no-op.")
        _atomic_write(target, updated)
        return {
            "status": "applied", "task_id": task["id"], "path": task["path"],
            "summary": task.get("summary", task["id"]),
        }
    return {"status": "no_pending_task" if not task_id else "not_found"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--task-file", type=Path, default=Path("deterministic_tasks.json"))
    parser.add_argument("--task-id")
    args = parser.parse_args()
    task_file = args.task_file if args.task_file.is_absolute() else args.root / args.task_file
    result = apply_next_task(args.root, task_file, args.task_id)
    print(json.dumps(result, ensure_ascii=False))
    if result["status"] not in {"applied", "no_pending_task"}:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
