#!/usr/bin/env bash
set -Eeuo pipefail

REPO="denzumaru9/dw"
D1_DATABASE_ID="19ca4701-b985-45b0-81da-f2870e9a88c4"
GATEWAY_URL="https://dw-memory-worker.denzumaru.workers.dev"
INSTALLATION_ID="dw-owner"
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || {
  echo "Jalankan script dari dalam repository DW." >&2
  exit 1
}
cd "$ROOT"

command -v python3 >/dev/null || { echo "Python 3 tidak ditemukan." >&2; exit 1; }
command -v gh >/dev/null || { echo "GitHub CLI (gh) tidak ditemukan." >&2; exit 1; }
gh auth status >/dev/null
ACTIVE_REPO="$(gh repo view --json nameWithOwner --jq .nameWithOwner)"
[[ "$ACTIVE_REPO" == "$REPO" ]] || {
  echo "Repository aktif harus $REPO (terdeteksi: $ACTIVE_REPO)." >&2
  exit 1
}

if command -v cf >/dev/null 2>&1; then
  CF=(cf)
elif [[ -x "$ROOT/services/dw-memory-gateway/node_modules/.bin/cf" ]]; then
  CF=("$ROOT/services/dw-memory-gateway/node_modules/.bin/cf")
else
  echo "Cloudflare CLI 'cf' belum tersedia. Install dependensi services/dw-memory-gateway terlebih dahulu." >&2
  exit 1
fi

# Read-only preflight: refuse to rotate anything unless the exact DW owner row exists.
OWNER_ROW="$("${CF[@]}" d1 raw "$D1_DATABASE_ID" --sql \
  "SELECT 'DW_OWNER_RECORD_PRESENT' AS marker FROM dw_installations WHERE installation_id='dw-owner' AND owner_id='dw-owner' LIMIT 1;")"
grep -q "DW_OWNER_RECORD_PRESENT" <<<"$OWNER_ROW" || {
  echo "Record dw-owner tidak ditemukan pada database DW. Tidak ada perubahan dilakukan." >&2
  exit 1
}

mkdir -p "$ROOT/.dw/enrollments"
SETUP_DIR="$(mktemp -d "$ROOT/.dw/enrollments/owner-setup.XXXXXX")"
cleanup_on_failure() {
  code=$?
  if [[ $code -ne 0 ]]; then
    echo "Setup belum selesai. Berkas pemulihan privat tersimpan di: $SETUP_DIR" >&2
    echo "Jangan commit atau bagikan folder tersebut. Jalankan ulang script setelah penyebab kegagalan diperbaiki." >&2
  fi
}
trap cleanup_on_failure EXIT

python3 services/dw-memory-gateway/scripts/create_installation.py \
  --owner-id dw-owner \
  --installation-id dw-owner \
  --replace-existing \
  --output-dir "$SETUP_DIR" >/dev/null

TOKEN_FILE="$SETUP_DIR/dw-owner.token"
SQL_FILE="$SETUP_DIR/dw-owner.sql"
[[ -s "$TOKEN_FILE" && -s "$SQL_FILE" ]] || {
  echo "Berkas enrollment tidak lengkap." >&2
  exit 1
}

TOKEN_HASH="$(python3 - "$SQL_FILE" <<'PY'
import re, sys
sql = open(sys.argv[1], encoding="utf-8").read()
match = re.search(r"token_sha256 = '([0-9a-f]{64})'", sql)
if not match:
    raise SystemExit("Hash token tidak valid.")
print(match.group(1))
PY
)"

# Configure the runner first. Until D1 is updated, the current Android owner token remains valid.
gh secret set DW_TERMINAL_GATEWAY_URL --repo "$REPO" --body "$GATEWAY_URL"
gh secret set DW_TERMINAL_INSTALLATION_ID --repo "$REPO" --body "$INSTALLATION_ID"
OWNER_TOKEN="$(cat "$TOKEN_FILE")"
printf '%s' "$OWNER_TOKEN" | gh secret set DW_TERMINAL_INSTALLATION_TOKEN --repo "$REPO"

# Apply only the existing owner-token hash update; no tables or other installations are changed.
"${CF[@]}" d1 raw "$D1_DATABASE_ID" --sql "$(cat "$SQL_FILE")" >/dev/null
VERIFY="$("${CF[@]}" d1 raw "$D1_DATABASE_ID" --sql \
  "SELECT 'DW_OWNER_TOKEN_ROTATION_OK' AS marker FROM dw_installations WHERE installation_id='dw-owner' AND owner_id='dw-owner' AND token_sha256='$TOKEN_HASH' AND status='active' AND revoked_at IS NULL LIMIT 1;")"
grep -q "DW_OWNER_TOKEN_ROTATION_OK" <<<"$VERIFY" || {
  echo "Verifikasi hash owner gagal. GitHub Secrets belum diubah." >&2
  exit 1
}

rm -f "$TOKEN_FILE" "$SETUP_DIR/dw-owner.env" "$SQL_FILE"
rmdir "$SETUP_DIR" 2>/dev/null || true
trap - EXIT

printf '\nSetup DW Terminal berhasil. Salin token berikut ke kolom Owner Token di APK:\n\n'
printf '%s\n' "$OWNER_TOKEN"
printf '\nToken tidak disimpan sebagai file lokal. APK akan menyimpannya aman setelah login berhasil.\n'
unset OWNER_TOKEN
