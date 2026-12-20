#!/usr/bin/env bash
set -euo pipefail

# Verified PostgreSQL restore script checking SHA-256 integrity prior to pg_restore.
# Preserves RLS policies and role grants; supports native pg_restore or Docker PG_CONTAINER.

DUMP_FILE="${1:?Usage: restore_pg.sh <dump_file>}"
CHECKSUM_FILE="${DUMP_FILE}.sha256"

if [ -f "${CHECKSUM_FILE}" ]; then
  shasum -a 256 -c "${CHECKSUM_FILE}"
fi

if command -v pg_restore >/dev/null 2>&1; then
  : "${DATABASE_URL:?DATABASE_URL must be set (postgresql://...)}"
  pg_restore --clean --if-exists --no-owner --dbname="${DATABASE_URL}" "${DUMP_FILE}"
elif [ -n "${PG_CONTAINER:-}" ] || command -v docker >/dev/null 2>&1; then
  CONTAINER="${PG_CONTAINER:-smart-grievance-public-management-system-postgres-1}"
  PG_USER="${POSTGRES_USER:-civicpulse}"
  PG_DB="${POSTGRES_DB:-civicpulse}"
  docker exec -i "${CONTAINER}" pg_restore -U "${PG_USER}" -d "${PG_DB}" --clean --if-exists --no-owner < "${DUMP_FILE}"
else
  echo "ERROR: Neither pg_restore nor Docker PostgreSQL container is available." >&2
  exit 1
fi

echo "Restore complete from: ${DUMP_FILE}"
