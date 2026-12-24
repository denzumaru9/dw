"""Deterministic, dependency-aware syntax validators for supported source languages.

Validators are intentionally syntax/structure checks; they do not claim semantic
correctness. External compilers are invoked without a shell and with bounded time.
"""
from __future__ import annotations

import argparse
import ast
import json
import shutil
import tempfile
import xml.etree.ElementTree as ET
import subprocess
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path

@dataclass
class ValidationResult:
    path: str
    language: str
    status: str
    validator: str
    message: str = ""

_VOID_HTML = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

class _StrictHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.errors: list[str] = []
    def handle_starttag(self, tag, attrs):
        if tag not in _VOID_HTML:
            self.stack.append(tag)
    def handle_startendtag(self, tag, attrs):
        return
    def handle_endtag(self, tag):
        if tag in _VOID_HTML:
            self.errors.append(f"void element </{tag}> must not have an end tag")
        elif not self.stack:
            self.errors.append(f"unexpected closing tag </{tag}>")
        elif self.stack[-1] != tag:
            self.errors.append(f"closing tag </{tag}> does not match <{self.stack[-1]}>")
        else:
            self.stack.pop()

def _balanced_css(source: str) -> str | None:
    stack: list[str] = []
    quote = ""
    escaped = False
    comment = False
    i = 0
    while i < len(source):
        char = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if comment:
            if char == "*" and nxt == "/":
                comment = False
                i += 2
                continue
        elif quote:
            if escaped:
                escaped = False
            elif char == "\\\\":
                escaped = True
            elif char == quote:
                quote = ""
        elif char == "/" and nxt == "*":
            comment = True
            i += 2
            continue
        elif char in {"'", '"'}:
            quote = char
        elif char == "{":
            stack.append(char)
        elif char == "}":
            if not stack:
                return "unexpected closing brace"
            stack.pop()
        i += 1
    if comment:
        return "unterminated CSS comment"
    if quote:
        return "unterminated CSS string"
    if stack:
        return "unclosed CSS block"
    return None

def validate_source(path: Path, *, root: Path | None = None, timeout: int = 20) -> ValidationResult:
    path = Path(path)
    root = Path(root or path.parent).resolve()
    try:
        resolved = path.resolve(strict=True)
        if root not in resolved.parents or path.is_symlink() or not resolved.is_file():
            return ValidationResult(str(path), "unknown", "BLOCKED", "path-policy", "source must be a regular file inside root")
        source = resolved.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return ValidationResult(str(path), "unknown", "FAIL", "source-read", str(exc)[:300])
    suffix = resolved.suffix.lower()
    try:
        if suffix == ".py":
            ast.parse(source, filename=str(path))
            return ValidationResult(str(path), "python", "PASS", "python-ast")
        if suffix in {".js", ".mjs", ".cjs"}:
            node = shutil.which("node")
            if not node:
                return ValidationResult(str(path), "javascript", "UNAVAILABLE", "node --check", "Node.js is not installed")
            proc = subprocess.run([node, "--check", str(resolved)], cwd=root, capture_output=True, text=True, timeout=timeout, check=False)
            return ValidationResult(str(path), "javascript", "PASS" if proc.returncode == 0 else "FAIL", "node --check", (proc.stderr or proc.stdout)[-2000:])
        if suffix in {".ts", ".tsx", ".jsx"}:
            tsc = shutil.which("tsc")
            if not tsc:
                return ValidationResult(str(path), "typescript", "UNAVAILABLE", "tsc --noEmit", "TypeScript compiler is not installed")
            proc = subprocess.run([tsc, "--allowJs", "--checkJs", "false", "--jsx", "preserve", "--target", "ES2020", "--lib", "ES2020,DOM", "--skipLibCheck", "--noEmit", "--pretty", "false", str(resolved)], cwd=root, capture_output=True, text=True, timeout=timeout, check=False)
            return ValidationResult(str(path), "typescript", "PASS" if proc.returncode == 0 else "FAIL", "tsc --noEmit", (proc.stdout + proc.stderr)[-2000:])
        if suffix in {".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx", ".h"}:
            compiler = shutil.which("g++") or shutil.which("clang++")
            if not compiler:
                return ValidationResult(str(path), "cpp", "UNAVAILABLE", "C++ -fsyntax-only", "g++/clang++ is not installed")
            proc = subprocess.run([compiler, "-std=c++17", "-x", "c++", "-fsyntax-only", str(resolved)], cwd=root, capture_output=True, text=True, timeout=timeout, check=False)
            return ValidationResult(str(path), "cpp", "PASS" if proc.returncode == 0 else "FAIL", Path(compiler).name, (proc.stderr or proc.stdout)[-2000:])
        if suffix in {".html", ".htm"}:
            parser = _StrictHTMLParser()
            parser.feed(source)
            parser.close()
            if parser.stack:
                parser.errors.append("unclosed tags: " + ", ".join(parser.stack[-8:]))
            return ValidationResult(str(path), "html", "FAIL" if parser.errors else "PASS", "html.parser", "; ".join(parser.errors[:8]))
        if suffix in {".css", ".scss"}:
            error = _balanced_css(source)
            return ValidationResult(str(path), "css", "FAIL" if error else "PASS", "css-structure", error or "")
        if suffix == ".json":
            json.loads(source)
            return ValidationResult(str(path), "json", "PASS", "json-parser")
        if suffix in {".xml", ".xhtml", ".svg"}:
            ET.fromstring(source)
            return ValidationResult(str(path), "xml", "PASS", "xml-parser")
        if suffix == ".go":
            gofmt = shutil.which("gofmt")
            if not gofmt:
                return ValidationResult(str(path), "go", "UNAVAILABLE", "gofmt", "Go formatter is not installed")
            proc = subprocess.run([gofmt, "-d", str(resolved)], cwd=root, capture_output=True, text=True, timeout=timeout, check=False)
            # gofmt may return a non-zero status for a formatting diff on some
            # distributions; parser diagnostics are emitted on stderr.
            failed = proc.returncode != 0 and bool(proc.stderr.strip())
            return ValidationResult(str(path), "go", "FAIL" if failed else "PASS", "gofmt-parse", (proc.stderr or proc.stdout)[-2000:])
        if suffix == ".rs":
            rustfmt = shutil.which("rustfmt")
            if not rustfmt:
                return ValidationResult(str(path), "rust", "UNAVAILABLE", "rustfmt", "Rust formatter is not installed")
            proc = subprocess.run([rustfmt, "--emit", "stdout", str(resolved)], cwd=root, capture_output=True, text=True, timeout=timeout, check=False)
            return ValidationResult(str(path), "rust", "PASS" if proc.returncode == 0 else "FAIL", "rustfmt-parse", (proc.stderr or proc.stdout)[-2000:])
        if suffix == ".java":
            javac = shutil.which("javac")
            if not javac:
                return ValidationResult(str(path), "java", "UNAVAILABLE", "javac", "Java compiler is not installed")
            with tempfile.TemporaryDirectory(prefix="dw-javac-") as output:
                proc = subprocess.run([javac, "-proc:none", "-d", output, str(resolved)], cwd=root, capture_output=True, text=True, timeout=timeout, check=False)
            return ValidationResult(str(path), "java", "PASS" if proc.returncode == 0 else "FAIL", "javac", (proc.stderr or proc.stdout)[-2000:])
        if suffix == ".kt":
            kotlinc = shutil.which("kotlinc")
            if not kotlinc:
                return ValidationResult(str(path), "kotlin", "UNAVAILABLE", "kotlinc", "Kotlin compiler is not installed")
            with tempfile.TemporaryDirectory(prefix="dw-kotlinc-") as output:
                proc = subprocess.run([kotlinc, str(resolved), "-d", str(Path(output) / "out.jar")], cwd=root, capture_output=True, text=True, timeout=timeout, check=False)
            return ValidationResult(str(path), "kotlin", "PASS" if proc.returncode == 0 else "FAIL", "kotlinc", (proc.stderr or proc.stdout)[-2000:])
        return ValidationResult(str(path), "unknown", "UNSUPPORTED", "none", "no deterministic validator registered")
    except (SyntaxError, json.JSONDecodeError, ET.ParseError, subprocess.TimeoutExpired, OSError) as exc:
        return ValidationResult(str(path), {".py":"python",".ts":"typescript",".tsx":"typescript",".js":"javascript",".mjs":"javascript",".cjs":"javascript",".cpp":"cpp",".cc":"cpp",".cxx":"cpp",".html":"html",".htm":"html",".css":"css",".json":"json",".xml":"xml",".xhtml":"xml",".go":"go",".rs":"rust",".java":"java",".kt":"kotlin"}.get(suffix,"unknown"), "FAIL", "syntax-validator", str(exc)[:2000])

def validate_paths(root: Path, paths: list[str]) -> list[dict]:
    root = Path(root).resolve(strict=True)
    results = []
    for relative in paths:
        candidate = root / relative
        results.append(asdict(validate_source(candidate, root=root)))
    return results

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("paths", nargs="+")
    args = parser.parse_args()
    results = validate_paths(args.root, args.paths)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 1 if any(item["status"] in {"FAIL", "BLOCKED"} for item in results) else 0

if __name__ == "__main__":
    raise SystemExit(main())
