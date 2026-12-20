"""Read-only project/toolchain discovery; suggested commands are never executed here."""
from __future__ import annotations
from dataclasses import asdict,dataclass
from pathlib import Path
from .paths import confined_path
@dataclass(frozen=True)
class Toolchain:
    ecosystem:str
    manifests:tuple[str,...]
    suggested_checks:tuple[tuple[str,...],...]
DETECTORS={
 "python":(("pyproject.toml","pytest.ini","setup.cfg","requirements.txt"),(("python","-m","compileall","-q","."),("python","-m","unittest","discover","-s","tests"))),
 "node":(("package.json",),(("npm","test"),)),
 "rust":(("Cargo.toml",),(("cargo","test"),("cargo","clippy","--","-D","warnings"))),
 "go":(("go.mod",),(("go","test","./..."),("go","vet","./..."))),
 "java-gradle":(("build.gradle","build.gradle.kts","settings.gradle","settings.gradle.kts"),(("./gradlew","test"),)),
 "java-maven":(("pom.xml",),(("mvn","test"),)),
 "android-gradle":(("gradlew",),(("./gradlew","test"),)),
}
def detect_toolchains(root:Path)->list[Toolchain]:
    root=root.resolve(strict=True); found=[]
    for ecosystem,(manifests,checks) in DETECTORS.items():
        present=tuple(name for name in manifests if (root/name).is_file() and not (root/name).is_symlink())
        if present: found.append(Toolchain(ecosystem,present,checks))
    return found
def toolchains_as_dict(root:Path): return [asdict(x) for x in detect_toolchains(root)]
