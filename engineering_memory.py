"""Small durable engineering memory with persistent DW phase acceptance."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

MAX_RECORDS = 100
MAX_TEXT = 1600


class EngineeringMemory:
    def __init__(self, records=None, accepted_phases=None, blocked_task_ids=None):
        self.records = list(records or [])[-MAX_RECORDS:]
        self.accepted_phases = sorted({p for p in (accepted_phases or []) if isinstance(p, int) and 0 <= p <= 30})
        self.blocked_task_ids = sorted({x for x in (blocked_task_ids or []) if isinstance(x, str) and re.fullmatch(r"[a-zA-Z0-9_.-]+", x)})

    @classmethod
    def read(cls, path):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return cls()
            records = data.get("records", [])
            accepted = data.get("accepted_phases", [])
            return cls(
                [item for item in records if isinstance(item, dict)] if isinstance(records, list) else [],
                accepted if isinstance(accepted, list) else [],
                data.get('blocked_task_ids', []) if isinstance(data.get('blocked_task_ids', []), list) else [],
            )
        except (OSError, ValueError, TypeError):
            return cls()

    def to_prompt(self, max_chars=12000):
        lines = [f"- DW phase acceptance recorded: {', '.join(map(str, self.accepted_phases)) or 'none'}", f"- DW blocked tasks (explicit unblock required): {', '.join(self.blocked_task_ids) or 'none'}"]
        if not self.records:
            return "\n".join(lines + ["No previous run memory. Establish a baseline and record concrete results."])
        for item in reversed(self.records):
            files = item.get("files", [])
            if not isinstance(files, list):
                files = []
            lines.append(
                "- " + str(item.get("timestamp", "")) + " | " +
                str(item.get("status", "")) + " | task: " +
                str(item.get("task", ""))[:MAX_TEXT] + " | result: " +
                str(item.get("summary", ""))[:MAX_TEXT] + " | files: " +
                ", ".join(str(x) for x in files[:16]) + " | feedback: " +
                str(item.get("feedback", ""))[:MAX_TEXT]
            )
        return "\n".join(lines)[:max_chars]

    def append(self, record):
        self.records.append(record)
        self.records = self.records[-MAX_RECORDS:]

    def write(self, path):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({
            "schema": 1,
            "records": self.records,
            "accepted_phases": self.accepted_phases,
            "blocked_task_ids": self.blocked_task_ids,
        }, indent=2) + "\n", encoding="utf-8")


def load_memory(path):
    return EngineeringMemory.read(path)


def record_run(path, *, task, summary, files, validation_feedback="", status="patch_generated"):
    memory = load_memory(path)
    memory.append({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "task": str(task)[:MAX_TEXT],
        "summary": str(summary)[:MAX_TEXT],
        "files": list(files)[:16],
        "feedback": str(validation_feedback)[:MAX_TEXT],
    })
    memory.write(path)


def mark_latest(path, status, feedback=""):
    memory = load_memory(path)
    if memory.records:
        latest = memory.records[-1]
        current_status = str(latest.get("status", "")).lower()
        target_status = str(status).lower()
        if target_status in {"blocked", "merged"} and current_status not in {"started", "patch_generated", "blocked"}:
            return False
        latest["status"] = str(status)[:80]
        latest["feedback"] = str(feedback)[:MAX_TEXT]
        task = str(latest.get("task", ""))
        task_match = re.search(r"\[DW_TASK_ID=([a-zA-Z0-9_.-]+)\]", task)
        task_id = task_match.group(1) if task_match else ""
        if str(status).lower() == "blocked" and task_id and task_id not in memory.blocked_task_ids:
            memory.blocked_task_ids.append(task_id)
            memory.blocked_task_ids.sort()
        if str(status).lower() == "merged":
            if task_id and task_id in memory.blocked_task_ids:
                memory.blocked_task_ids.remove(task_id)
            match = re.search(r"\[DW_PHASE_ACCEPTANCE=(\d{2})\]", task)
            if match:
                phase = int(match.group(1))
                if phase not in memory.accepted_phases:
                    memory.accepted_phases.append(phase)
                    memory.accepted_phases.sort()
        memory.write(path)
    return bool(memory.records)


def mark_phase_accepted(path, phase):
    memory = load_memory(path)
    if isinstance(phase, int) and 0 <= phase <= 30 and phase not in memory.accepted_phases:
        memory.accepted_phases.append(phase)
        memory.accepted_phases.sort()
        memory.write(path)
    return phase in memory.accepted_phases


def unblock_task(path, task_id):
    """Explicitly re-queue one blocked task; never auto-retry blocked work."""
    if not isinstance(task_id, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]+", task_id):
        raise ValueError("Invalid DW task ID.")
    memory = load_memory(path)
    blocked_records = [
        record for record in memory.records
        if str(record.get("status", "")).lower() == "blocked"
        and task_id in re.findall(r"\[DW_TASK_ID=([a-zA-Z0-9_.-]+)\]", str(record.get("task", "")))
    ]
    if task_id not in memory.blocked_task_ids and not blocked_records:
        return False
    memory.blocked_task_ids = [item for item in memory.blocked_task_ids if item != task_id]
    for record in blocked_records:
        record["status"] = "unblocked"
        record["feedback"] = "Explicitly unblocked for a new bounded execution attempt."
    memory.write(path)
    return True
