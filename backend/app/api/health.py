import os
from typing import Any

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.db.base import build_engine
from app.jurisdiction.loader import get_manifest_status

router = APIRouter(tags=["System Health"])


def _resolve_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    return app_settings if isinstance(app_settings, Settings) else get_settings()


@router.get("/healthz")
@router.get("/api/v1/healthz")
def healthz(request: Request) -> dict[str, Any]:
    """Liveness probe confirming FastAPI process and configuration are loaded."""
    settings = _resolve_settings(request)
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "free_only": settings.free_only,
    }


@router.get("/readyz")
@router.get("/api/v1/readyz")
def readyz(request: Request) -> JSONResponse:
    """Readiness probe verifying DB, uploads directory, ML classifier, and Bengaluru manifest."""
    settings = _resolve_settings(request)
    db_status = "ok"
    db_dialect = "unknown"
    model_status = "loaded" if settings.model_path.exists() else "missing"
    jur_status = get_manifest_status()
    uploads_writable = False
    try:
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        uploads_writable = os.access(settings.upload_dir, os.W_OK)
    except OSError:
        uploads_writable = False

    try:
        engine = build_engine(settings.database_url)
        db_dialect = engine.dialect.name
        with engine.connect() as conn:
            conn.execute(text("SELECT 1")).scalar_one()
    except Exception:
        db_status = "error"

    tg_status = getattr(request.app.state, "telegram_status", None)
    if not settings.telegram_bot_token:
        telegram_worker_state = "disabled"
    elif not settings.enable_embedded_telegram_worker:
        telegram_worker_state = "external_worker"
    elif isinstance(tg_status, dict) and tg_status.get("state"):
        telegram_worker_state = f"{tg_status['state']}:{settings.telegram_mode}"
    else:
        telegram_worker_state = "unknown"

    is_ready = (
        db_status == "ok"
        and model_status == "loaded"
        and jur_status["status"] == "ok"
        and uploads_writable
    )
    http_status = status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(
        status_code=http_status,
        content={
            "status": "ready" if is_ready else "degraded",
            "database": db_status,
            "database_dialect": db_dialect,
            "uploads_writable": uploads_writable,
            "ml_model": model_status,
            "jurisdiction_data": jur_status["status"],
            "dataset_version": jur_status.get("dataset_version"),
            "official_wards": jur_status.get("total_official_wards", 0),
            "free_only": settings.free_only,
            "telegram_mode": settings.telegram_mode if settings.telegram_bot_token else "disabled",
            "telegram_worker": telegram_worker_state,
        },
    )
