"""Conservative static risk review for PostgreSQL migration SQL."""
from __future__ import annotations
import re
from pathlib import Path

RULES = [
    ("DESTRUCTIVE_DDL", "HIGH", re.compile(r"\b(DROP\s+(TABLE|COLUMN|SCHEMA)|TRUNCATE\s+(TABLE\s+)?)[^;]*", re.I), "Destructive DDL requires an explicit data-loss and recovery review."),
    ("UNBOUNDED_WRITE", "HIGH", re.compile(r'\b(UPDATE\s+[\w.]+\s+SET|DELETE\s+FROM\s+[\w.]+)(?:(?!;).)*;', re.I | re.S), "Review write statement for a WHERE clause and bounded target set."),
    ("NONCONCURRENT_INDEX", "MEDIUM", re.compile(r"\bCREATE\s+(UNIQUE\s+)?INDEX\s+(?!CONCURRENTLY\b)", re.I), "Index creation may take a write-blocking lock; assess CONCURRENTLY and transaction constraints."),
    ("NOT_NULL_WITHOUT_DEFAULT", "HIGH", re.compile(r"\bADD\s+COLUMN\s+[^;]*\bNOT\s+NULL\b(?![^;]*\bDEFAULT\b)", re.I), "Adding a required column without a default may fail or require a staged backfill."),
    ("TABLE_TYPE_REWRITE_REVIEW", "MEDIUM", re.compile(r"\bALTER\s+TABLE\s+[^;]*\bALTER\s+COLUMN\s+[^;]*\bTYPE\b", re.I), "Column type changes can rewrite or lock large tables; inspect version-specific behavior."),
]

def review_postgres_migration(sql: str, *, path: str = "<memory>") -> dict:
    if not isinstance(sql, str): raise TypeError("sql must be a string")
    findings = []
    # Remove comments before matching so examples in comments do not trigger findings.
    cleaned = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    cleaned = re.sub(r"--[^\n]*", " ", cleaned)
    for rule, severity, pattern, message in RULES:
        for match in pattern.finditer(cleaned):
            line = cleaned.count("\n", 0, match.start()) + 1
    ("UNBOUNDED_WRITE", "HIGH", re.compile(r'\b(UPDATE\s+[\w.]+\s+SET|DELETE\s+FROM\s+[\w.]+)(?:(?!;).)*;', re.I | re.S), "Review write statement for a WHERE clause and bounded target set."),
                continue
            findings.append({"rule": rule, "severity": severity, "path": path, "line": line, "message": message})
    return {"schema": 1, "path": path, "finding_count": len(findings), "findings": findings,
            "verdict": "REVIEW_REQUIRED" if findings else "NO_STATIC_FINDINGS",
            "limitations": ["Heuristic static scan; not a SQL parser or proof of safety.",
                            "Dynamic SQL, procedural code, triggers, dependencies, and runtime lock behavior need database-backed review."]}

def review_migration_directory(directory: Path) -> dict:
    root = directory.resolve(strict=True)
    reports = []
    for path in sorted(root.glob("[0-9][0-9][0-9]_*.sql")):
        if path.is_symlink():
            reports.append({"path": path.name, "verdict": "BLOCKED", "findings": [{"rule": "SYMLINK", "severity": "HIGH", "path": path.name, "line": 1, "message": "Refusing to follow migration symlink."}]})
            continue
        reports.append(review_postgres_migration(path.read_text(encoding="utf-8"), path=path.name))
    return {"schema": 1, "migration_count": len(reports), "reports": reports,
            "finding_count": sum(report.get("finding_count", len(report.get("findings", []))) for report in reports)}
