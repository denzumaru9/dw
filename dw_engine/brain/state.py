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
        return {"memory_events": self.memory_events, "latest_event_kind": self.latest_event_kind,
                "unresolved_tasks": list(self.unresolved_tasks), "blocked_tasks": list(self.blocked_tasks),
                "accepted_tasks": list(self.accepted_tasks), "checkpoint_available": self.checkpoint_available}

class GlobalStateReconciler:
    """Rebuild a conservative task summary from the verified append-only journal."""
    def reconcile(self, memory) -> ReconciledState:
        count = memory.verify()
        events = memory.events(limit=1000)
        tasks: dict[str, str] = {}
        for event in events:
            payload = event.get("payload", {})
            task_id = payload.get("task_id")
            if not isinstance(task_id, str) or not task_id:
                continue
            if event["kind"] in {"pipeline_started", "task_started"}:
                tasks[task_id] = "unresolved"
            elif event["kind"] in {"pipeline_accepted", "task_accepted"}:
                tasks[task_id] = "accepted"
            elif event["kind"] in {"pipeline_blocked", "task_blocked", "pipeline_failed"}:
                tasks[task_id] = "blocked"
        latest = events[-1]["kind"] if events else None
        checkpoint = any(event["kind"] == "unified_brain_checkpoint" for event in events)
        return ReconciledState(count, latest,
            tuple(sorted(k for k,v in tasks.items() if v == "unresolved")),
            tuple(sorted(k for k,v in tasks.items() if v == "blocked")),
            tuple(sorted(k for k,v in tasks.items() if v == "accepted")), checkpoint)

def create_checkpoint(memory, state: dict[str, Any]) -> str:
    """Persist a bounded, journal-linked checkpoint; no external storage is implied."""
    import json
    encoded = json.dumps(state, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if len(encoded) > 32768:
        raise ValueError("Brain checkpoint exceeds the 32 KB limit.")
    memory.verify()
    return memory.append("unified_brain_checkpoint", {"schema": 1, "state": state})

def restore_checkpoint(memory) -> dict[str, Any] | None:
    """Restore the newest valid checkpoint only after verifying the complete journal."""
    import json
    memory.verify()
    for event in reversed(memory.events(limit=1000)):
        if event["kind"] == "unified_brain_checkpoint":
            payload = event["payload"]
            if payload.get("schema") != 1 or not isinstance(payload.get("state"), dict):
                raise ValueError("Brain checkpoint schema is invalid.")
            encoded = json.dumps(payload["state"], sort_keys=True, separators=(",", ":"), allow_nan=False)
            if len(encoded) > 32768:
                raise ValueError("Brain checkpoint exceeds the 32 KB limit.")
            return payload["state"]
    return None
