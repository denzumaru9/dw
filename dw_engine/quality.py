"""Deterministic source-quality and security hygiene checks for changed files."""
from __future__ import annotations
import ast,re
from pathlib import Path
from .paths import confined_path,UnsafePath
SECRET_PATTERNS=(re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),re.compile(r"\bAKIA[0-9A-Z]{16}\b"),re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"))
class QualityGateError(ValueError): pass
def _duplicate_definitions(tree: ast.AST, relative: str) -> list[dict]:
    findings = []
    for scope in ast.walk(tree):
        if not isinstance(scope, (ast.Module, ast.ClassDef)):
            continue
        seen = {}
        for node in scope.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if any(
                isinstance(decorator, ast.Name) and decorator.id == "overload"
                for decorator in node.decorator_list
            ):
                continue
            previous = seen.get(node.name)
            if previous is not None:
                scope_name = scope.name if isinstance(scope, ast.ClassDef) else "<module>"
                findings.append({
                    "path": relative,
                    "rule": "duplicate-definition",
                    "severity": "high",
                    "detail": f"{scope_name}.{node.name} is defined more than once (lines {previous} and {node.lineno}).",
                })
            else:
                seen[node.name] = node.lineno
    return findings


def run_quality_gate(root:Path,changed_paths:list[str],*,require_tests_for_source:bool=True)->dict:
    root=root.resolve(strict=True)
    if not changed_paths or len(set(changed_paths))!=len(changed_paths): raise QualityGateError("Changed path evidence must be non-empty and unique.")
    findings=[]; python_sources=[]; source_changed=False; tests_changed=False
    for relative in sorted(changed_paths):
        try: path=confined_path(root,relative,must_exist=True)
        except (UnsafePath, OSError) as exc: findings.append({"path":relative,"rule":"path-confinement","severity":"blocker","detail":str(exc)}); continue
        try: content=path.read_text(encoding="utf-8")
        except (OSError,UnicodeError): findings.append({"path":relative,"rule":"utf8-source","severity":"high","detail":"Changed file is not readable UTF-8 text."}); continue
        if path.suffix.lower()==".py": python_sources.append((relative,content))
        if relative.startswith(("src/","app/","lib/")) or (path.suffix.lower() in {".py",".js",".ts",".tsx",".java",".kt"} and not relative.startswith("tests/")): source_changed=True
        if relative.startswith(("tests/","test/")) or "test" in path.name.lower(): tests_changed=True
        for pattern in SECRET_PATTERNS:
            if pattern.search(content): findings.append({"path":relative,"rule":"credential-material","severity":"blocker","detail":"High-confidence credential/private-key pattern detected."}); break
        if any(line.startswith(("<<<<<<< ","=======",">>>>>>> ")) for line in content.splitlines()): findings.append({"path":relative,"rule":"conflict-marker","severity":"high","detail":"Unresolved merge conflict marker detected."})
    for relative,content in python_sources:
        try: tree=ast.parse(content,filename=relative)
        except SyntaxError as exc: findings.append({"path":relative,"rule":"python-syntax","severity":"high","detail":f"Syntax error at line {exc.lineno}: {exc.msg}"}); continue
        findings.extend(_duplicate_definitions(tree, relative))
        for node in ast.walk(tree):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr in {"run","Popen","call","check_call","check_output"}:
                if any(k.arg=="shell" and isinstance(k.value,ast.Constant) and k.value.value is True for k in node.keywords):
                    findings.append({"path":relative,"rule":"subprocess-shell","severity":"high","detail":f"subprocess.{node.func.attr} enables shell=True at line {node.lineno}."})
    if require_tests_for_source and source_changed and not tests_changed:
        findings.append({"path":"<change-set>","rule":"regression-test-evidence","severity":"medium","detail":"Source implementation changed without a corresponding test path."})
    return {"passed":not findings,"changed_paths":sorted(changed_paths),"findings":findings}
