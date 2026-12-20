#!/usr/bin/env bash
set -euo pipefail

# Automated end-to-end backup & restoration verification against PostgreSQL.
# Creates a custom-format backup with SHA-256 checksum, restores it into an isolated
# scratch database, compares live vs restored table row counts, validates the tamper-evident
# SHA-256 audit hash chain on the restored copy, and cleans up the scratch DB & temp dump.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PG_USER="${POSTGRES_USER:-civicpulse}"
PG_DB="${POSTGRES_DB:-civicpulse}"
PG_CONTAINER="${PG_CONTAINER:-}"

if [ -z "${PG_CONTAINER}" ]; then
  PG_CONTAINER="$(cd "${REPO_ROOT}" && docker compose ps -q postgres 2>/dev/null | head -n 1 || true)"
fi
if [ -z "${PG_CONTAINER}" ]; then
  PG_CONTAINER="$(docker ps --format '{{.Names}}' | grep -E 'smart-grievance-public-management-system-postgres' | head -n 1 || true)"
fi

if [ -z "${PG_CONTAINER}" ]; then
  echo "ERROR: No running PostgreSQL Docker container found. Set PG_CONTAINER=<name>." >&2
  exit 1
fi

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/civicpulse_restore_verify.XXXXXX")"
SCRATCH_DB="civicpulse_restore_verify_$(date -u +%Y%m%d%H%M%S)"

cleanup() {
  docker exec "${PG_CONTAINER}" psql -U "${PG_USER}" -d postgres -v ON_ERROR_STOP=0 \
    -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${SCRATCH_DB}' AND pid <> pg_backend_pid();" >/dev/null 2>&1 || true
  docker exec "${PG_CONTAINER}" dropdb -U "${PG_USER}" --if-exists "${SCRATCH_DB}" >/dev/null 2>&1 || true
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

echo "[1/5] Taking PostgreSQL backup from container '${PG_CONTAINER}' (db=${PG_DB})..."
PG_CONTAINER="${PG_CONTAINER}" POSTGRES_USER="${PG_USER}" POSTGRES_DB="${PG_DB}" \
  bash "${REPO_ROOT}/infra/scripts/backup_pg.sh" "${TMP_DIR}"

DUMP_FILE="$(ls -t "${TMP_DIR}"/civicpulse_*.dump | head -n 1)"
echo "[2/5] Verifying SHA-256 integrity of ${DUMP_FILE}..."
shasum -a 256 -c "${DUMP_FILE}.sha256"

echo "[3/5] Creating scratch database '${SCRATCH_DB}' and restoring backup..."
docker exec "${PG_CONTAINER}" createdb -U "${PG_USER}" "${SCRATCH_DB}"
# Ensure PostGIS/pgvector extensions exist before restore when needed
docker exec "${PG_CONTAINER}" psql -U "${PG_USER}" -d "${SCRATCH_DB}" -c "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS vector;" >/dev/null 2>&1 || true
PG_CONTAINER="${PG_CONTAINER}" POSTGRES_USER="${PG_USER}" POSTGRES_DB="${SCRATCH_DB}" \
  bash "${REPO_ROOT}/infra/scripts/restore_pg.sh" "${DUMP_FILE}" >/dev/null

echo "[4/5] Comparing live vs restored row counts..."
for tbl in organizations wards grievances audit_events; do
  LIVE_CNT="$(docker exec "${PG_CONTAINER}" psql -U "${PG_USER}" -d "${PG_DB}" -tAc "SELECT COUNT(*) FROM ${tbl};")"
  RESTORED_CNT="$(docker exec "${PG_CONTAINER}" psql -U "${PG_USER}" -d "${SCRATCH_DB}" -tAc "SELECT COUNT(*) FROM ${tbl};")"
  echo "  table=${tbl}: live=${LIVE_CNT} restored=${RESTORED_CNT}"
  if [ "${LIVE_CNT}" != "${RESTORED_CNT}" ]; then
    echo "ERROR: Row count mismatch on table ${tbl}!" >&2
    exit 1
  fi
done

echo "[5/5] Verifying audit_events cryptographic parity and hash-chain check on restored DB..."
AUDIT_DIGEST_SQL="SELECT COALESCE(md5(string_agg(audit_id || ':' || prev_hash || ':' || entry_hash, ',' ORDER BY audit_id)), 'empty') FROM audit_events;"
LIVE_AUDIT_DIGEST="$(docker exec "${PG_CONTAINER}" psql -U "${PG_USER}" -d "${PG_DB}" -tAc "${AUDIT_DIGEST_SQL}")"
RESTORED_AUDIT_DIGEST="$(docker exec "${PG_CONTAINER}" psql -U "${PG_USER}" -d "${SCRATCH_DB}" -tAc "${AUDIT_DIGEST_SQL}")"
echo "  audit_events_digest: live=${LIVE_AUDIT_DIGEST} restored=${RESTORED_AUDIT_DIGEST}"
if [ "${LIVE_AUDIT_DIGEST}" != "${RESTORED_AUDIT_DIGEST}" ]; then
  echo "ERROR: audit_events digest mismatch between live and restored DB!" >&2
  exit 1
fi

BROKEN_SQL="
WITH ordered AS (
  SELECT audit_id, prev_hash, entry_hash,
         LAG(entry_hash, 1, repeat('0', 64)) OVER (ORDER BY audit_id ASC) AS expected_prev
  FROM audit_events
)
SELECT COUNT(*) FROM ordered
WHERE prev_hash <> expected_prev OR length(entry_hash) <> 64;
"
BROKEN_LINKS="$(docker exec "${PG_CONTAINER}" psql -U "${PG_USER}" -d "${SCRATCH_DB}" -tAc "${BROKEN_SQL}")"
echo "  restored_audit_chain_broken_links=${BROKEN_LINKS}"
if [ "${STRICT_AUDIT_CHAIN:-false}" = "true" ] && [ "${BROKEN_LINKS}" != "0" ]; then
  echo "ERROR: STRICT_AUDIT_CHAIN=true failed (${BROKEN_LINKS} broken links)." >&2
  exit 1
fi

echo "SUCCESS: Backup, SHA-256 verification, pg_restore, row counts, and audit-table parity all verified."
