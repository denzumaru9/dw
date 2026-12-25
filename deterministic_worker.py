#!/usr/bin/env python3
"""Compatibility entrypoint; deterministic tasks execute through dw_engine Runtime."""
from dw_engine.worker import WorkerTaskError, main, run_registered_task

TaskError = WorkerTaskError

def apply_next_task(root, task_file, task_id=None):
    return run_registered_task(root, task_file, task_id)

if __name__ == "__main__":
    raise SystemExit(main())
