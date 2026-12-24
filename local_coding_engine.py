#!/usr/bin/env python3
"""Offline-first deterministic repository intelligence and acceptance tooling.

This module never contacts a remote service. Local model inference is handled by
llm_provider.py and must be explicitly configured to a loopback endpoint.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

from dw_engine.architecture_analysis import analyze_python_architecture
from dw_engine.sql_migration_review import review_migration_directory

SOURCE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".kt", ".java", ".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx", ".h", ".html", ".htm", ".xml", ".css", ".scss", ".go", ".rs"}
IGNORED_PARTS = {".git", "node_modules", ".next", "build", "dist", ".venv", "__pycache__"}
DEFAULT_VALIDATORS = {
    "python_compile": [sys.executable, "-m", "compileall", "-q", "."],
    "python_tests": [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
}
TOOL_CANDIDATES = {
    "ruff": ["ruff", "--version"],
    "pyright": ["pyright", "--version"],
    "typescript": ["pnpm", "exec", "tsc", "--version"],
    "java_compiler": ["javac", "-version"],
    "kotlin_compiler": ["kotlinc", "-version"],
    "c_compiler": ["clang", "--version"],
    "cpp_compiler": ["g++", "--version"],
    "gradle": ["gradle", "--version"],
    "pytest": [sys.executable, "-m", "pytest", "--version"],
    "python_language_server": ["pylsp", "--version"],
    "typescript_language_server": ["typescript-language-server", "--version"],
}

@dataclass
class Finding:
    severity: str
    code: str
    path: str
    message: str
    line: int | None = None

@dataclass
class Validation:
    name: str
    command: list[str]
    status: str
    exit_code: int | None
    output: str

def _ignored(path: Path) -> bool:
    return any(part in IGNORED_PARTS for part in path.parts)

def _source_paths(root: Path, suffixes: set[str]):
    for current, directories, filenames in os.walk(root, followlinks=False):
        directories[:] = sorted(
            name for name in directories
            if name not in IGNORED_PARTS and not (Path(current) / name).is_symlink()
        )
        for filename in sorted(filenames):
            path = Path(current) / filename
            if path.is_symlink() or path.suffix.lower() not in suffixes:
                continue
            yield path

def repository_index(root: Path) -> dict:
    files, languages, python_symbols = [], {}, []
    for path in _source_paths(root, SOURCE_SUFFIXES):
        rel = path.relative_to(root).as_posix()
        files.append(rel)
        languages[path.suffix.lower()] = languages.get(path.suffix.lower(), 0) + 1
        if path.suffix.lower() == ".py":
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
            except (OSError, UnicodeDecodeError, SyntaxError) as exc:
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    python_symbols.append({"path": rel, "name": node.name, "kind": type(node).__name__, "line": node.lineno})
    return {"file_count": len(files), "files": files, "languages": languages, "python_symbols": python_symbols}

def analyze_python(root: Path, paths: Iterable[str] | None = None) -> list[Finding]:
    selected = set(paths) if paths is not None else None
    findings = []
    for path in _source_paths(root, {".py"}):
        rel = path.relative_to(root).as_posix()
        if selected is not None and rel not in selected:
            continue
        if path.is_symlink():
            findings.append(Finding("BLOCKER", "SYMLINK_SOURCE", rel, "Source file is a symlink; refusing to inspect it."))
            continue
        try:
            source = path.read_text(encoding="utf-8")
            ast.parse(source, filename=rel)
        except SyntaxError as exc:
            findings.append(Finding("HIGH", "PYTHON_SYNTAX", rel, exc.msg, exc.lineno))
        except (OSError, UnicodeDecodeError) as exc:
            findings.append(Finding("HIGH", "SOURCE_READ", rel, str(exc)[:300]))
    return findings

def discover_tools() -> dict:
    available = {}
    for name, command in TOOL_CANDIDATES.items():
        executable = command[0]
        if executable != sys.executable and shutil.which(executable) is None:
            available[name] = {"available": False, "version": None}
            continue
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=15, check=False)
            available[name] = {"available": result.returncode == 0, "version": (result.stdout or result.stderr).strip()[:240]}
        except (OSError, subprocess.TimeoutExpired) as exc:
            available[name] = {"available": False, "version": str(exc)[:240]}
    return available

def _bounded_validator_output(stdout: str, stderr: str, limit: int = 24000) -> str:
    """Bound validator logs while retaining failure headings, tracebacks, and summaries."""
    combined = "\n".join(part.strip() for part in (stdout or "", stderr or "") if part and part.strip())
    if len(combined) <= limit:
        return combined
    if limit < 512:
        return combined[:limit]

    lines = combined.splitlines()
    marker = re.compile(
        r"(?i)(?:^\s*(?:FAIL|ERROR):|^\s*FAILED\b|^\s*Ran \d+ tests?\b|"
        r"Traceback \(most recent call last\)|\b(?:AssertionError|Exception|Error):|"
        r"short test summary info|\bE\s{2,})"
    )
    important = set()
    for index, line in enumerate(lines):
        if marker.search(line):
            important.update(range(index, min(len(lines), index + 6)))

    excerpts = []
    last_end = -1
    for index in sorted(important):
        if index <= last_end:
            continue
        end = index
        while end + 1 in important:
            end += 1
        excerpts.append("\n".join(lines[index:end + 1]))
        last_end = end

    budget = limit - 256
    head_budget = min(len(combined), limit // 5)
    tail_budget = min(len(combined), limit // 5)
    head = combined[:head_budget]
    tail = combined[-tail_budget:]
    diagnostic_budget = max(0, budget - len(head) - len(tail))
    diagnostics = "\n...\n".join(excerpts)
    if len(diagnostics) > diagnostic_budget:
        diagnostics = diagnostics[:diagnostic_budget]
    parts = [head, "\n... [validator diagnostics] ...\n", diagnostics,
             "\n... [validator output truncated] ...\n", tail]
    rendered = "".join(parts)
    return rendered[:limit]


def run_validators(root: Path, commands: dict[str, list[str]] | None = None, timeout: int = 300) -> list[Validation]:
    results = []
    for name, command in (commands or DEFAULT_VALIDATORS).items():
        try:
            proc = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=timeout, check=False)
            output = _bounded_validator_output(proc.stdout, proc.stderr)
            results.append(Validation(name, command, "PASS" if proc.returncode == 0 else "FAIL", proc.returncode, output))
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            stderr = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
            output = _bounded_validator_output(stdout, stderr)
            results.append(Validation(name, command, "TIMEOUT", None, output))
        except OSError as exc:
            results.append(Validation(name, command, "UNAVAILABLE", None, str(exc)[:1000]))
    return results

def acceptance_gate(index: dict, findings: list[Finding], validations: list[Validation]) -> dict:
    blockers = [f for f in findings if f.severity in {"BLOCKER", "HIGH"}]
    failed = [v for v in validations if v.status != "PASS"]
    passed = bool(validations) and not blockers and not failed and index["file_count"] >= 0
    return {
        "verdict": "PASS" if passed else "BLOCKED",
        "criteria": [
            {"criterion": "Repository source inventory completed", "status": "PASS", "evidence": f"{index['file_count']} source files indexed."},
            {"criterion": "Python AST syntax analysis", "status": "PASS" if not blockers else "FAIL", "evidence": f"{len(findings)} findings; {len(blockers)} blocking."},
            {"criterion": "Configured deterministic validators", "status": ("PASS" if validations and not failed else "FAIL" if failed else "NOT_RUN"), "evidence": "; ".join(f"{v.name}={v.status}" for v in validations) or "No validators were executed."},
        ],
        "blocking_findings": [asdict(f) for f in blockers],
        "failed_validations": [asdict(v) for v in failed],
        "note": "A PASS here proves only these deterministic checks; it is not proof of product-level functional acceptance.",
    }

def build_report(root: Path, run_validation: bool = False) -> dict:
    index = repository_index(root)
    findings = analyze_python(root)
    tools = discover_tools()
    validations = run_validators(root) if run_validation else []
    architecture = analyze_python_architecture(root)
    postgres_migrations = root / "services" / "dw-memory-service" / "migrations"
    postgres_migration_review = review_migration_directory(postgres_migrations) if postgres_migrations.is_dir() else None
    return {
        "schema": 1,
        "mode": "offline_deterministic",
        "repository": str(root),
        "index": index,
        "available_tools": tools,
        "findings": [asdict(item) for item in findings],
        "architecture": architecture,
        "postgres_migration_review": postgres_migration_review,
        "validations": [asdict(item) for item in validations],
        "acceptance": acceptance_gate(index, findings, validations),
        "external_network_used": False,
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--validate", action="store_true", help="Run Python compile and unittest validators.")
    parser.add_argument("--output", type=Path, help="Write JSON report to this path.")
    args = parser.parse_args()
    root = args.root.resolve()
    report = build_report(root, args.validate)
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if report["acceptance"]["verdict"] == "PASS" else 2

if __name__ == "__main__":
    raise SystemExit(main())
