#!/usr/bin/env bash
# Local-only GGUF acceptance using a pinned llama.cpp CPU runtime.
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ARCHIVE="${1:-$ROOT/dw-qwen15b-gguf.zip}"
MODEL_FILE="qwen2.5-coder-1.5b-instruct-q4_k_m.gguf"
MODEL_ALIAS="qwen2.5-coder-1.5b-instruct-q4_k_m"
MODEL_HOME="$HOME/.local/share/dw/models"
MODEL_PATH="$MODEL_HOME/$MODEL_FILE"
VERSION="b13683"
SHA256="1281913e3e54566a8bb2f2bea9303f9554cabe8139c88d84626abd00757f29c3"
URL="https://github.com/ggml-org/llama.cpp/releases/download/$VERSION/llama-$VERSION-bin-ubuntu-x64.tar.gz"
RUNTIME="$HOME/.local/share/dw/llama-$VERSION"
STATE="$HOME/.dw-llama-local"
HOST=127.0.0.1
PORT=11436
BASE="http://$HOST:$PORT"
SERVER_PID=""
SUCCESS=0
fail(){ printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
cleanup(){ if [[ "$SUCCESS" != 1 && -n "$SERVER_PID" ]] && kill -0 "$SERVER_PID" 2>/dev/null; then kill "$SERVER_PID" 2>/dev/null || true; wait "$SERVER_PID" 2>/dev/null || true; rm -f "$STATE/server.pid"; fi; }
trap cleanup EXIT INT TERM
[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || fail "Linux x86_64 is required."
for cmd in curl python3 tar sha256sum ldd; do command -v "$cmd" >/dev/null 2>&1 || fail "$cmd is required."; done
[[ -r "$ARCHIVE" ]] || fail "Supply the downloaded dw-qwen15b-gguf.zip artifact (or extracted directory) as argument 1."
mem="$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)"
disk="$(df -Pk "$HOME" | awk 'NR==2 {print $4}')"
[[ "$mem" =~ ^[0-9]+$ && "$disk" =~ ^[0-9]+$ ]] || fail "Cannot verify memory/disk."
(( mem >= 3145728 )) || fail "At least 3 GiB available RAM is required."
(( disk >= 4194304 )) || fail "At least 4 GiB free disk is required."
curl --noproxy '*' --fail --silent "$BASE/health" >/dev/null 2>&1 && fail "Port $PORT already serves a model; refusing to attach."
mkdir -p "$MODEL_HOME" "$STATE" "$(dirname "$RUNTIME")"
chmod 700 "$MODEL_HOME" "$STATE"

# Selectively extract the expected model; never unpack arbitrary ZIP paths.
python3 - "$ARCHIVE" "$MODEL_PATH" <<'PY'
import hashlib, json, shutil, sys, zipfile
from pathlib import Path
src, dst = Path(sys.argv[1]), Path(sys.argv[2])
name = "qwen2.5-coder-1.5b-instruct-q4_k_m.gguf"
lo, hi = 1_000_000_000, 1_250_000_000
def verify(path, manifest):
    rec = manifest.get("model", {}).get(name, {})
    expected = rec.get("sha256")
    if not isinstance(expected, str) or len(expected) != 64:
        raise SystemExit("Missing model SHA-256 in provenance manifest.")
    if not lo <= path.stat().st_size <= hi:
        raise SystemExit("Unexpected GGUF file size.")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""): h.update(block)
    if h.hexdigest() != expected: raise SystemExit("Model SHA-256 mismatch.")
if src.is_file() and zipfile.is_zipfile(src):
    with zipfile.ZipFile(src) as z:
        models = [n for n in z.namelist() if Path(n).name == name]
        manifests = [n for n in z.namelist() if Path(n).name == "DW_MODEL_PROVENANCE.json"]
        if len(models) != 1 or len(manifests) != 1: raise SystemExit("Artifact must contain exactly one model and provenance manifest.")
        manifest = json.loads(z.read(manifests[0]))
        info = z.getinfo(models[0])
        if not lo <= info.file_size <= hi: raise SystemExit("Unexpected GGUF file size.")
        with z.open(info) as r, dst.open("wb") as w: shutil.copyfileobj(r, w, 1024*1024)
        try: verify(dst, manifest)
        except Exception: dst.unlink(missing_ok=True); raise
        (dst.parent/"DW_MODEL_PROVENANCE.json").write_text(json.dumps(manifest, indent=2)+"\n")
        for wanted, target in [("LICENSE", "LICENSE"), ("README.md", "MODEL_README.md")]:
            hits=[n for n in z.namelist() if Path(n).name == wanted]
            if len(hits)==1: (dst.parent/target).write_bytes(z.read(hits[0]))
elif src.is_dir():
    models=list(src.rglob(name)); manifests=list(src.rglob("DW_MODEL_PROVENANCE.json"))
    if len(models)!=1 or len(manifests)!=1: raise SystemExit("Directory must contain one model and one provenance manifest.")
    manifest=json.loads(manifests[0].read_text())
    if not lo <= models[0].stat().st_size <= hi: raise SystemExit("Unexpected GGUF file size.")
    shutil.copyfile(models[0], dst)
    try: verify(dst, manifest)
    except Exception: dst.unlink(missing_ok=True); raise
    shutil.copyfile(manifests[0], dst.parent/"DW_MODEL_PROVENANCE.json")
else: raise SystemExit("Input must be an artifact ZIP or extracted artifact directory.")
print(f"Verified {name}; SHA-256 matches the upstream provenance manifest.")
PY

existing_bin="$(find "$RUNTIME" -type f -name llama-server -perm -u+x -print -quit 2>/dev/null || true)"
if [[ -z "$existing_bin" ]]; then
  tmp="$(mktemp)"; dir="$(mktemp -d "$HOME/.dw-llama-runtime.XXXXXX")"
  curl --fail --silent --show-error --location "$URL" -o "$tmp" || fail "Official llama.cpp release download failed."
  printf '%s  %s\n' "$SHA256" "$tmp" | sha256sum --check --status || fail "llama.cpp release checksum mismatch."
  tar -xzf "$tmp" -C "$dir" || fail "Could not extract llama.cpp runtime."
  bin="$(find "$dir" -type f -name llama-server -print -quit)"
  [[ -n "$bin" ]] || fail "llama-server is missing from the pinned release."
  mkdir -p "$RUNTIME"; cp -a "$dir/." "$RUNTIME/"; rm -rf "$dir" "$tmp"
fi
BIN="$(find "$RUNTIME" -type f -name llama-server -perm -u+x -print -quit)"
[[ -n "$BIN" && -x "$BIN" ]] || fail "llama-server executable unavailable."
LIB_DIRS="$(find "$RUNTIME" -type d -name lib -print | paste -sd: -)"
export LD_LIBRARY_PATH="$(dirname "$BIN")${LIB_DIRS:+:$LIB_DIRS}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
ldd "$BIN" 2>/dev/null | grep -q 'not found' && fail "llama-server has unresolved shared libraries."

nohup "$BIN" --model "$MODEL_PATH" --alias "$MODEL_ALIAS" --host "$HOST" --port "$PORT" --ctx-size 8192 --threads 2 --threads-batch 2 --parallel 1 --batch-size 128 --ubatch-size 64 >"$STATE/server.log" 2>&1 </dev/null &
SERVER_PID=$!
printf '%s\n' "$SERVER_PID" > "$STATE/server.pid"
chmod 600 "$STATE/server.pid" "$STATE/server.log"
ready=0
for _ in $(seq 1 120); do
  if curl --noproxy '*' --fail --silent "$BASE/health" >/dev/null 2>&1; then ready=1; break; fi
  kill -0 "$SERVER_PID" 2>/dev/null || break
  sleep 1
done
(( ready == 1 )) || fail "llama-server did not become healthy; inspect $STATE/server.log."

cd "$ROOT"
export DW_LOCAL_MODEL_URL="$BASE/v1/chat/completions"
export DW_LOCAL_MODEL="$MODEL_ALIAS"
export DW_LOCAL_TIMEOUT_SECONDS=180
export DW_MAX_OUTPUT_TOKENS=700
python3 scripts/dw_local_acceptance.py >"$STATE/acceptance.log" 2>&1 &
accept_pid=$!
while kill -0 "$accept_pid" 2>/dev/null; do
  state="$(ps -o stat= -p "$accept_pid" 2>/dev/null || true)"
  [[ -n "$state" ]] || break
  [[ "$state" == Z* ]] && break
  available="$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)"
  if [[ ! "$available" =~ ^[0-9]+$ ]] || (( available < 786432 )); then
    kill "$accept_pid" 2>/dev/null || true; wait "$accept_pid" 2>/dev/null || true
    fail "Available RAM fell below 768 MiB; aborting acceptance."
  fi
  sleep 1
done
set +e
wait "$accept_pid"; result=$?
set -e
cat "$STATE/acceptance.log"
(( result == 0 )) || fail "DW acceptance did not PASS."
SUCCESS=1
printf 'PASS: local llama.cpp inference active at %s (PID %s). Stop only this process with: kill %s\n' "$BASE" "$SERVER_PID" "$SERVER_PID"
