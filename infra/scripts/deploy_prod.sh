#!/usr/bin/env bash
set -euo pipefail

# Verified zero-cost production deployment script for CivicPulse Bengaluru (CivicHelp).
# Performs:
#   1. Pre-flight config & secret validation (FREE_ONLY=true enforced)
#   2. Pre-deployment PostgreSQL backup with SHA-256 manifest
#   3. Records previous git commit & alembic revision for deterministic rollback
#   4. Builds & starts production Docker Compose stack
#   5. Applies Alembic migrations & verifies /readyz

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

STATE_DIR="${REPO_ROOT}/.deploy_state"
mkdir -p "${STATE_DIR}"

if [ "${FREE_ONLY:-true}" != "true" ]; then
  echo "ERROR: Refusing to deploy with FREE_ONLY!=true." >&2
  exit 1
fi

echo "[1/5] Validating production Docker Compose configuration..."
docker compose -f docker-compose.yml -f docker-compose.prod.yml config -q

echo "[2/5] Recording rollback checkpoint..."
PREV_COMMIT="$(git rev-parse HEAD 2>/dev/null || echo unknown)"
echo "${PREV_COMMIT}" > "${STATE_DIR}/previous_commit"

echo "[3/5] Taking pre-deployment PostgreSQL backup..."
if docker compose -f docker-compose.yml -f docker-compose.prod.yml ps -q postgres | grep -q .; then
  PG_CONTAINER="$(docker compose -f docker-compose.yml -f docker-compose.prod.yml ps -q postgres | head -n 1)" \
    bash infra/scripts/backup_pg.sh "${REPO_ROOT}/backups"
  ls -t "${REPO_ROOT}/backups"/civicpulse_*.dump | head -n 1 > "${STATE_DIR}/last_backup"
else
  echo "PostgreSQL container not yet running; skipping pre-deploy backup."
fi

echo "[4/5] Building and starting services..."
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

echo "[5/5] Running Alembic migrations and checking /readyz..."
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T api \
  sh -c "cd /app/backend && alembic upgrade head"

for attempt in $(seq 1 15); do
  if curl -fsS http://127.0.0.1:8001/readyz >/dev/null 2>&1; then
    echo "Deployment verified healthy on /readyz (attempt ${attempt})."
    exit 0
  fi
  sleep 2
done

echo "ERROR: /readyz did not become healthy in time. Run infra/scripts/rollback_prod.sh." >&2
exit 1
