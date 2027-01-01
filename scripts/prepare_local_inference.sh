#!/usr/bin/env bash
# Shared local-only DW inference bootstrap for Codespaces and GitHub Actions.
# Installs Ollama only when absent, downloads one Apache-2.0 model, and runs
# the isolated acceptance harness when requested. No cloud models or fallback.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL="${DW_LOCAL_MODEL:-qwen2.5-coder:1.5b-instruct-q5_0}"
ENDPOINT="${DW_LOCAL_MODEL_URL:-http://127.0.0.1:11434/v1/chat/completions}"
OLLAMA_HOST_VALUE="${OLLAMA_HOST:-127.0.0.1:11434}"
OLLAMA_MODELS_VALUE="${DW_OLLAMA_MODELS:-${OLLAMA_MODELS:-$HOME/.ollama/models}}"
OLLAMA_RUNTIME_DIR="${DW_OLLAMA_RUNTIME_DIR:-$HOME/.local/share/dw/ollama-runtime}"
BOOTSTRAP_STARTED="$(date +%s)"

log_timing() {
  local phase="$1" started="$2" ended
  ended="$(date +%s)"
  printf 'DW_TIMING phase=%s duration_seconds=%s\n' "$phase" "$((ended - started))"
}

fail() {
  printf 'BLOCKED: %s\n' "$*" >&2
  exit 2
}

[[ "$(uname -s)" == "Linux" ]] || fail "This bootstrap currently supports Linux runtime hosts only."
[[ "$(uname -m)" == "x86_64" ]] || fail "This bootstrap currently supports x86_64 runtime hosts only."
command -v curl >/dev/null 2>&1 || fail "curl is required."
command -v python3 >/dev/null 2>&1 || fail "python3 is required."
[[ "$OLLAMA_HOST_VALUE" == "127.0.0.1:11434" ]] || fail "Ollama must bind only to 127.0.0.1:11434."
[[ "$ENDPOINT" == "http://127.0.0.1:11434/v1/chat/completions" ]] || fail "The local model endpoint must use the approved loopback URL."
mkdir -p "$OLLAMA_MODELS_VALUE" "$OLLAMA_RUNTIME_DIR"
export OLLAMA_MODELS="$OLLAMA_MODELS_VALUE"
# Prefer the cached, repository-scoped runtime before checking system paths.
if [[ -x "$OLLAMA_RUNTIME_DIR/bin/ollama" ]]; then
  PATH="$OLLAMA_RUNTIME_DIR/bin:$PATH"
  export PATH
fi

# Reserve headroom for the runtime, model weights, and temporary downloads.
available_kb="$(df -Pk "$HOME" | awk 'NR==2 {print $4}')"
[[ "$available_kb" =~ ^[0-9]+$ ]] || fail "Could not determine free disk space."
(( available_kb >= 4194304 )) || fail "At least 4 GiB of free disk space is required; nothing was downloaded."

if [[ -r /proc/meminfo ]]; then
  memory_kb="$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)"
  [[ "$memory_kb" =~ ^[0-9]+$ ]] || fail "Could not determine available memory."
  (( memory_kb >= 3145728 )) || fail "At least 3 GiB of available RAM is required; nothing was downloaded."
else
  fail "Cannot verify available RAM safely in this environment."
fi

# The Terminal Brain imports the encrypted knowledge layer at startup. Keep the
# runtime host aligned with the repository's declared Python dependencies.
python_dependencies_started="$(date +%s)"
if ! python3 -c "import cryptography" >/dev/null 2>&1; then
  printf '%s\n' "Installing declared DW Python runtime dependencies..."
  python3 -m pip install --disable-pip-version-check -r "$ROOT/requirements.txt" \
    || fail "Could not install the declared DW Python runtime dependencies."
fi
python3 -c "import cryptography" >/dev/null 2>&1 \
  || fail "The required cryptography runtime dependency is unavailable."
log_timing "python_runtime_dependencies" "$python_dependencies_started"

runtime_started="$(date +%s)"
if ! command -v ollama >/dev/null 2>&1; then
  printf '%s\n' "Installing the official Ollama Linux runtime into the cacheable workspace..."
  archive="$(mktemp)"
  trap 'rm -f "$archive"' EXIT
  curl --fail --silent --show-error --location \
    https://ollama.com/download/ollama-linux-amd64.tar.zst -o "$archive" \
    || fail "Could not retrieve the official Ollama Linux runtime."
  command -v zstd >/dev/null 2>&1 \
    || fail "zstd is required to unpack the Ollama runtime archive."
  zstd -d "$archive" -c | tar -xf - -C "$OLLAMA_RUNTIME_DIR" \
    || fail "Ollama runtime extraction failed."
  rm -f "$archive"
  trap - EXIT
  [[ -x "$OLLAMA_RUNTIME_DIR/bin/ollama" ]] \
    || fail "Official Ollama archive did not contain the expected executable."
  PATH="$OLLAMA_RUNTIME_DIR/bin:$PATH"
  export PATH
fi

command -v ollama >/dev/null 2>&1 || fail "Ollama executable is still unavailable after installation."
log_timing "runtime_install_or_check" "$runtime_started"

if [[ "${DW_OLLAMA_RESTART:-false}" == "true" ]] && command -v systemctl >/dev/null 2>&1 && systemctl is-active --quiet ollama; then
  sudo systemctl stop ollama
fi

ollama_started="$(date +%s)"
if ! curl --noproxy '*' --fail --silent http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  printf '%s\n' "Starting Ollama on loopback only..."
  OLLAMA_HOST="$OLLAMA_HOST_VALUE" OLLAMA_MODELS="$OLLAMA_MODELS_VALUE" nohup ollama serve \
    >"$HOME/ollama-dw-local.log" 2>&1 </dev/null &
  server_pid=$!
  ready=0
  for _ in $(seq 1 60); do
    if curl --noproxy '*' --fail --silent http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
      ready=1
      break
    fi
    if ! kill -0 "$server_pid" 2>/dev/null; then
      break
    fi
    sleep 1
  done
  (( ready == 1 )) || fail "Ollama did not become ready. See ~/ollama-dw-local.log."
fi

log_timing "ollama_ready" "$ollama_started"
model_started="$(date +%s)"
printf 'Ensuring local model is available: %s\n' "$MODEL"
if ! OLLAMA_HOST="$OLLAMA_HOST_VALUE" ollama list | awk -v model="$MODEL" 'NR > 1 && $1 == model {found=1} END {exit !found}'; then
  OLLAMA_HOST="$OLLAMA_HOST_VALUE" ollama pull "$MODEL" \
    || fail "Model download failed. No cloud fallback was attempted."
fi

log_timing "model_available_or_pull" "$model_started"

cd "$ROOT"
export DW_LOCAL_MODEL_URL="$ENDPOINT"
export DW_LOCAL_MODEL="$MODEL"
export DW_LOCAL_TIMEOUT_SECONDS="${DW_LOCAL_TIMEOUT_SECONDS:-180}"
export DW_MAX_OUTPUT_TOKENS="${DW_MAX_OUTPUT_TOKENS:-700}"
export OLLAMA_HOST="$OLLAMA_HOST_VALUE"
export OLLAMA_MODELS="$OLLAMA_MODELS_VALUE"

if [[ "${DW_LOCAL_SKIP_ACCEPTANCE:-false}" == "true" ]]; then
  printf 'Local DW inference runtime ready: backend=loopback_only model=%s\n' "$MODEL"
  log_timing "bootstrap_total" "$BOOTSTRAP_STARTED"
else
  printf '%s\n' "Running the DW local acceptance harness (one real inference request)..."
  python3 scripts/dw_local_acceptance.py
  log_timing "bootstrap_total" "$BOOTSTRAP_STARTED"
fi
