#!/usr/bin/env bash
# Experimental low-memory, local-only Phase 0 smoke test.
# This is separate from the conservative 1.5B / 3 GiB standard bootstrap.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL="qwen2.5-coder:0.5b-instruct-q4_K_M"
HOST="127.0.0.1:11435"
BASE_URL="http://${HOST}"
MODEL_DIR="${HOME}/.ollama-dw-low-memory/models"
LOG_FILE="${HOME}/ollama-dw-low-memory.log"
SERVER_PID=""

fail() {
  printf 'BLOCKED: %s\n' "$*" >&2
  exit 2
}

cleanup() {
  if [[ -n "$SERVER_PID" ]] && kill -0 "$SERVER_PID" 2>/dev/null; then
    kill "$SERVER_PID" 2>/dev/null || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

[[ "$(uname -s)" == "Linux" ]] || fail "Linux is required."
[[ "$(uname -m)" == "x86_64" ]] || fail "x86_64 is required."
command -v curl >/dev/null 2>&1 || fail "curl is required."
command -v python3 >/dev/null 2>&1 || fail "python3 is required."

# Experimental floor: 1.5 GiB available RAM, 2 GiB free disk.
# Runtime monitoring below aborts if available RAM falls below 384 MiB.
disk_kb="$(df -Pk "$HOME" | awk 'NR==2 {print $4}')"
[[ "$disk_kb" =~ ^[0-9]+$ ]] || fail "Could not determine free disk space."
(( disk_kb >= 2097152 )) || fail "At least 2 GiB free disk is required; nothing was installed or downloaded."

memory_kb="$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)"
[[ "$memory_kb" =~ ^[0-9]+$ ]] || fail "Could not determine available RAM."
(( memory_kb >= 1572864 )) || fail "At least 1.5 GiB available RAM is required; nothing was installed or downloaded."

if curl --noproxy '*' --fail --silent "$BASE_URL/api/tags" >/dev/null 2>&1; then
  fail "Port 11435 is already serving Ollama; refusing to attach to an unverified process."
fi

if ! command -v ollama >/dev/null 2>&1; then
  printf '%s\n' "Installing the official Ollama runtime..."
  installer="$(mktemp)"
  trap 'rm -f "$installer"; cleanup' EXIT INT TERM
  curl --fail --silent --show-error --location https://ollama.com/install.sh -o "$installer" \
    || fail "Could not retrieve the official Ollama installer."
  sh "$installer" || fail "Ollama installation failed."
  rm -f "$installer"
  trap cleanup EXIT INT TERM
fi
command -v ollama >/dev/null 2>&1 || fail "Ollama executable is unavailable."

mkdir -p "$MODEL_DIR"
export OLLAMA_HOST="$HOST"
export OLLAMA_MODELS="$MODEL_DIR"
export OLLAMA_CONTEXT_LENGTH=2048
export OLLAMA_NUM_PARALLEL=1
export OLLAMA_MAX_LOADED_MODELS=1
export OLLAMA_KEEP_ALIVE=0
export OLLAMA_NO_CLOUD=1

printf '%s\n' "Starting isolated Ollama server on loopback port 11435..."
nohup ollama serve >"$LOG_FILE" 2>&1 </dev/null &
SERVER_PID=$!

ready=0
for _ in $(seq 1 60); do
  if curl --noproxy '*' --fail --silent "$BASE_URL/api/tags" >/dev/null 2>&1; then
    ready=1
    break
  fi
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    break
  fi
  sleep 1
done
(( ready == 1 )) || fail "Isolated Ollama server did not become ready; inspect $LOG_FILE."

printf 'Pulling the small local smoke-test model: %s\n' "$MODEL"
ollama pull "$MODEL" || fail "Model download failed; no external fallback was attempted."

cd "$ROOT"
export DW_LOCAL_MODEL_URL="$BASE_URL/v1/chat/completions"
export DW_LOCAL_MODEL="$MODEL"
export DW_LOCAL_TIMEOUT_SECONDS=180
export DW_MAX_OUTPUT_TOKENS=64

printf '%s\n' "Running one real DW local inference acceptance request..."
python3 scripts/dw_local_acceptance.py &
acceptance_pid=$!
while kill -0 "$acceptance_pid" 2>/dev/null; do
  process_state="$(ps -o stat= -p "$acceptance_pid" 2>/dev/null || true)"
  [[ -n "$process_state" ]] || break
  [[ "$process_state" == Z* ]] && break
  current_kb="$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)"
  if [[ ! "$current_kb" =~ ^[0-9]+$ ]] || (( current_kb < 393216 )); then
    kill "$acceptance_pid" 2>/dev/null || true
    wait "$acceptance_pid" 2>/dev/null || true
    ollama stop "$MODEL" >/dev/null 2>&1 || true
    fail "Available RAM fell below 384 MiB during acceptance; inference was stopped."
  fi
  sleep 1
done
wait "$acceptance_pid"
