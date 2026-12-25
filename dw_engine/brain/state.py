"""Deterministic reconciliation and verified Brain checkpoint records."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ReconciledState:
    memory_events: int
    latest_event_kind: str | None
    unresolved_tasks: tuple[str, ...]
    blocked_tasks: tuple[str, ...]
    accepted_tasks: tuple[str, ...]
    checkpoint_available: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "memory_events": self.memory_events,
            "latest_event_kind": self.latest_event_kind,
            "unresolved_tasks": list(self.unresolved_tasks),
            "blocked_tasks": list(self.blocked_tasks),
            "accepted_tasks": list(self.accepted_tasks),
            "checkpoint_available": self.checkpoint_available,
        }


class GlobalStateReconciler:
    """Rebuild a conservative task summary from every page of the verified journal."""

    def reconcile(self, memory) -> ReconciledState:
        count = memory.verify()
        tasks: dict[str, str] = {}
        latest = None
        checkpoint = False
        cursor = 0
        while True:
            page = memory.events_page(after_seq=cursor, limit=1000)
            if not page:
                break
            for event in page:
                latest = event["kind"]
                payload = event.get("payload", {})
                task_id = payload.get("task_id")
                if isinstance(task_id, str) and task_id:
                    if event["kind"] in {"pipeline_started", "task_started"}:
                        tasks[task_id] = "unresolved"
                    elif event["kind"] in {"pipeline_accepted", "task_accepted"}:
                        tasks[task_id] = "accepted"
                    elif event["kind"] in {"pipeline_blocked", "task_blocked", "pipeline_failed"}:
                        tasks[task_id] = "blocked"
                if event["kind"] == "unified_brain_checkpoint":
                    checkpoint = True
            cursor = page[-1]["seq"]
            if len(page) < 1000:
                break
        return ReconciledState(
            count,
            latest,
            tuple(sorted(key for key, value in tasks.items() if value == "unresolved")),
            tuple(sorted(key for key, value in tasks.items() if value == "blocked")),
            tuple(sorted(key for key, value in tasks.items() if value == "accepted")),
            checkpoint,
        )


def create_checkpoint(memory, state: dict[str, Any]) -> str:
    """Persist a bounded, journal-linked checkpoint; no external storage is implied."""
    import json
    encoded = json.dumps(state, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if len(encoded) > 32768:
        raise ValueError("Brain checkpoint exceeds the 32 KB limit.")
    memory.verify()
    return memory.append("unified_brain_checkpoint", {"schema": 1, "state": state})


def restore_checkpoint(memory) -> dict[str, Any] | None:
    """Restore the newest valid checkpoint across the full journal."""
    import json
    memory.verify()
    newest = None
    cursor = 0
    while True:
        page = memory.events_page(after_seq=cursor, limit=1000)
        if not page:
            break
        for event in page:
            if event["kind"] == "unified_brain_checkpoint":
                newest = event["payload"]
        cursor = page[-1]["seq"]
        if len(page) < 1000:
            break
    if newest is None:
        return None
    if newest.get("schema") != 1 or not isinstance(newest.get("state"), dict):
        raise ValueError("Brain checkpoint schema is invalid.")
    state = newest["state"]
    encoded = json.dumps(state, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if len(encoded) > 32768:
        raise ValueError("Brain checkpoint exceeds the 32 KB limit.")
    return state
