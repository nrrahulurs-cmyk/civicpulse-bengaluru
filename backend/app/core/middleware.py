import logging
import re
import time
from uuid import uuid4

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.logging import request_id_ctx, trace_id_ctx
from app.core.monitoring import MONITORING

logger = logging.getLogger("civicpulse.http")

_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
_TRACEPARENT = re.compile(r"00-([0-9a-f]{32})-([0-9a-f]{16})-[0-9a-f]{2}")
_CSP_API = "default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
# Opening an uploaded photo, recording, video or PDF in its own tab needs its own content only.
_CSP_UPLOADS = (
    "default-src 'none'; img-src 'self'; media-src 'self'; object-src 'self'; style-src 'unsafe-inline'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
# Development only. The API pages load their viewer from a CDN.
_DOCS_PATHS = ("/docs", "/redoc")


class CorrelationAndSecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach correlation request IDs, timing logs, and baseline security headers."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        supplied = request.headers.get("X-Request-ID", "")
        req_id = supplied if _REQUEST_ID.fullmatch(supplied) else f"req-{uuid4().hex[:12]}"
        supplied_tp = request.headers.get("traceparent", "").strip().lower()
        tp_match = _TRACEPARENT.fullmatch(supplied_tp)
        trace_id = tp_match.group(1) if tp_match else uuid4().hex
        span_id = uuid4().hex[:16]
        traceparent = f"00-{trace_id}-{span_id}-01"

        token = request_id_ctx.set(req_id)
        trace_token = trace_id_ctx.set(trace_id)
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            MONITORING.record_http_request(status_code=500, elapsed_ms=elapsed_ms)
            alert_url = getattr(getattr(request.app.state, "settings", None), "alert_webhook_url", "")
            MONITORING.emit_alert(
                severity="error",
                code="http_unhandled_exception",
                message=f"Unhandled exception on {request.method} {request.url.path}",
                details={"exception": type(exc).__name__, "request_id": req_id, "trace_id": trace_id},
                alert_webhook_url=alert_url,
            )
            raise
        finally:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.info(
                "%s %s status=%d duration_ms=%.2f",
                request.method,
                request.url.path,
                status_code,
                elapsed_ms,
                extra={"fields": {"status_code": status_code, "duration_ms": elapsed_ms}},
            )
            request_id_ctx.reset(token)
            trace_id_ctx.reset(trace_token)

        MONITORING.record_http_request(status_code=status_code, elapsed_ms=elapsed_ms)
        if status_code >= 500:
            alert_url = getattr(getattr(request.app.state, "settings", None), "alert_webhook_url", "")
            MONITORING.emit_alert(
                severity="error",
                code="http_5xx",
                message=f"HTTP {status_code} on {request.method} {request.url.path}",
                details={"status_code": status_code, "request_id": req_id, "trace_id": trace_id},
                alert_webhook_url=alert_url,
            )

        response.headers["X-Request-ID"] = req_id
        response.headers["traceparent"] = traceparent
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=()"
        path = request.url.path
        if not path.startswith(_DOCS_PATHS):
            response.headers["Content-Security-Policy"] = (
                _CSP_UPLOADS if path.startswith("/uploads/") else _CSP_API
            )
        if request.app.state.settings.is_public:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response
