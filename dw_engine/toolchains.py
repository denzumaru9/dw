"""Read-only project/toolchain discovery; suggested commands are never executed here."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

@dataclass(frozen=True)
class Toolchain:
    ecosystem: str
    manifests: tuple[str, ...]
    suggested_checks: tuple[tuple[str, ...], ...]

DETECTORS = {
    "python": (("pyproject.toml", "pytest.ini", "setup.cfg", "requirements.txt"), (("python", "-m", "compileall", "-q", "."), ("python", "-m", "unittest", "discover", "-s", "tests"))),
    "javascript-typescript": (("package.json", "tsconfig.json"), (("npm", "test"),)),
    "rust": (("Cargo.toml",), (("cargo", "test"), ("cargo", "clippy", "--", "-D", "warnings"))),
    "go": (("go.mod",), (("go", "test", "./..."), ("go", "vet", "./..."))),
    "java-gradle": (("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"), (("./gradlew", "test"),)),
    "java-maven": (("pom.xml",), (("mvn", "test"),)),
    "android-gradle": (("gradlew",), (("./gradlew", "test"),)),
    "cpp-cmake": (("CMakeLists.txt",), (("cmake", "-S", ".", "-B", "build"), ("cmake", "--build", "build"))),
    "cpp-make": (("Makefile", "makefile"), (("make", "-n"),)),
}

_SOURCE_SUFFIXES = {
    ".py": "python", ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "typescript", ".tsx": "typescript", ".cpp": "cpp", ".cc": "cpp",
    ".cxx": "cpp", ".hpp": "cpp", ".h": "cpp", ".html": "html",
    ".htm": "html", ".css": "css", ".scss": "css", ".java": "java",
    ".kt": "kotlin", ".go": "go", ".rs": "rust",
}

def detect_toolchains(root: Path) -> list[Toolchain]:
    root = root.resolve(strict=True)
    found: list[Toolchain] = []
    for ecosystem, (manifests, checks) in DETECTORS.items():
        present = tuple(name for name in manifests if (root / name).is_file() and not (root / name).is_symlink())
        if present:
            found.append(Toolchain(ecosystem, present, checks))
    discovered: dict[str, list[str]] = {}
    ignored = {".git", "node_modules", ".venv", "venv", "dist", "build", "__pycache__"}
    for current, directories, filenames in __import__("os").walk(root, followlinks=False):
        directories[:] = [name for name in directories if name not in ignored and not (Path(current) / name).is_symlink()]
        for filename in filenames:
            path = Path(current) / filename
            if path.is_symlink():
                continue
            ecosystem = _SOURCE_SUFFIXES.get(path.suffix.lower())
            if ecosystem:
                discovered.setdefault(ecosystem, []).append(path.relative_to(root).as_posix())
    covered = set()
    if any(item.ecosystem == "python" for item in found):
        covered.add("python")
    if any(item.ecosystem == "javascript-typescript" for item in found):
        covered.update({"javascript", "typescript"})
    if any(item.ecosystem in {"java-gradle", "java-maven", "android-gradle"} for item in found):
        covered.update({"java", "kotlin"})
    if any(item.ecosystem.startswith("cpp-") for item in found):
        covered.add("cpp")
    for ecosystem in ("python", "javascript", "typescript", "java", "kotlin", "go", "rust"):
        paths = sorted(discovered.get(ecosystem, []))[:100]
        if paths and ecosystem not in covered:
            found.append(Toolchain(ecosystem, tuple(paths), (("python", "-m", "dw_engine.language_validation", "--root", ".", *paths),)))
    if "cpp" in discovered and "cpp" not in covered:
        paths = sorted(discovered["cpp"])[:100]
        found.append(Toolchain("cpp", tuple(paths), (("python", "-m", "dw_engine.language_validation", "--root", ".", *paths),)))
    if "html" in discovered or "css" in discovered:
        paths = sorted(discovered.get("html", []) + discovered.get("css", []))[:100]
        found.append(Toolchain("web-markup", tuple(paths), (("python", "-m", "dw_engine.language_validation", "--root", ".", *paths),)))
    return found

def toolchains_as_dict(root: Path):
    return [asdict(item) for item in detect_toolchains(root)]
