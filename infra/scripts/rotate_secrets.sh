#!/usr/bin/env bash
set -euo pipefail

# Safe secret generation & rotation helper for CivicPulse Bengaluru.
# Generates high-entropy replacement values WITHOUT printing existing secrets
# and writes them only to stdout or a mode-0600 file if --out is supplied.
#
# Usage:
#   bash infra/scripts/rotate_secrets.sh --target webhook-secret
#   bash infra/scripts/rotate_secrets.sh --target auth-secret
#   bash infra/scripts/rotate_secrets.sh --target all-rotatable --out /secure/path/rotated.env
#
# IMPORTANT:
#   - Never rotate MESSAGING_IDENTITY_KEY in place without migrating citizen digests;
#     changing it disconnects all existing Telegram conversations.
#   - Rotating MFA_ENCRYPTION_KEY requires re-encrypting officers.mfa_secret_encrypted
#     while both old and new keys are available in a maintenance window.

TARGET="${2:-}"
OUT_FILE=""

while [ $# -gt 0 ]; do
  case "$1" in
    --target)
      TARGET="${2:?--target requires one of: webhook-secret, auth-secret, all-rotatable}"
      shift 2
      ;;
    --out)
      OUT_FILE="${2:?--out requires a file path}"
      shift 2
      ;;
    *)
      echo "Usage: rotate_secrets.sh --target <webhook-secret|auth-secret|all-rotatable> [--out <path>]" >&2
      exit 1
      ;;
  esac
done

if [ -z "${TARGET}" ]; then
  echo "Usage: rotate_secrets.sh --target <webhook-secret|auth-secret|all-rotatable> [--out <path>]" >&2
  exit 1
fi

gen_secret() {
  python3 -c "import secrets; print(secrets.token_urlsafe(48))"
}

emit_kv() {
  local line="$1"
  if [ -n "${OUT_FILE}" ]; then
    umask 077
    touch "${OUT_FILE}"
    chmod 600 "${OUT_FILE}"
    printf '%s\n' "${line}" >> "${OUT_FILE}"
  else
    printf '%s\n' "${line}"
  fi
}

case "${TARGET}" in
  webhook-secret)
    emit_kv "TELEGRAM_WEBHOOK_SECRET=$(gen_secret)"
    echo "# Next: update .env, restart api + telegram-worker; worker automatically calls setWebhook with the new secret." >&2
    ;;
  auth-secret)
    emit_kv "AUTH_SECRET=$(gen_secret)"
    echo "# Next: update .env and restart api. Existing signed sessions will require fresh login." >&2
    ;;
  all-rotatable)
    emit_kv "AUTH_SECRET=$(gen_secret)"
    emit_kv "TELEGRAM_WEBHOOK_SECRET=$(gen_secret)"
    echo "# Generated rotatable secrets (AUTH_SECRET, TELEGRAM_WEBHOOK_SECRET)." >&2
    echo "# MESSAGING_IDENTITY_KEY and MFA_ENCRYPTION_KEY are intentionally excluded (require migration window)." >&2
    ;;
  *)
    echo "ERROR: Unsupported target '${TARGET}'. Use webhook-secret, auth-secret, or all-rotatable." >&2
    exit 1
    ;;
esac
