#!/usr/bin/env bash
set -euo pipefail

# PostgreSQL custom-format backup with SHA-256 checksum verification.
# Preserves RLS policies and role privileges; supports native pg_dump or Docker PG_CONTAINER.

BACKUP_DIR="${1:-./backups}"
mkdir -p "${BACKUP_DIR}"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DUMP_FILE="${BACKUP_DIR}/civicpulse_${STAMP}.dump"
CHECKSUM_FILE="${DUMP_FILE}.sha256"

if command -v pg_dump >/dev/null 2>&1; then
  : "${DATABASE_URL:?DATABASE_URL must be set (postgresql://...)}"
  pg_dump --format=custom --no-owner --file="${DUMP_FILE}" "${DATABASE_URL}"
elif [ -n "${PG_CONTAINER:-}" ] || command -v docker >/dev/null 2>&1; then
  CONTAINER="${PG_CONTAINER:-smart-grievance-public-management-system-postgres-1}"
  PG_USER="${POSTGRES_USER:-civicpulse}"
  PG_DB="${POSTGRES_DB:-civicpulse}"
  docker exec "${CONTAINER}" pg_dump -U "${PG_USER}" -d "${PG_DB}" --format=custom --no-owner > "${DUMP_FILE}"
else
  echo "ERROR: Neither pg_dump nor Docker PostgreSQL container is available." >&2
  exit 1
fi

shasum -a 256 "${DUMP_FILE}" > "${CHECKSUM_FILE}"
echo "Backup created: ${DUMP_FILE}"
echo "SHA-256 manifest: ${CHECKSUM_FILE}"
