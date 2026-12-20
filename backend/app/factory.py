from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401
from app.api.health import router as health_router
from app.auth.rate_limit import SlidingWindowRateLimiter
from app.auth.rbac import Principal, authorize_grievance_scope, require_permission
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import CorrelationAndSecurityHeadersMiddleware
from app.db.base import Base, build_engine, create_session_factory, get_db_session
from app.db.models import Attachment, Grievance
from app.db.seed_dev import ensure_governance_seed
from app.jurisdiction.router import router as jurisdiction_router
from app.media.imaging import thumbnail_for
from app.telegram.webhook import router as telegram_webhook_router
from app.telegram.worker import telegram_worker
from routers.admin import router as admin_router
from routers.auth import router as auth_router
from routers.classification import router as classification_router
from routers.grievances import router as grievances_router
from routers.officer_messaging import router as officer_messaging_router
from routers.privacy import router as privacy_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct and configure the modular CivicPulse Bengaluru FastAPI application."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        engine = build_engine(cfg.database_url)
        if cfg.database_url.startswith("sqlite"):
            Base.metadata.create_all(bind=engine)
        session_factory = create_session_factory(cfg.database_url)
        with session_factory() as session:
            ensure_governance_seed(
                session,
                seed_demo=cfg.seed_demo_data and cfg.app_env == "development",
                app_env=cfg.app_env,
            )
            session.commit()
        if cfg.enable_embedded_telegram_worker:
            async with telegram_worker(_app, cfg):
                yield
        else:
            _app.state.telegram_status = {
                "state": "external_worker",
                "username": None,
                "mode": cfg.telegram_mode if cfg.telegram_bot_token else None,
                "last_check_at": None,
            }
            yield

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        lifespan=lifespan,
        docs_url=None if cfg.is_public else "/docs",
        redoc_url=None if cfg.is_public else "/redoc",
        openapi_url=None if cfg.is_public else "/openapi.json",
    )
    application.state.settings = cfg
    application.state.rate_limiter = SlidingWindowRateLimiter()

    register_exception_handlers(application)
    application.add_middleware(CorrelationAndSecurityHeadersMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.allowed_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    (cfg.upload_dir / "grievances").mkdir(parents=True, exist_ok=True)

    @application.get("/uploads/{file_path:path}")
    def download_protected_upload(
        file_path: str,
        range_header: str | None = Header(default=None, alias="Range"),
        thumbnail: bool = False,
        auth: tuple[Principal, str] = Depends(require_permission("grievance:read")),
        db: Session = Depends(get_db_session),
    ) -> Response:
        """Serve uploaded attachments strictly to authorized owners/scoped staff with byte-range support."""
        principal, scope = auth
        clean_rel = Path(file_path).as_posix().lstrip("/")
        if ".." in Path(clean_rel).parts:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file path.")

        att = db.scalar(select(Attachment).where(Attachment.storage_path == clean_rel))
        if att is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found."
            )

        grv = db.get(Grievance, att.grievance_id)
        if grv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found."
            )

        authorize_grievance_scope(db, principal=principal, grievance=grv, scope=scope)

        upload_root = Path(cfg.upload_dir).resolve()
        resolved = (upload_root / clean_rel).resolve()
        if upload_root not in resolved.parents or not resolved.is_file():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Attachment file missing on storage."
            )

        file_size = resolved.stat().st_size
        headers = {
            "Accept-Ranges": "bytes",
            "Cache-Control": "private, no-store",
            "Content-Disposition": "attachment" if att.media_kind == "document" else "inline",
            "X-Content-Type-Options": "nosniff",
        }
        if thumbnail:
            thumb = thumbnail_for(resolved) if att.media_kind == "image" else None
            if thumb is None:
                raise HTTPException(status_code=404, detail="Thumbnail unavailable.")
            return FileResponse(path=thumb, media_type="image/jpeg", headers=headers)
        if range_header and range_header.startswith("bytes="):
            spec = range_header[len("bytes=") :].strip()
            start_s, separator, end_s = spec.partition("-")
            try:
                if not separator or not file_size:
                    raise ValueError
                if start_s:
                    start = int(start_s)
                    end = min(int(end_s), file_size - 1) if end_s else file_size - 1
                else:
                    start = max(0, file_size - int(end_s))
                    end = file_size - 1
                if not 0 <= start <= end < file_size:
                    raise ValueError
            except ValueError:
                return Response(
                    status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                    headers={**headers, "Content-Range": f"bytes */{file_size}"},
                )
            chunk_len = (end - start) + 1

            def _iter_range():
                with resolved.open("rb") as fh:
                    fh.seek(start)
                    rem = chunk_len
                    while rem > 0:
                        buf = fh.read(min(65536, rem))
                        if not buf:
                            break
                        rem -= len(buf)
                        yield buf

            return StreamingResponse(
                _iter_range(),
                status_code=status.HTTP_206_PARTIAL_CONTENT,
                media_type=att.mime_type,
                headers={
                    **headers,
                    "Content-Range": f"bytes {start}-{end}/{file_size}",
                    "Content-Length": str(chunk_len),
                },
            )

        return FileResponse(
            path=resolved,
            media_type=att.mime_type,
            headers=headers,
        )

    application.include_router(health_router)
    application.include_router(auth_router)
    application.include_router(admin_router)
    application.include_router(grievances_router)
    application.include_router(officer_messaging_router)
    application.include_router(privacy_router)
    application.include_router(classification_router)
    application.include_router(jurisdiction_router)
    application.include_router(telegram_webhook_router)

    @application.get("/")
    def home() -> dict[str, str]:
        return {"message": "Smart Public Grievance System is running!"}

    return application
