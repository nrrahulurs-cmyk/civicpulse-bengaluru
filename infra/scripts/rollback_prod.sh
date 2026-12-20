#!/usr/bin/env bash
set -euo pipefail

# Deterministic rollback script for CivicPulse Bengaluru (CivicHelp).
# Usage:
#   bash infra/scripts/rollback_prod.sh [--restore-db <dump_file>] [--alembic-target <rev>]
#
# Never drops data silently: database restore requires explicit --restore-db flag.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

STATE_DIR="${REPO_ROOT}/.deploy_state"
RESTORE_DUMP=""
ALEMBIC_TARGET=""

while [ $# -gt 0 ]; do
  case "$1" in
    --restore-db)
      RESTORE_DUMP="${2:?--restore-db requires a dump file path}"
      shift 2
      ;;
    --alembic-target)
      ALEMBIC_TARGET="${2:?--alembic-target requires an Alembic revision}"
      shift 2
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

if [ ! -f "${STATE_DIR}/previous_commit" ]; then
  echo "ERROR: No rollback checkpoint found at ${STATE_DIR}/previous_commit." >&2
  exit 1
fi

TARGET_COMMIT="$(cat "${STATE_DIR}/previous_commit")"
echo "[1/4] Rolling back code checkout to ${TARGET_COMMIT}..."
git checkout "${TARGET_COMMIT}"

if [ -n "${ALEMBIC_TARGET}" ]; then
  echo "[2/4] Downgrading database schema to Alembic revision ${ALEMBIC_TARGET}..."
  docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T api \
    sh -c "cd /app/backend && alembic downgrade ${ALEMBIC_TARGET}"
else
  echo "[2/4] Skipping Alembic downgrade (pass --alembic-target <rev> if schema changed)."
fi

if [ -n "${RESTORE_DUMP}" ]; then
  echo "[3/4] Restoring database from verified backup ${RESTORE_DUMP}..."
  PG_CONTAINER="$(docker compose -f docker-compose.yml -f docker-compose.prod.yml ps -q postgres | head -n 1)" \
    bash infra/scripts/restore_pg.sh "${RESTORE_DUMP}"
else
  echo "[3/4] Skipping DB restore (pass --restore-db <dump> to restore pre-deploy dump)."
fi

echo "[4/4] Rebuilding and restarting containers..."
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

for attempt in $(seq 1 15); do
  if curl -fsS http://127.0.0.1:8001/readyz >/dev/null 2>&1; then
    echo "Rollback verified healthy on /readyz."
    exit 0
  fi
  sleep 2
done

echo "ERROR: Rollback health check failed." >&2
exit 1
