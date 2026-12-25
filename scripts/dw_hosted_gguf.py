#!/usr/bin/env python3
"""Publish or retrieve the pinned DW GGUF from a private Hugging Face model repo.

The upstream source is public Qwen Apache-2.0. The destination repo is created
as PRIVATE and remains private. Tokens are read only from HF_TOKEN and never
printed or written to disk.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

MODEL_CONFIGS = {
    "0.5b": {
        "repo": "Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF",
        "file": "qwen2.5-coder-0.5b-instruct-q2_k.gguf",
        "min_size": 380_000_000,
        "max_size": 450_000_000,
        "license": "Apache-2.0",
    },
    "1.5b": {
        "repo": "Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF",
        "file": "qwen2.5-coder-1.5b-instruct-q4_k_m.gguf",
        "min_size": 1_000_000_000,
        "max_size": 1_250_000_000,
        "license": "Apache-2.0",
    },
    "1.5b-instruct": {
        "repo": "Qwen/Qwen2.5-1.5B-Instruct-GGUF",
        "file": "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "min_size": 1_050_000_000,
        "max_size": 1_200_000_000,
        "license": "Apache-2.0",
    },
    "3b": {
        "repo": "Qwen/Qwen2.5-Coder-3B-Instruct-GGUF",
        "file": "qwen2.5-coder-3b-instruct-q4_k_m.gguf",
        "min_size": 1_900_000_000,
        "max_size": 2_250_000_000,
        "expected_size_bytes": 2_104_932_800,
        "sha256": "724fb256bec1ff062b2f65e4569e871ad2e95ab2a3989723d1769c54294730b7",
        "source_revision": "f74adce6aa16316c625447af059dbebe4983757c",
        "license": "qwen-research",
    },
}


def get_model_config(variant: str | None = None) -> dict:
    selected = (variant or os.environ.get("DW_MODEL_VARIANT", "0.5b")).strip().lower()
    if selected not in MODEL_CONFIGS:
        raise RuntimeError(f"Unsupported DW model variant: {selected}")
    return {"variant": selected, **MODEL_CONFIGS[selected]}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verify(path: Path, manifest: dict, config: dict | None = None) -> dict:
    config = config or get_model_config(manifest.get("model_variant"))
    filename = config["file"]
    entry = manifest.get("model", {}).get(filename)
    if not isinstance(entry, dict):
        raise RuntimeError("Provenance manifest does not identify the expected GGUF.")
    if manifest.get("model_variant") != config["variant"]:
        raise RuntimeError("Model variant does not match the selected benchmark.")
    size = path.stat().st_size
    if not config["min_size"] <= size <= config["max_size"]:
        raise RuntimeError(f"Unexpected GGUF size: {size} bytes.")
    actual = digest(path)
    if size != entry.get("size_bytes") or actual != entry.get("sha256"):
        raise RuntimeError("GGUF size or SHA-256 does not match the stored provenance manifest.")
    return {"file": filename, "size_bytes": size, "sha256": actual}


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in {"publish", "fetch"}:
        raise SystemExit("Usage: dw_hosted_gguf.py publish|fetch WORK_DIR")
    action, work_dir = sys.argv[1], Path(sys.argv[2]).resolve()
    config = get_model_config()
    model_repo, model_file = config["repo"], config["file"]
    token = os.environ.get("HF_TOKEN", "").strip()
    destination = os.environ.get("DW_HF_MODEL_REPO_ID", "").strip()
    if not token:
        raise SystemExit("HF_TOKEN secret is missing.")
    if not destination or "/" not in destination or destination.startswith("/") or destination.endswith("/"):
        raise SystemExit("DW_HF_MODEL_REPO_ID must be a namespace/repository ID.")
    work_dir.mkdir(parents=True, exist_ok=True)

    from huggingface_hub import HfApi, hf_hub_download

    api = HfApi(token=token)
    model_path = work_dir / model_file
    manifest_path = work_dir / "DW_MODEL_PROVENANCE.json"

    def require_private_repo() -> None:
        info = api.repo_info(repo_id=destination, repo_type="model")
        if getattr(info, "private", None) is not True:
            raise RuntimeError("Refusing to use a public Hugging Face model repository; private visibility is required.")

    if action == "publish":
        # Pin the upstream snapshot to one immutable Hub commit before download.
        upstream = HfApi().model_info(model_repo)
        revision = upstream.sha
        for filename in (model_file, "LICENSE", "README.md"):
            downloaded = Path(hf_hub_download(
                repo_id=model_repo,
                filename=filename,
                revision=revision,
                local_dir=work_dir / "upstream",
            ))
            if filename == model_file:
                model_path.write_bytes(downloaded.read_bytes())
            elif filename == "LICENSE":
                (work_dir / "LICENSE").write_bytes(downloaded.read_bytes())
            else:
                (work_dir / "MODEL_README.md").write_bytes(downloaded.read_bytes())

        size = model_path.stat().st_size
        if not config["min_size"] <= size <= config["max_size"]:
            raise RuntimeError(f"Unexpected upstream GGUF size: {size} bytes.")
        manifest = {
            "model_variant": config["variant"],
            "source_repo": model_repo,
            "source_revision": revision,
            "license": config["license"],
            "model": {model_file: {"size_bytes": size, "sha256": digest(model_path)}},
            "destination_repo": destination,
            "visibility": "private",
            "purpose": "DW hosted CPU acceptance; not a public inference endpoint",
        }
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

        # Create a private model repo if needed, then publish the exact model and
        # its license/provenance. No public visibility option is used.
        api.create_repo(repo_id=destination, repo_type="model", private=True, exist_ok=True)
        require_private_repo()
        for local_path, remote_path in (
            (model_path, model_file),
            (work_dir / "LICENSE", "LICENSE"),
            (work_dir / "MODEL_README.md", "README.md"),
            (manifest_path, "DW_MODEL_PROVENANCE.json"),
        ):
            api.upload_file(
                path_or_fileobj=str(local_path),
                path_in_repo=remote_path,
                repo_id=destination,
                repo_type="model",
                token=token,
                commit_message="Publish verified DW GGUF and provenance",
            )

    # Always verify visibility and download the stored copy back from the private repo.
    require_private_repo()
    stored_model = Path(hf_hub_download(
        repo_id=destination, filename=model_file, token=token, local_dir=work_dir / "hosted"
    ))
    stored_manifest = Path(hf_hub_download(
        repo_id=destination, filename="DW_MODEL_PROVENANCE.json",
        token=token, local_dir=work_dir / "hosted"
    ))
    manifest = json.loads(stored_manifest.read_text(encoding="utf-8"))
    verified = verify(stored_model, manifest, config)
    target = work_dir / "verified-model.gguf"
    target.write_bytes(stored_model.read_bytes())
    print(json.dumps({
        "status": "HOSTED_MODEL_VERIFIED",
        "repository": destination,
        "visibility": "private",
        "action": action,
        "model": verified,
        "source_revision": manifest.get("source_revision"),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
