"""Conservative static risk review for PostgreSQL migration SQL."""
from __future__ import annotations
import re
from pathlib import Path

RULES = (
    ("DESTRUCTIVE_DDL", "HIGH", re.compile(r'\b(DROP\s+(TABLE|COLUMN|SCHEMA)|TRUNCATE\s+(TABLE\s+)? )', re.I), "Destructive DDL requires explicit data-loss and recovery review."),
    ("NONCONCURRENT_INDEX", "MEDIUM", re.compile(r'\bCREATE\s+(UNIQUE\s+)?INDEX\s+(?!CONCURRENTLY\b)', re.I), "Index creation may block writes; assess CONCURRENTLY and transaction constraints."),
    ("NOT_NULL_WITHOUT_DEFAULT", "HIGH", re.compile(r'\bADD\s+COLUMN\b[^;]*\bNOT\s+NULL\b', re.I), "Adding a required column may need a staged backfill or safe default."),
    ("TABLE_TYPE_REWRITE_REVIEW", "MEDIUM", re.compile(r'\bALTER\s+TABLE\b[^;]*\bALTER\s+COLUMN\b[^;]*\bTYPE\b', re.I), "Column type changes can rewrite or lock large tables; inspect version-specific behavior."),
)

def review_postgres_migration(sql: str, *, path: str = "<memory>") -> dict:
    if not isinstance(sql, str):
        raise TypeError("sql must be a string")
    cleaned = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    cleaned = re.sub(r"--[^\n]*", " ", cleaned)
    findings = []
    offset = 0
    for statement in cleaned.split(";"):
        for rule, severity, pattern, message in RULES:
            match = pattern.search(statement)
            if not match:
                continue
            if rule == "NOT_NULL_WITHOUT_DEFAULT" and re.search(r'\bDEFAULT\b', statement, re.I):
                continue
            if rule == "DESTRUCTIVE_DDL" and not re.search(r'\b(DROP\s+(TABLE|COLUMN|SCHEMA)|TRUNCATE\s+(TABLE\s+)? )', statement, re.I):
                continue
            findings.append({"rule": rule, "severity": severity, "path": path,
                             "line": cleaned.count("\n", 0, offset + match.start()) + 1,
                             "message": message})
        if re.search(r'\b(UPDATE\s+[\w.]+\s+SET|DELETE\s+FROM\s+[\w.]+)\b', statement, re.I) and not re.search(r'\bWHERE\b', statement, re.I):
            findings.append({"rule": "UNBOUNDED_WRITE", "severity": "HIGH", "path": path,
                             "line": cleaned.count("\n", 0, offset) + 1,
                             "message": "UPDATE/DELETE has no WHERE clause; verify intentional full-table modification."})
        offset += len(statement) + 1
    return {"schema": 1, "path": path, "finding_count": len(findings), "findings": findings,
            "verdict": "REVIEW_REQUIRED" if findings else "NO_STATIC_FINDINGS",
            "limitations": ["Heuristic static scan; not a SQL parser or proof of safety.",
                            "Dynamic SQL, procedural code, triggers, dependencies, and runtime lock behavior require database-backed review."]}

def review_migration_directory(directory: Path) -> dict:
    root = directory.resolve(strict=True)
    reports = []
    for path in sorted(root.glob("[0-9][0-9][0-9]_*.sql")):
        if path.is_symlink():
            reports.append({"path": path.name, "verdict": "BLOCKED", "finding_count": 1,
                            "findings": [{"rule": "SYMLINK", "severity": "HIGH", "path": path.name,
                                          "line": 1, "message": "Refusing to follow migration symlink."}]})
            continue
        reports.append(review_postgres_migration(path.read_text(encoding="utf-8"), path=path.name))
    return {"schema": 1, "migration_count": len(reports), "reports": reports,
            "finding_count": sum(report["finding_count"] for report in reports)}
