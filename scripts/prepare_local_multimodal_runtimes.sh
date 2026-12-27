#!/usr/bin/env bash
set -euo pipefail
ROOT="${DW_MULTIMODAL_ROOT:-$HOME/.local/share/dw/multimodal}"
SRC="$ROOT/src"
BIN="$ROOT/bin"
JOBS="${DW_BUILD_JOBS:-2}"
mkdir -p "$SRC" "$BIN"
for tool in git cmake c++ make; do
  command -v "$tool" >/dev/null 2>&1 || { echo "Missing build prerequisite: $tool" >&2; exit 2; }
done
build_repo() {
  local name="$1" url="$2" tag="$3" target="$4"
  local dir="$SRC/$name"
  if [[ ! -d "$dir/.git" ]]; then
    git clone --depth 1 --branch "$tag" "$url" "$dir"
  else
    git -C "$dir" describe --tags --exact-match 2>/dev/null | grep -Fx "$tag" >/dev/null || {
      echo "$dir is not checked out at pinned tag $tag; refusing to alter it." >&2; exit 3;
    }
  fi
  cmake -S "$dir" -B "$dir/build" -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON -DLLAMA_BUILD_TESTS=OFF -DWHISPER_BUILD_TESTS=OFF
  cmake --build "$dir/build" --config Release --target "$target" -j "$JOBS"
}
build_repo "whisper.cpp" "https://github.com/ggml-org/whisper.cpp.git" "v1.9.6" "whisper-cli"
build_repo "llama.cpp" "https://github.com/ggml-org/llama.cpp.git" "v1.2.0" "llama-server"
WHISPER_BIN="$SRC/whisper.cpp/build/bin/whisper-cli"
LLAMA_BIN="$SRC/llama.cpp/build/bin/llama-server"
[[ -x "$WHISPER_BIN" ]] || { echo "whisper-cli build output missing" >&2; exit 4; }
[[ -x "$LLAMA_BIN" ]] || { echo "llama-server build output missing" >&2; exit 4; }
install -m 0755 "$WHISPER_BIN" "$BIN/whisper-cli"
install -m 0755 "$LLAMA_BIN" "$BIN/llama-server"
cat <<EOF
Local runtime binaries built successfully:
  $BIN/whisper-cli
  $BIN/llama-server
No model files were downloaded.
Add to PATH: export PATH="$BIN:$PATH"
Set DW_WHISPER_MODEL_PATH="/absolute/private/path/ggml-base.bin"
Set DW_WHISPER_LANGUAGE="id"
Supply local SmolVLM GGUF and matching mmproj yourself; see docs/MULTIMODAL_LOCAL_RUNTIME.md.
EOF
