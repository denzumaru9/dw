#!/usr/bin/env python3
"""Select and advance the standalone DW roadmap using deterministic DW rules."""
import argparse
import json
import re
import subprocess
from pathlib import Path, PurePosixPath

PHASES_START = "A. GRAFIK ROADMAP RESMI"
PHASES_END = "STATUS ROADMAP"
BREAKDOWN_START = "WORK BREAKDOWN PER FASE"
BREAKDOWN_END = "ATURAN DEPENDENCY DAN ANTI-DEVIASI"
PHASE_RE = re.compile(r"^Fase\s+(\d+)\s+[—-]\s+(.+?)\s*$", re.IGNORECASE)
BREAKDOWN_RE = re.compile(r"^FASE\s+(\d+)\s+[—-]\s+(.+?)\s*$", re.IGNORECASE)
STRUCTURED_PHASE_RE = re.compile(r"^FASE\s+(\d+)\s+[—-]\s+(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
FIELD_RE = re.compile(r"^(Tujuan|Ruang lingkup|Deliverable|Dependensi|Validasi(?: implementasi)?|Acceptance(?: tahap ini| implementasi fase)?|Risiko|Status(?: saat ini| awal)?):\s*(.*)$", re.IGNORECASE)
REQUIRED_PHASE_FIELDS = ("tujuan", "ruang lingkup", "deliverable", "validasi", "acceptance")


class RoadmapError(ValueError):
    pass


def _structured_phase_sections(roadmap_text):
    """Read ROADMAP.txt phase blocks; a later detailed heading supersedes a summary heading."""
    headings = list(STRUCTURED_PHASE_RE.finditer(roadmap_text))
    sections = {}
    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(roadmap_text)
        fields, current = {}, None
        for line in roadmap_text[heading.end():end].splitlines():
            match = FIELD_RE.match(line.strip())
            if match:
                current = match.group(1).lower()
                if current.startswith("acceptance"):
                    current = "acceptance"
                elif current.startswith("validasi"):
                    current = "validasi"
                fields.setdefault(current, [])
                if match.group(2).strip():
                    fields[current].append(match.group(2).strip())
            elif current and line.strip():
                fields[current].append(line.strip())
        if all(fields.get(name) for name in REQUIRED_PHASE_FIELDS):
            sections[int(heading.group(1))] = {
                "title": heading.group(2).strip(),
                "fields": {name: " ".join(values).strip() for name, values in fields.items()},
            }
    return sections


def _validate_phase_continuity(phases):
    if not phases or sorted(phases) != list(range(max(phases) + 1)):
        raise RoadmapError("Official roadmap must contain a contiguous phase list starting at phase 0.")
    return phases


def parse_official_phases(roadmap_text):
    if PHASES_START in roadmap_text and PHASES_END in roadmap_text:
        section = roadmap_text.split(PHASES_START, 1)[1].split(PHASES_END, 1)[0]
        phases = {}
        for line in section.splitlines():
            match = PHASE_RE.match(line.strip())
            if match:
                phases[int(match.group(1))] = match.group(2).strip()
        if phases:
            return _validate_phase_continuity(phases)
    sections = _structured_phase_sections(roadmap_text)
    phases = {number: item["title"] for number, item in sections.items()}
    if not phases:
        raise RoadmapError("Official phase list or structured phase sections are missing.")
    return _validate_phase_continuity(phases)


def parse_phase_work_items(roadmap_text):
    if BREAKDOWN_START in roadmap_text and BREAKDOWN_END in roadmap_text:
        section = roadmap_text.split(BREAKDOWN_START, 1)[1].split(BREAKDOWN_END, 1)[0]
        result, current = {}, None
        for line in section.splitlines():
            heading = BREAKDOWN_RE.match(line.strip())
            if heading:
                current = int(heading.group(1))
                result.setdefault(current, [])
                continue
            if current is not None and line.startswith("- "):
                item = line[2:].strip()
                if item and not item.lower().startswith("tujuan:"):
                    result[current].append(item)
        return result

    sections = _structured_phase_sections(roadmap_text)
    labels = {
        "tujuan": "Tujuan", "ruang lingkup": "Ruang lingkup",
        "deliverable": "Deliverable", "validasi": "Validasi",
        "acceptance": "Acceptance",
    }
    result = {}
    for number, section in sections.items():
        fields = section["fields"]
        result[number] = [" | ".join(
            f"{labels[name]}: {fields[name]}" for name in REQUIRED_PHASE_FIELDS
        )]
    return result

def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, json.JSONDecodeError) as exc:
        raise RoadmapError(f"Cannot read {path}: {exc}") from exc


def merged_task_ids(memory):
    records = memory.get("records", []) if isinstance(memory, dict) else []
    if not isinstance(records, list):
        return set()
    completed = set()
    for record in records:
        if not isinstance(record, dict) or str(record.get("status", "")).lower() != "merged":
            continue
        task = record.get("task", "")
        if isinstance(task, str):
            completed.update(re.findall(r"\[DW_TASK_ID=([a-zA-Z0-9_.-]+)\]", task))
    return completed


def verified_existing_task_ids(evidence_registry, repo_root=None):
    """Return only tasks backed by merged commits, exact current file blobs, and passing CI metadata."""
    if evidence_registry is None:
        return set()
    if not isinstance(evidence_registry, dict) or evidence_registry.get("schema") not in (1, 2):
        raise RoadmapError("roadmap_evidence.json must use a supported schema (1 or 2).")
    entries = evidence_registry.get("verified_existing_tasks", [])
    if not isinstance(entries, list):
        raise RoadmapError("roadmap_evidence.json verified_existing_tasks must be an array.")

    root = Path(repo_root or Path.cwd()).resolve()
    verified = set()
    sha_pattern = re.compile(r"^[a-f0-9]{40}$", re.IGNORECASE)
    task_pattern = re.compile(r"^phase-\d+-task-\d+$")

    for entry in entries:
        if not isinstance(entry, dict):
            raise RoadmapError("Every existing-task evidence entry must be an object.")
        task_id = entry.get("task_id")
        merge_sha = entry.get("merge_commit_sha")
        pr_number = entry.get("pr_number")
        files = entry.get("files")
        markers = entry.get("required_markers")
        runs = entry.get("validation_runs")
        if (not isinstance(task_id, str) or not task_pattern.fullmatch(task_id)
                or not isinstance(merge_sha, str) or not sha_pattern.fullmatch(merge_sha)
                or not isinstance(pr_number, int) or pr_number < 1
                or not isinstance(files, dict) or not files
                or not isinstance(markers, list) or not markers
                or not isinstance(runs, list) or not runs):
            raise RoadmapError("Existing-task evidence is missing a valid task, merged PR, file, marker, or validation record.")

        if any(
            not isinstance(run, dict)
            or not isinstance(run.get("run_id"), int) or run["run_id"] < 1
            or not isinstance(run.get("head_sha"), str) or not sha_pattern.fullmatch(run["head_sha"])
            or run.get("conclusion") != "success"
            for run in runs
        ):
            raise RoadmapError(f"Existing-task evidence for {task_id} contains an invalid or non-passing CI record.")

        ancestor = subprocess.run(
            ["git", "merge-base", "--is-ancestor", merge_sha, "HEAD"],
            cwd=root, capture_output=True, text=True, check=False,
        )
        if ancestor.returncode != 0:
            continue

        valid = True
        source_seen = False
        test_seen = False
        contents = {}
        for relative, expected_blob in files.items():
            if not isinstance(relative, str) or not isinstance(expected_blob, str) or not sha_pattern.fullmatch(expected_blob):
                valid = False
                break
            rel = PurePosixPath(relative)
            normalized = rel.as_posix()
            if (rel.is_absolute() or ".." in rel.parts
                    or not normalized.startswith(("src/", "app/", "lib/", "tests/", "docs/", "scripts/"))):
                valid = False
                break
            target = root / normalized
            if target.is_symlink() or not target.is_file() or root not in target.resolve().parents:
                valid = False
                break
            tracked = subprocess.run(
                ["git", "ls-files", "--error-unmatch", normalized],
                cwd=root, capture_output=True, text=True, check=False,
            )
            blob = subprocess.run(
                ["git", "hash-object", "--", normalized],
                cwd=root, capture_output=True, text=True, check=False,
            )
            if tracked.returncode != 0 or blob.returncode != 0 or blob.stdout.strip().lower() != expected_blob.lower():
                valid = False
                break
            try:
                contents[normalized] = target.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                valid = False
                break
            is_test = ("test" in rel.name.lower() or "spec" in rel.name.lower()
                       or any("test" in part.lower() or "spec" in part.lower() for part in rel.parts))
            test_seen = test_seen or is_test
            source_seen = source_seen or not is_test

        if not valid or not source_seen or not test_seen:
            continue

        for marker in markers:
            if (not isinstance(marker, dict)
                    or marker.get("path") not in contents
                    or not isinstance(marker.get("contains"), str)
                    or not marker["contains"]
                    or marker["contains"] not in contents[marker["path"]]):
                valid = False
                break
        if valid:
            verified.add(task_id)

    return verified


def blocked_task_ids(memory):
    if not isinstance(memory, dict):
        return set()
    blocked = memory.get("blocked_task_ids", [])
    result = {x for x in blocked if isinstance(x, str)} if isinstance(blocked, list) else set()
    records = memory.get("records", [])
    if isinstance(records, list):
        for record in records:
            if not isinstance(record, dict) or str(record.get("status", "")).lower() != "blocked":
                continue
            task = record.get("task", "")
            if isinstance(task, str):
                result.update(re.findall(r"\[DW_TASK_ID=([a-zA-Z0-9_.-]+)\]", task))
    return result


def dw_accepted_phases(memory):
    if not isinstance(memory, dict):
        return set()
    phases = memory.get("accepted_phases", [])
    if not isinstance(phases, list):
        return set()
    return {p for p in phases if isinstance(p, int) and p >= 0}


def select_next_task(roadmap_text, execution_state, memory, existing_evidence=None, repo_root=None):
    # An intentionally empty roadmap is a valid bootstrap state, not corruption.
    # Discovery/audit work must finish before any phase task can be dispatched.
    if (isinstance(execution_state, dict)
            and execution_state.get("roadmap_status") == "reset_empty"):
        return {
            "status": "roadmap_uninitialized",
            "phase": None,
            "task": "",
            "reason": "The DW roadmap was intentionally reset. Complete repository discovery and define a new roadmap before dispatching implementation tasks.",
        }

    phases = parse_official_phases(roadmap_text)
    work_items = parse_phase_work_items(roadmap_text)
    if not isinstance(execution_state, dict) or execution_state.get("schema") not in (1, 2):
        raise RoadmapError("roadmap_execution.json must use a supported schema (1 or 2).")
    schema = execution_state["schema"]
    authorization = execution_state.get("authorization", {})
    if not isinstance(authorization, dict) or authorization.get("granted") is not True:
        return {"status": "waiting_authorization", "task": "", "reason": "Roadmap execution authorization is not recorded."}

    accepted = execution_state.get("accepted_phases", [])
    authorized = execution_state.get("authorized_phases", [])
    if not isinstance(accepted, list) or not isinstance(authorized, list):
        raise RoadmapError("accepted_phases and authorized_phases must be arrays.")
    accepted_set = {x for x in accepted if isinstance(x, int)}
    accepted_set.update(dw_accepted_phases(memory))
    authorized_set = {x for x in authorized if isinstance(x, int)}
    preverified = verified_existing_task_ids(existing_evidence, repo_root)
    completed = merged_task_ids(memory) | preverified
    blocked = blocked_task_ids(memory) - completed

    if schema == 2:
        next_phase = execution_state.get("active_phase")
        if not isinstance(next_phase, int) or isinstance(next_phase, bool) or next_phase not in phases:
            raise RoadmapError("schema 2 roadmap_execution.json requires a valid active_phase present in ROADMAP.txt.")
        if next_phase in accepted_set:
            raise RoadmapError("active_phase is already accepted; reconcile roadmap metadata before dispatch.")
        if any(number not in accepted_set for number in range(next_phase)):
            raise RoadmapError("Roadmap state is inconsistent: an earlier phase is not accepted.")
    else:
        next_phase = next((number for number in sorted(phases) if number not in accepted_set), None)
        if next_phase is None:
            return {"status": "roadmap_complete", "task": "", "reason": "DW has evaluated and recorded all configured roadmap phases as accepted."}
    if next_phase not in authorized_set:
        return {"status": "waiting_authorization", "phase": next_phase, "task": "", "reason": f"Phase {next_phase} is outside the authorized roadmap scope."}
    if any(number not in accepted_set for number in range(next_phase)):
        raise RoadmapError("Roadmap state is inconsistent: an earlier phase is not accepted.")

    items = work_items.get(next_phase, [])
    if not items:
        raise RoadmapError(f"Phase {next_phase} has no detailed work items in the roadmap.")
    phase_name = phases[next_phase]
    missing = [
        (index, item) for index, item in enumerate(items, 1)
        if f"phase-{next_phase:02d}-task-{index:02d}" not in completed
    ]
    blocked_indices = {
        index for index, _ in missing
        if f"phase-{next_phase:02d}-task-{index:02d}" in blocked
    }
    runnable = []
    for index, item in missing:
        task_id = f"phase-{next_phase:02d}-task-{index:02d}"
        if task_id in blocked:
            continue
        has_blocked_predecessor = any(blocked_index < index for blocked_index in blocked_indices)
        explicitly_independent = item.lower().startswith("[independent]")
        if not has_blocked_predecessor or explicitly_independent:
            runnable.append((index, item))
    if runnable:
        index, item = runnable[0]
        task_id = f"phase-{next_phase:02d}-task-{index:02d}"
        display_item = item[len("[independent]"):].strip() if item.lower().startswith("[independent]") else item
        task = (
            f"[DW_TASK_ID={task_id}] [ROADMAP_PHASE={next_phase}]\n"
            f"DW roadmap phase {next_phase} — {phase_name}.\n"
            f"Assigned work item: {display_item}\n\n"
            "Implement this one bounded work item only. Inspect the current repository and relevant phase specifications first. "
            "Preserve accepted behavior, add meaningful regression tests, and report exact changed paths and validation evidence. "
            "Do not claim phase acceptance from a task merge. Critical/high-risk, secret, paid-service, production, signing, or "
            "out-of-scope actions remain blocked unless already explicitly authorized. Never weaken fail-closed security controls."
        )
        return {"status": "task_assigned", "phase": next_phase, "phase_name": phase_name,
                "task_id": task_id, "task": task,
                "reason": "Selected the first unmerged, non-blocked work item after reconciling verified prior merged evidence; blocked tasks are not retried automatically.",
                "verified_existing_task_ids": sorted(preverified)}

    if missing:
        blocked_ids = sorted(blocked)
        return {"status": "phase_blocked", "phase": next_phase, "phase_name": phase_name,
                "task": "", "blocked_task_ids": blocked_ids,
                "reason": "No runnable task remains. Tasks after a blocked predecessor are deferred unless explicitly tagged [independent]; resolve the blocker or verify and mark a truly independent task."}

    review_id = f"phase-{next_phase:02d}-acceptance-review"
    if review_id in blocked:
        return {"status": "phase_blocked", "phase": next_phase, "phase_name": phase_name,
                "task": "", "blocked_task_ids": [review_id],
                "reason": "The phase acceptance audit is blocked and requires explicit recovery before phase progression."}
    if review_id not in completed:
        checklist = "\n".join(f"- {item}" for item in items)
        task = (
            f"[DW_TASK_ID={review_id}] [DW_PHASE_ACCEPTANCE={next_phase:02d}] [ROADMAP_PHASE={next_phase}]\n"
            f"DW PHASE-LEVEL ACCEPTANCE AUDIT: Fase {next_phase} — {phase_name}.\n"
            "All registered implementation work items have merged. Do NOT simply rubber-stamp them. "
            "Independently inspect the complete phase implementation, phase-specific acceptance/specification documents, "
            "test coverage, security implications, integration behavior, and known limitations. Evaluate every item below "
            "against actual code and reproducible evidence. The audit patch must add or materially extend meaningful "
            "phase-level regression/integration tests under the existing source/test scope, covering real behavior and "
            "edge cases; never add cosmetic or vacuous tests just to create a diff. Make bounded fixes where evidence exposes "
            "a defect. Do not fabricate device, production, provider, or runtime evidence. "
            "If a required criterion cannot be verified or a blocker remains, make the independent reviewer fail closed; "
            "do not mark this audit successful. Critical/high/blocking findings and test gaps must be zero. "
            "The resulting patch must provide concrete code/test evidence for the independent reviewer.\n"
            f"Phase work-breakdown criteria:\n{checklist}\n"
            "Only a merged audit task that passes the independent reviewer and every required exact-head CI/security check "
            "will cause DW to record this phase as accepted and dispatch the next phase. Owner review is deferred until the "
            "entire configured roadmap reaches its final review."
        )
        return {"status": "phase_acceptance_audit", "phase": next_phase, "phase_name": phase_name,
                "task_id": review_id, "task": task,
                "reason": "Implementation items are merged; DW is assigning an independent phase-level acceptance audit."}

    return {"status": "phase_acceptance_pending_record", "phase": next_phase, "phase_name": phase_name,
            "task": "", "reason": "Phase audit task merged but durable DW acceptance metadata is missing; fail closed for recovery."}


def write_github_output(path, result):
    if not path:
        return
    with open(path, "a", encoding="utf-8") as handle:
        for key in ("status", "phase", "phase_name", "task_id"):
            if key in result:
                handle.write(f"{key}={result[key]}\n")
        task = result.get("task", "")
        if task:
            handle.write("task<<DW_ROADMAP_TASK_EOF\n" + task + "\nDW_ROADMAP_TASK_EOF\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roadmap", type=Path, default=Path("ROADMAP.txt"))
    parser.add_argument("--state", type=Path, default=Path("roadmap_execution.json"))
    parser.add_argument("--memory", type=Path, default=Path("engineering-memory.json"))
    parser.add_argument("--github-output", default="")
    args = parser.parse_args()
    try:
        result = select_next_task(
            args.roadmap.read_text(encoding="utf-8"),
            load_json(args.state, {}),
            load_json(args.memory, {"records": []}),
            load_json("roadmap_evidence.json", {"schema": 1, "verified_existing_tasks": []}),
            Path.cwd(),
        )
        write_github_output(args.github_output, result)
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, RoadmapError) as exc:
        print(json.dumps({"status": "error", "task": "", "reason": str(exc)}, ensure_ascii=False))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
