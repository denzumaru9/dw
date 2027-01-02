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
OFFICIAL_HEADING_RE = re.compile(r"^FASE\s+(\d+)\s+[—-]\s+(.+?)\s*$", re.IGNORECASE)
ROADMAP_FIELD_RE = re.compile(r"^(Tujuan|Ruang lingkup|Deliverable|Dependensi|Validasi(?: implementasi)?|Acceptance(?: tahap ini| implementasi fase)?|Risiko|Status(?: awal| saat ini)?):\s*(.*)$", re.IGNORECASE)


class RoadmapError(ValueError):
    pass


def parse_official_phases(roadmap_text):
    """Read both the legacy delimited format and the current numbered phase headings."""
    if PHASES_START in roadmap_text and PHASES_END in roadmap_text:
        section = roadmap_text.split(PHASES_START, 1)[1].split(PHASES_END, 1)[0]
        phases = {}
        for line in section.splitlines():
            match = PHASE_RE.match(line.strip())
            if match:
                phases[int(match.group(1))] = match.group(2).strip()
    else:
        # The current ROADMAP.txt uses one heading per phase rather than the
        # historical A. GRAFIK ROADMAP RESMI / STATUS ROADMAP markers.
        # Phase 0 may also be mentioned in the operational preamble; the
        # canonical phase definition appears later and therefore wins.
        phases = {}
        for line in roadmap_text.splitlines():
            match = OFFICIAL_HEADING_RE.match(line.strip())
            if match:
                phases[int(match.group(1))] = match.group(2).strip()
    if not phases or sorted(phases) != list(range(max(phases) + 1)):
        raise RoadmapError("Official roadmap must contain a contiguous phase list starting at phase 0.")
    return phases


def phase_file_scope(roadmap_text, phase_number):
    """Extract only the official source/integration/test paths for one phase contract."""
    lines = roadmap_text.splitlines()
    headings = [
        (index, int(match.group(1)))
        for index, line in enumerate(lines)
        if (match := OFFICIAL_HEADING_RE.match(line.strip()))
    ]
    start = next((index for index, number in headings if number == phase_number), None)
    if start is None:
        return []
    end = next((index for index, number in headings if index > start), len(lines))
    scope_start = re.compile(r"^(?:File utama|Integration surface|Tes):\s*", re.IGNORECASE)
    scope_end = re.compile(
        r"^(?:Tujuan|Ruang lingkup|Deliverable|Dependensi|Validasi(?: implementasi)?|"
        r"Acceptance(?: tahap ini| implementasi fase)?|Risiko|Status(?: awal| saat ini)?):",
        re.IGNORECASE,
    )
    collecting = False
    found = []
    for line in lines[start + 1:end]:
        stripped = line.strip()
        if scope_start.match(stripped):
            collecting = True
        elif scope_end.match(stripped):
            collecting = False
        if collecting:
            found.extend(re.findall(r"\x60([^\x60]+)\x60", stripped))
    return list(dict.fromkeys(found))


def parse_phase_work_items(roadmap_text):
    """Read legacy work-breakdown lists or derive bounded items from phase contracts."""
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

    # Current roadmap phases are written as contracts (scope, deliverables,
    # validation and acceptance), not as a separate WORK BREAKDOWN section.
    # Convert those explicit contract fields into traceable dispatcher items.
    headings = []
    for index, line in enumerate(roadmap_text.splitlines()):
        match = OFFICIAL_HEADING_RE.match(line.strip())
        if match:
            headings.append((index, int(match.group(1))))
    lines = roadmap_text.splitlines()
    latest = {}
    for position, (start, phase_number) in enumerate(headings):
        end = headings[position + 1][0] if position + 1 < len(headings) else len(lines)
        latest[phase_number] = lines[start + 1:end]

    result = {}
    accepted_fields = {"ruang lingkup", "deliverable", "validasi", "validasi implementasi", "acceptance", "acceptance tahap ini", "acceptance implementasi fase"}
    for phase_number, phase_lines in latest.items():
        items = []
        current_label = None
        current_parts = []

        def flush():
            if current_label in accepted_fields and current_parts:
                value = " ".join(part.strip() for part in current_parts if part.strip())
                if value:
                    normalized_label = (
                        "ruang lingkup" if current_label == "ruang lingkup"
                        else "deliverable" if current_label == "deliverable"
                        else "validasi" if current_label.startswith("validasi")
                        else "acceptance"
                    )
                    items.append(f"{normalized_label}: {value}")

        for line in phase_lines:
            stripped = line.strip()
            field = ROADMAP_FIELD_RE.match(stripped)
            if field:
                flush()
                current_label = field.group(1).lower()
                current_parts = [field.group(2).strip()] if field.group(2).strip() else []
            elif not stripped:
                flush()
                current_label, current_parts = None, []
            elif current_label is not None:
                current_parts.append(stripped)
        flush()
        if items:
            result[phase_number] = items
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
    if (not isinstance(evidence_registry, dict)
            or type(evidence_registry.get("schema")) is not int
            or evidence_registry.get("schema") not in {1, 2}):
        raise RoadmapError("roadmap_evidence.json must use supported schema 1 or 2.")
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
                    or not normalized.startswith(("src/", "app/", "lib/", "dw_engine/", "tests/", "docs/", "scripts/"))):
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


def select_next_task(roadmap_text, execution_state, memory, existing_evidence=None, repo_root=None, *, completed_task_ids=None, ledger_blocked_task_ids=None):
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
    if (not isinstance(execution_state, dict)
            or type(execution_state.get("schema")) is not int
            or execution_state.get("schema") not in {1, 2}):
        raise RoadmapError("roadmap_execution.json must use supported schema 1 or 2.")
    authorization = execution_state.get("authorization", {})
    if not isinstance(authorization, dict) or authorization.get("granted") is not True:
        return {"status": "waiting_authorization", "task": "", "reason": "Roadmap execution authorization is not recorded."}

    if execution_state.get("dispatch_mode") == "implementation_queue":
        queue = execution_state.get("implementation_queue", [])
        if (not isinstance(queue, list) or not queue
                or any(type(number) is not int or number not in phases for number in queue)
                or queue != sorted(set(queue))):
            raise RoadmapError("implementation_queue must be a sorted unique list of official phase numbers.")
        authorized = execution_state.get("authorized_phases", [])
        if not isinstance(authorized, list):
            raise RoadmapError("authorized_phases must be an array.")
        authorized_set = {number for number in authorized if type(number) is int}
        implementation_completed = execution_state.get("implementation_completed_phases", [])
        if (not isinstance(implementation_completed, list)
                or any(type(number) is not int or number not in queue for number in implementation_completed)
                or implementation_completed != sorted(set(implementation_completed))):
            raise RoadmapError("implementation_completed_phases must be a sorted unique subset of implementation_queue.")
        implementation_completed_set = set(implementation_completed)
        next_phase = next((number for number in queue if number not in implementation_completed_set), None)
        declared_active = execution_state.get("active_phase")
        if declared_active is not None and next_phase is not None and declared_active != next_phase:
            raise RoadmapError("active_phase must match the next implementation phase.")
        preverified = verified_existing_task_ids(existing_evidence, repo_root)
        completed = merged_task_ids(memory) | preverified | {
            item for item in (completed_task_ids or []) if isinstance(item, str)
        }
        blocked = (blocked_task_ids(memory) | {
            item for item in (ledger_blocked_task_ids or []) if isinstance(item, str)
        }) - completed
        for phase_number in queue:
            if phase_number in implementation_completed_set:
                continue
            if phase_number not in authorized_set:
                return {"status": "waiting_authorization", "phase": phase_number, "task": "",
                        "reason": f"Phase {phase_number} is outside the authorized implementation queue."}
            items = work_items.get(phase_number, [])
            if not items:
                raise RoadmapError(f"Phase {phase_number} has no bounded implementation work items.")
            missing = [
                (index, item) for index, item in enumerate(items, 1)
                if f"phase-{phase_number:02d}-task-{index:02d}" not in completed
            ]
            blocked_ids = [
                f"phase-{phase_number:02d}-task-{index:02d}"
                for index, _ in missing
                if f"phase-{phase_number:02d}-task-{index:02d}" in blocked
            ]
            if blocked_ids:
                return {"status": "phase_blocked", "phase": phase_number,
                        "phase_name": phases[phase_number], "task": "",
                        "blocked_task_ids": blocked_ids,
                        "reason": "A bounded task in this phase is blocked; later phases remain queued."}
            if missing:
                index, item = missing[0]
                task_id = f"phase-{phase_number:02d}-task-{index:02d}"
                display_item = item[len("[independent]"):].strip() if item.lower().startswith("[independent]") else item
                phase_paths = phase_file_scope(roadmap_text, phase_number)
                phase_scope = ", ".join(phase_paths)
                task = (
                    f"[DW_TASK_ID={task_id}] [ROADMAP_PHASE={phase_number}]\n"
                    "Implement code changes for this bounded roadmap work item.\n"
                    f"DW implementation queue phase {phase_number} — {phases[phase_number]}.\n"
                    f"Assigned bounded work item: {display_item}\n"
                    f"Official phase source and test files: {phase_scope}\n"
                    "Inspect the listed production modules and tests first. Identify one concrete, reproducible code defect "
                    "or missing integration directly related to this work item; implement the smallest safe source fix and "
                    "focused regression test. Keep edits within the listed phase files. Do not edit documentation or runbooks. "
                    "Use the read-only supporting API context to call real existing signatures. Do not invent module-level APIs or duplicate Runtime methods. "
                    "Do not edit authentication, security, authorization, privilege, secrets, cryptography, CI, deployment, "
                    "or production files. If no safe code issue is supported by evidence, stop and report it rather than inventing one.\n\n"
                    "Implement this one small work item only. Read ROADMAP.txt and the relevant WORK_LOG.md context first. "
                    "Use the smallest safe patch, preferably one production file plus one focused test file; respect the "
                    "existing low-resource model limits, exact path allowlist, and patch-size limits. Preserve current behavior. "
                    "Do not run Android device acceptance, deployment, paid services, or external fallback. "
                    "Do not mark any phase accepted or complete; this queue is implementation-only. "
                    "Critical security/auth/privilege/secrets/crypto/CI privilege/production changes remain blocked without specific approval."
                )
                return {"status": "task_assigned", "phase": phase_number,
                        "phase_name": phases[phase_number], "task_id": task_id, "task": task,
                        "reason": "Selected the first unmerged bounded task in the owner-authorized implementation queue.",
                        "verified_existing_task_ids": sorted(preverified)}
        return {"status": "implementation_queue_complete", "task": "",
                "implementation_phases": queue,
                "accepted_phases": execution_state.get("accepted_phases", []),
                "reason": "All implementation work items in phases 1-9 are merged; no phase acceptance is implied."}

    accepted = execution_state.get("accepted_phases", [])
    authorized = execution_state.get("authorized_phases", [])
    if not isinstance(accepted, list) or not isinstance(authorized, list):
        raise RoadmapError("accepted_phases and authorized_phases must be arrays.")
    accepted_set = {x for x in accepted if isinstance(x, int)}
    accepted_set.update(dw_accepted_phases(memory))
    authorized_set = {x for x in authorized if isinstance(x, int)}
    preverified = verified_existing_task_ids(existing_evidence, repo_root)
    ledger_completed = {item for item in (completed_task_ids or []) if isinstance(item, str)}
    completed = merged_task_ids(memory) | preverified | ledger_completed
    ledger_blocked = {item for item in (ledger_blocked_task_ids or []) if isinstance(item, str)}
    blocked = (blocked_task_ids(memory) | ledger_blocked) - completed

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

    validation_id = f"phase-{next_phase:02d}-acceptance-validation"
    if validation_id in blocked:
        return {"status": "phase_blocked", "phase": next_phase, "phase_name": phase_name,
                "task": "", "blocked_task_ids": [validation_id],
                "reason": "The phase acceptance validation is blocked; resolve its test/evidence blocker before phase progression."}
    if validation_id not in completed:
        checklist = "\n".join(f"- {item}" for item in items)
        task = (
            f"[DW_TASK_ID={validation_id}] [DW_PHASE_ACCEPTANCE={next_phase:02d}] [ROADMAP_PHASE={next_phase}]\n"
            f"DW PHASE-LEVEL ACCEPTANCE VALIDATION: Fase {next_phase} — {phase_name}.\n"
            "All registered implementation work items have merged. Run the phase acceptance and integration test suite "
            "against the exact merged source. Verify each criterion below using reproducible behavior and commit-bound "
            "evidence; do not infer success from file presence, isolated tests, or claims. Add or materially extend tests "
            "only where a real coverage gap exists, and make bounded fixes where a failing test exposes a defect. "
            "Do not add cosmetic tests, invent device/provider/production evidence, or change protected operations. "
            "If a criterion cannot be verified or a blocker remains, record the validation as BLOCKED and do not accept "
            "the phase. No independent-review task or reviewer approval is required.\n"
            f"Phase work-breakdown criteria:\n{checklist}\n"
            "Only a merged validation task that passes the required acceptance tests and exact-head CI checks may cause "
            "DW to record the phase as accepted and dispatch the next phase. Any explicitly required manual Owner/device "
            "acceptance remains a separate evidence item and must not be inferred from CI."
        )
        return {"status": "phase_acceptance_validation", "phase": next_phase, "phase_name": phase_name,
                "task_id": validation_id, "task": task,
                "reason": "Implementation items are merged; DW is assigning the phase acceptance test/evidence validation."}

    return {"status": "phase_acceptance_pending_record", "phase": next_phase, "phase_name": phase_name,
            "task": "", "reason": "Phase acceptance validation merged but durable DW acceptance metadata is missing; fail closed for recovery."}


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
