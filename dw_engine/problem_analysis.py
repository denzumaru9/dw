"""Deterministic analysis for structured requirements and explicit text relations.

Structured analysis validates caller-supplied relations. Text analysis extracts
only a small allowlist of explicit English/Indonesian relation phrases; unknown
or ambiguous statements remain unparsed rather than being semantically guessed.
No language model or network is used.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import re

from .contracts import Task
from .planning import PlanningError, plan_tasks


@dataclass(frozen=True)
class ProblemRequirement:
    id: str
    title: str
    description: str = ""
    depends_on: tuple[str, ...] = ()
    acceptance: tuple[str, ...] = ()
    conflicts_with: tuple[str, ...] = ()
    risk: str = "normal"


@dataclass(frozen=True)
class ProblemConflict:
    left: str
    right: str
    reason: str


@dataclass(frozen=True)
class PlanningDecision:
    requirement_id: str
    reason: str


@dataclass(frozen=True)
class ProblemAnalysis:
    tasks: tuple[Task, ...]
    ordered_task_ids: tuple[str, ...]
    conflicts: tuple[ProblemConflict, ...]
    decisions: tuple[PlanningDecision, ...]

    @property
    def ready(self) -> bool:
        """True only when no explicitly declared requirement conflict exists."""
        return not self.conflicts


def analyze_problem(requirements: list[ProblemRequirement] | tuple[ProblemRequirement, ...],
                    *, completed: set[str] | None = None) -> ProblemAnalysis:
    """Validate structured requirements and produce an explainable task order.

    Conflict detection is deliberately limited to relationships explicitly
    declared by the caller. It does not claim semantic contradiction detection
    over arbitrary natural-language descriptions.
    """
    if not isinstance(requirements, (list, tuple)):
        raise ValueError("Requirements must be a list or tuple.")
    items = tuple(requirements)
    if any(not isinstance(item, ProblemRequirement) for item in items):
        raise ValueError("Every requirement must be a ProblemRequirement.")
    if any(not isinstance(item.id, str) or not item.id.strip()
           or not isinstance(item.title, str) or not item.title.strip()
           for item in items):
        raise ValueError("Every requirement needs a non-empty string ID and title.")
    by_id = {item.id: item for item in items}
    if len(by_id) != len(items):
        raise ValueError("Requirement identifiers must be unique.")

    conflicts: set[tuple[str, str]] = set()
    for item in items:
        if item.id in item.conflicts_with:
            raise ValueError(f"Requirement {item.id} cannot conflict with itself.")
        unknown = set(item.conflicts_with) - set(by_id)
        if unknown:
            raise ValueError(
                f"Unknown conflict targets for {item.id}: {sorted(unknown)}"
            )
        for other in item.conflicts_with:
            conflicts.add(tuple(sorted((item.id, other))))

    tasks = tuple(
        Task(
            id=item.id,
            title=item.title,
            description=item.description,
            depends_on=item.depends_on,
            acceptance=item.acceptance,
            risk=item.risk,
        )
        for item in items
    )
    order = tuple(task.id for task in plan_tasks(tasks, completed=completed))

    conflict_records = tuple(
        ProblemConflict(
            left=left,
            right=right,
            reason=f"{left} and {right} are explicitly declared incompatible.",
        )
        for left, right in sorted(conflicts)
    )

    decisions = []
    for task_id in order:
        task = by_id[task_id]
        prerequisites = sorted(set(task.depends_on) - set(completed or ()))
        if prerequisites:
            reason = "Scheduled after declared prerequisites: " + ", ".join(prerequisites) + "."
        else:
            reason = "No declared prerequisites; deterministic ID ordering applies."
        decisions.append(PlanningDecision(task_id, reason))

    return ProblemAnalysis(
        tasks=tasks,
        ordered_task_ids=order,
        conflicts=conflict_records,
        decisions=tuple(decisions),
    )


@dataclass(frozen=True)
class TextProblemAnalysis:
    """Result of conservative relation extraction from explicit natural-language statements."""
    analysis: ProblemAnalysis
    parsed_statements: tuple[str, ...]
    unparsed_statements: tuple[str, ...]
    extracted_relations: tuple[tuple[str, str, str], ...]


def analyze_problem_text(
    requirements: list[ProblemRequirement] | tuple[ProblemRequirement, ...],
    statements: list[str] | tuple[str, ...],
) -> TextProblemAnalysis:
    """Extract only explicitly phrased task relations, then run the native planner.

    Supported forms are deliberately narrow and bilingual (English/Indonesian).
    Unknown task names, implicit semantics, and statements with zero or multiple
    recognized relations are preserved as unparsed instead of guessed.
    """
    if not isinstance(requirements, (list, tuple)):
        raise ValueError("Requirements must be a list or tuple.")
    items = tuple(requirements)
    if any(not isinstance(item, ProblemRequirement) for item in items):
        raise ValueError("Every requirement must be a ProblemRequirement.")
    if any(not isinstance(item.id, str) or not item.id.strip()
           or not isinstance(item.title, str) or not item.title.strip()
           for item in items):
        raise ValueError("Every requirement needs a non-empty string ID and title.")
    by_id = {item.id: item for item in items}
    if len(by_id) != len(items):
        raise ValueError("Requirement identifiers must be unique.")
    if not isinstance(statements, (list, tuple)) or len(statements) > 200 or any(
        not isinstance(value, str) or not value.strip() or len(value) > 2000
        for value in statements
    ):
        raise ValueError("Statements must contain at most 200 non-empty strings of at most 2000 characters.")

    extracted: set[tuple[str, str, str]] = set()
    parsed: list[str] = []
    unparsed: list[str] = []
    dependency_verbs = (
        r"depends\s+on|requires|must\s+follow|bergantung\s+pada|"
        r"membutuhkan|harus\s+(?:dilakukan\s+)?setelah"
    )
    before_verbs = (
        r"must\s+(?:happen\s+|be\s+done\s+)?before|precedes|"
        r"harus\s+(?:dilakukan\s+)?sebelum"
    )
    conflict_verbs = (
        r"conflicts\s+with|is\s+incompatible\s+with|cannot\s+coexist\s+with|"
        r"bertentangan\s+dengan|tidak\s+(?:bisa|dapat)\s+bersamaan\s+dengan"
    )

    # Match stable IDs and human-readable titles without substring collisions.
    aliases = {}
    for item in items:
        labels = {item.id, item.title}
        expanded = set()
        for label in labels:
            normalized = re.sub(r"[_-]+", " ", label.strip())
            expanded.add(normalized)
            words = normalized.split()
            if len(words) == 1:
                word = words[0]
                if word.endswith("e") and len(word) > 3:
                    expanded.add(word[:-1] + "ation")
                    expanded.add(word[:-1] + "ion")
                expanded.add(word + "ment")
                if word.endswith("y") and len(word) > 3:
                    expanded.add(word[:-1] + "ies")
        aliases[item.id] = tuple(sorted(expanded, key=len, reverse=True))

    def label_pattern(task_id: str) -> str:
        alternatives = []
        for label in aliases[task_id]:
            alternatives.append(r"[\s_-]+".join(re.escape(part) for part in label.split()))
        return rf"(?<![\w])(?:{'|'.join(alternatives)})(?![\w])"

    for statement in statements:
        found: set[tuple[str, str, str]] = set()
        for left in by_id:
            for right in by_id:
                if left == right:
                    continue
                lpat = label_pattern(left)
                rpat = label_pattern(right)
                patterns = (
                    (rf"{lpat}\s+(?:{dependency_verbs})\s+{rpat}", ("depends", left, right)),
                    (rf"{lpat}\s+(?:{before_verbs})\s+{rpat}", ("depends", right, left)),
                    (rf"{lpat}\s+(?:{conflict_verbs})\s+{rpat}", ("conflicts", left, right)),
                    (rf"{lpat}\s+(?:may|can|should)?\s*(?:only\s+)?(?:start|begin|proceed|run)\s+only\s+once\s+(?:the\s+)?{rpat}\s+(?:has\s+)?(?:finished|completed|passed|is\s+green)", ("depends", left, right)),
                    (rf"{rpat}\s+is\s+(?:a\s+)?prerequisite\s+for\s+{lpat}", ("depends", left, right)),
                    (rf"{lpat}\s+is\s+blocked\s+pending\s+{rpat}", ("depends", left, right)),
                    (rf"(?:do\s+not|don't|jangan)\s+(?:begin|start|mulai)\s+{lpat}\s+until\s+(?:the\s+)?{rpat}\b", ("depends", left, right)),
                    (rf"{lpat}\s+is\s+conditional\s+on\s+(?:(?:a|the)\s+)?(?:recorded\s+|formal\s+|written\s+)?{rpat}", ("depends", left, right)),
                    (rf"{rpat}\s+comes\s+first[;,]\s*{lpat}\s+follows\s+(?:it|that)", ("depends", left, right)),
                    (rf"{lpat}\s+(?:must|has\s+to|needs\s+to)\s+wait\s+for\s+{rpat}", ("depends", left, right)),
                    (rf"{lpat}\s+is\s+gated\s+on\s+{rpat}", ("depends", left, right)),
                    (rf"{lpat}\s+cannot\s+(?:be\s+)?(?:started|launched|released)\s+before\s+{rpat}", ("depends", left, right)),
                    (rf"{lpat}\s+(?:can|may)\s+(?:start|begin)\s+after\s+{rpat}\s+(?:is\s+)?(?:finished|complete|completed)", ("depends", left, right)),
                    (rf"once\s+{rpat}\s+(?:is\s+)?(?:frozen|finalized|approved|complete)[,;:]?\s*{lpat}\s+(?:can|may)\s+(?:start|begin|proceed)", ("depends", left, right)),
                    (rf"{lpat}\s+tidak\s+(?:dapat|bisa)\s+berjalan\s+bersama\s+{rpat}", ("conflicts", left, right)),

                    (rf"{lpat}\s+(?:deployment|mode|operation)\s+excludes\s+(?:the\s+)?{rpat}", ("conflicts", left, right)),
                    (rf"{lpat}\s+(?:excludes|tidak\s+termasuk)\s+(?:the\s+)?{rpat}", ("conflicts", left, right)),
                )
                for pattern, relation in patterns:
                    if re.search(pattern, statement, re.IGNORECASE):
                        found.add(relation)
        if len(found) == 1:
            parsed.append(statement)
            extracted.update(found)
        else:
            unparsed.append(statement)

    dependencies: dict[str, set[str]] = {key: set(item.depends_on) for key, item in by_id.items()}
    conflicts: dict[str, set[str]] = {key: set(item.conflicts_with) for key, item in by_id.items()}
    for kind, left, right in extracted:
        if kind == "depends":
            dependencies[left].add(right)
        else:
            conflicts[left].add(right)
            conflicts[right].add(left)

    enriched = tuple(
        replace(
            item,
            depends_on=tuple(sorted(dependencies[item.id])),
            conflicts_with=tuple(sorted(conflicts[item.id])),
        )
        for item in items
    )
    analysis = analyze_problem(enriched)
    return TextProblemAnalysis(
        analysis=analysis,
        parsed_statements=tuple(parsed),
        unparsed_statements=tuple(unparsed),
        extracted_relations=tuple(sorted(extracted)),
    )
