"""Evidence-grounded task and repository context retrieval for the standalone DW coding worker.

This module is deterministic: it does not call an AI provider, access secrets, or
write repository files. It ranks existing tracked source/tests from task intent,
roadmap identifiers, path/domain signals, and actual source content.
"""
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

TOKEN_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9_]{1,}")
TASK_ID_RE = re.compile(r"\[DW_TASK_ID=([a-zA-Z0-9_.-]+)\]")
PHASE_RE = re.compile(r"\[ROADMAP_PHASE=(\d+)\]")

# Accept both DW's canonical FASE headings and external Markdown roadmaps
# that use Indonesian TAHAP headings. The optional Markdown prefix is ignored
# when extracting the phase name and number.
PHASE_HEADING_RE = re.compile(
    r"^(?P<markdown>#{1,6}\\s*)?(?:FASE|TAHAP)\\s+(?P<number>\\d+)\\s+[—-]\\s+(?P<name>.+?)\\s*$",
    re.IGNORECASE,
)
MARKDOWN_HEADING_RE = re.compile(r"^(?P<level>#{1,6})\\s+")

# Domain vocabulary is intentionally explicit and inspectable. It adds related
# implementation terms without allowing a generic word such as "account" to
# dominate unrelated modules.
DOMAIN_RULES = {
    "execution_engine": {
        "terms": {"worker", "dispatch", "execute", "execution", "job", "queue", "retry", "timeout", "recovery", "scheduler", "automation"},
        "paths": {"worker", "dispatch", "execution", "queue", "job", "scheduler"},
        "aliases": {"execute": {"execution", "run", "worker"}, "dispatch": {"queue", "job"}},
    },
    "repository_context": {
        "terms": {"repository", "source", "index", "context", "symbol", "file", "path", "search", "rank", "evidence"},
        "paths": {"context", "index", "repository", "search", "source"},
        "aliases": {"repository": {"repo", "codebase", "workspace"}, "context": {"index", "evidence", "source"}},
    },
    "provider_runtime": {
        "terms": {"model", "provider", "inference", "prompt", "generation", "llm", "local", "endpoint", "runtime"},
        "paths": {"provider", "model", "llm", "runtime", "inference"},
        "aliases": {"model": {"provider", "inference"}, "generation": {"coding", "prompt"}},
    },
    "validation_testing": {
        "terms": {"test", "testing", "validation", "validate", "acceptance", "review", "assertion", "regression", "compiler", "lint"},
        "paths": {"test", "tests", "validation", "review", "acceptance"},
        "aliases": {"test": {"testing", "regression", "assertion"}, "validation": {"acceptance", "review", "check"}},
    },
    "security_safety": {
        "terms": {"security", "permission", "authorization", "authentication", "secret", "credential", "boundary", "sandbox", "isolation"},
        "paths": {"security", "auth", "permission", "sandbox", "isolation"},
        "aliases": {"security": {"safety", "boundary", "isolation"}, "permission": {"authorization", "access"}},
    },
    "state_memory": {
        "terms": {"memory", "state", "history", "persist", "storage", "record", "retention", "recall", "checkpoint"},
        "paths": {"memory", "state", "history", "storage", "checkpoint"},
        "aliases": {"history": {"record", "memory"}, "persist": {"storage", "save", "checkpoint"}},
    },
    "workflow_automation": {
        "terms": {"workflow", "automation", "github", "action", "branch", "commit", "pull", "request", "merge", "schedule"},
        "paths": {"workflow", "github", "actions", "git", "branch"},
        "aliases": {"workflow": {"automation", "action", "schedule"}, "commit": {"branch", "merge"}},
    },
}

STOP_WORDS = {
    "this", "that", "with", "from", "into", "what", "when", "where", "which", "should",
    "must", "have", "has", "been", "being", "and", "the", "for", "are", "was", "were",
    "task", "phase", "implement", "implementation", "create", "add", "update", "fix",
    "complete", "define", "work", "item", "requirement", "expected", "result",
}

BLOCKED_PATH_PARTS = {"crypto", "secrets", "billing", "payment", "credentials"}
ALLOWED_EXTENSIONS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".kt", ".java", ".xml", ".css", ".scss", ".json", ".md", ".yml", ".yaml", ".toml", ".txt", ".sh", ".sql", ".html", ".svg"}


def extract_task_metadata(task: str) -> dict:
    task_id = TASK_ID_RE.search(str(task))
    phase = PHASE_RE.search(str(task))
    return {
        "task_id": task_id.group(1) if task_id else None,
        "phase": int(phase.group(1)) if phase else None,
        "text": re.sub(r"\[[A-Z_]+=[^]]+\]", " ", str(task)),
    }


def tokenize(text: str) -> set[str]:
    # Split camelCase and snake_case so identifiers like ownerIdentityStore
    # and provider_user_id match ordinary task language.
    normalized = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(text)).replace("_", " ")
    return {token.lower() for token in TOKEN_RE.findall(normalized) if token.lower() not in STOP_WORDS}


def infer_domains(task: str) -> list[str]:
    words = tokenize(task)
    scores = {}
    for domain, config in DOMAIN_RULES.items():
        terms = set(config["terms"])
        for term, aliases in config.get("aliases", {}).items():
            if term in words:
                terms.update(aliases)
        score = len(words & terms)
        if score:
            scores[domain] = score
    if not scores:
        return []
    best = max(scores.values())
    # Keep only domains close to the strongest signal, avoiding unrelated
    # context bundles from weak incidental words.
    return [name for name, score in sorted(scores.items(), key=lambda x: (-x[1], x[0]))
            if score >= max(2, best - 1)][:2]


def _safe_source_path(name: str) -> bool:
    path = PurePosixPath(name)
    return (not path.is_absolute() and ".." not in path.parts
            and name.startswith(("src/", "app/", "lib/", "tests/", "docs/", "scripts/", "dw_engine/", ".github/", ".dw/"))
            and path.suffix.lower() in ALLOWED_EXTENSIONS
            and not any(part.lower() in BLOCKED_PATH_PARTS for part in path.parts)
            and path.name.lower() not in {"package.json", "pnpm-lock.yaml", "yarn.lock", "package-lock.json"})


def _path_domain_score(name: str, domains: list[str]) -> int:
    parts = {part.lower() for part in PurePosixPath(name).parts}
    score = 0
    for domain in domains:
        score += 5 * len(parts & DOMAIN_RULES[domain]["paths"])
    return score


def analyze_task_intent(task: str) -> dict:
    """Convert a task string into a small, auditable deterministic task brief."""
    metadata = extract_task_metadata(task)
    text = re.sub(r"\s+", " ", metadata["text"]).strip()
    words = tokenize(text)
    action_patterns = {
        "define": r"\b(define|establish|specify)\b",
        "implement": r"\b(implement|build|create|add|introduce)\b",
        "fix": r"\b(fix|repair|resolve|correct)\b",
        "test": r"\b(test|verify|validate|cover)\b",
        "integrate": r"\b(integrate|connect|wire|link)\b",
        "refactor": r"\b(refactor|restructure|simplify)\b",
    }
    actions = [name for name, pattern in action_patterns.items() if re.search(pattern, text, re.IGNORECASE)]
    domains = infer_domains(text)
    expected = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        sentence = sentence.strip(" -")
        if len(sentence) >= 18 and re.search(r"\b(should|must|ensure|support|allow|prevent|reject|persist|return|provide|require)\b", sentence, re.IGNORECASE):
            expected.append(sentence[:300])
    ambiguity = []
    if len(words) < 4:
        ambiguity.append("task description has too few meaningful terms")
    if not domains:
        ambiguity.append("task intent has no recognized repository domain")
    if not expected:
        ambiguity.append("task description does not state an observable expected behavior")
    return {
        "task_id": metadata["task_id"], "phase": metadata["phase"], "summary": text[:500],
        "actions": actions[:4], "domains": domains, "key_terms": sorted(words)[:30],
        "expected_behaviors": expected[:6], "ambiguity": ambiguity,
        "confidence": "high" if domains and expected and len(words) >= 6 else "medium" if domains else "low",
    }


def rank_repository_targets(task: str, tracked_paths, root: Path, limit: int = 16) -> dict:
    """Rank tracked source files and expose explainable evidence per candidate."""
    metadata = extract_task_metadata(task)
    words = tokenize(metadata["text"])
    domains = infer_domains(metadata["text"])
    candidates = []
    for name in tracked_paths:
        if not _safe_source_path(name):
            continue
        path = root / name
        if path.is_symlink() or not path.is_file() or root.resolve() not in path.resolve().parents:
            continue
        try:
            body = path.read_text(encoding="utf-8")[:100000]
        except (OSError, UnicodeDecodeError):
            continue
        searchable = tokenize(name.replace("/", " ") + " " + body)
        overlap = words & searchable
        domain_score = _path_domain_score(name, domains)
        lexical_score = sum(1 for word in words if word in searchable)
        # Task ID/source-name matches are high-value evidence, not a blanket
        # anchor; actual phase task content still determines the target domain.
        task_id = metadata["task_id"] or ""
        id_terms = set(TOKEN_RE.findall(task_id.replace("-", " ")))
        id_score = 8 * len(id_terms & tokenize(name))
        test_bonus = 2 if "test" in name.lower() or "spec" in name.lower() else 0
        score = lexical_score + domain_score + id_score + test_bonus
        if score:
            evidence = []
            if overlap:
                evidence.append("task/source vocabulary: " + ", ".join(sorted(overlap)[:12]))
            if domain_score:
                evidence.append("domain path signals: " + ", ".join(sorted(
                    part for part in PurePosixPath(name).parts
                    if any(part.lower() in DOMAIN_RULES[d]["paths"] for d in domains)
                )))
            if test_bonus:
                evidence.append("test/spec file")
            candidates.append({"path": name, "score": score, "evidence": evidence,
                               "is_test": bool(test_bonus), "size": len(body)})

    candidates.sort(key=lambda item: (-item["score"], item["path"]))
    max_score = candidates[0]["score"] if candidates else 0
    strong = [item for item in candidates if item["score"] >= max(4, max_score * 0.45)]
    return {
        "task_id": metadata["task_id"],
        "phase": metadata["phase"],
        "domains": domains,
        "ranked_targets": candidates[:limit],
        "strong_targets": strong[:limit],
        "confidence": "high" if len(strong) >= 1 and max_score >= 8 else
                      "medium" if max_score >= 4 else "low",
        "max_score": max_score,
        "requires_context_review": max_score < 4 or not domains,
    }


def build_roadmap_context(task: str, roadmap_text: str, execution_state=None, memory_state=None, work_log_text: str = "") -> dict:
    """Resolve task metadata against DW or external Markdown phase roadmaps."""
    metadata = extract_task_metadata(task)
    phase = metadata["phase"]
    official = {}
    work_items = {}
    lines = roadmap_text.splitlines()

    for line in lines:
        match = PHASE_HEADING_RE.match(line.strip())
        if match:
            official[int(match.group("number"))] = match.group("name").strip()

    # Preserve DW's structured WORK BREAKDOWN section when it exists. External
    # roadmaps often use Markdown "Tahap N" sections instead, so parse bullets
    # from each phase section without requiring DW-specific marker headings.
    if "WORK BREAKDOWN PER FASE" in roadmap_text:
        try:
            section = roadmap_text.split("WORK BREAKDOWN PER FASE", 1)[1].split(
                "ATURAN DEPENDENCY DAN ANTI-DEVIASI", 1
            )[0]
            current = None
            for line in section.splitlines():
                match = PHASE_HEADING_RE.match(line.strip())
                if match:
                    current = int(match.group("number"))
                    work_items.setdefault(current, [])
                elif current is not None and line.lstrip().startswith("- "):
                    item = line.lstrip()[2:].strip()
                    if item and not item.lower().startswith("tujuan:"):
                        work_items[current].append(item)
        except IndexError:
            pass
    else:
        current = None
        current_level = None
        for line in lines:
            stripped = line.strip()
            match = PHASE_HEADING_RE.match(stripped)
            if match:
                current = int(match.group("number"))
                markdown = (match.group("markdown") or "").strip()
                current_level = len(markdown) if markdown else 0
                work_items.setdefault(current, [])
                continue

            heading = MARKDOWN_HEADING_RE.match(stripped)
            if current is not None and heading:
                level = len(heading.group("level"))
                if current_level == 0 or level <= current_level:
                    current = None
                    current_level = None
                continue

            if current is not None and stripped.startswith("- "):
                item = stripped[2:].strip()
                if item and not item.lower().startswith("tujuan:"):
                    work_items[current].append(item)

    state = execution_state if isinstance(execution_state, dict) else {}
    memory = memory_state if isinstance(memory_state, dict) else {}
    records = memory.get("records", []) if isinstance(memory.get("records", []), list) else []
    blocked = memory.get("blocked_task_ids", []) if isinstance(memory.get("blocked_task_ids", []), list) else []
    completed = []
    for record in records:
        if isinstance(record, dict) and str(record.get("status", "")).lower() == "merged":
            completed.extend(re.findall(r"\\[DW_TASK_ID=([a-zA-Z0-9_.-]+)\\]", str(record.get("task", ""))))
    worklog_context = ""
    if isinstance(work_log_text, str) and work_log_text.strip():
        # Only include the compact, explicitly maintained execution summary;
        # never feed the full historical work log to the small local model.
        marker = "## DW ROADMAP EXECUTION CONTEXT"
        if marker in work_log_text:
            worklog_context = work_log_text.split(marker, 1)[1].split("\n## ", 1)[0].strip()[:1800]
    return {
        "phase": phase,
        "official_phase_name": official.get(phase, "unknown") if phase is not None else "unknown",
        "phase_work_items": work_items.get(phase, []) if phase is not None else [],
        "accepted_phases": state.get("accepted_phases", []) if isinstance(state.get("accepted_phases", []), list) else [],
        "authorized_phases": state.get("authorized_phases", []) if isinstance(state.get("authorized_phases", []), list) else [],
        "dispatch_mode": state.get("dispatch_mode", "sequential_acceptance"),
        "implementation_queue": state.get("implementation_queue", []) if isinstance(state.get("implementation_queue", []), list) else [],
        "merged_task_ids": sorted(set(completed)),
        "blocked_task_ids": sorted(set(x for x in blocked if isinstance(x, str))),
        "worklog_context": worklog_context,
        "roadmap_available": bool(official and work_items),
    }


def render_context_report(result: dict) -> str:
    lines = [
        "DW CONTEXT RETRIEVAL REPORT",
        f"Task ID: {result.get('task_id') or 'not specified'}",
        f"Roadmap phase: {result.get('phase') if result.get('phase') is not None else 'not specified'}",
        "Detected domains: " + (", ".join(result.get("domains", [])) or "none"),
        "Task actions: " + (", ".join(result.get("task_intent", {}).get("actions", [])) or "unspecified"),
        "Expected behavior: " + ("; ".join(result.get("task_intent", {}).get("expected_behaviors", [])) or "not explicit"),
        "Task ambiguity: " + ("; ".join(result.get("task_intent", {}).get("ambiguity", [])) or "none detected"),
        "Official phase: " + result.get("roadmap", {}).get("official_phase_name", "unknown"),
        "Phase work items: " + "; ".join(result.get("roadmap", {}).get("phase_work_items", [])[:8]),
        "Accepted phases: " + str(result.get("roadmap", {}).get("accepted_phases", [])),
        "Authorized phases: " + str(result.get("roadmap", {}).get("authorized_phases", [])),
        "Dispatch mode: " + str(result.get("roadmap", {}).get("dispatch_mode", "sequential_acceptance")),
        "Implementation queue: " + str(result.get("roadmap", {}).get("implementation_queue", [])),
        "Work Log execution context: " + str(result.get("roadmap", {}).get("worklog_context", "")),
        "Merged task IDs: " + str(result.get("roadmap", {}).get("merged_task_ids", [])),
        "Blocked task IDs: " + str(result.get("roadmap", {}).get("blocked_task_ids", [])),
        f"Confidence: {result.get('confidence', 'low')} (score={result.get('max_score', 0)})",
        "Top repository targets:",
    ]
    for item in result.get("ranked_targets", [])[:10]:
        lines.append(f"- {item['path']} | score={item['score']} | evidence: {'; '.join(item['evidence'])}")
    if result.get("requires_context_review"):
        lines.append("CONTEXT REVIEW REQUIRED: task-to-repository relevance is too weak; do not guess a coding target.")
    return "\n".join(lines)
