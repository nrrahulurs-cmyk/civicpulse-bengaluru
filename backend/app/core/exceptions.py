from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import request_id_ctx

STATUS_TO_CODE = {
    status.HTTP_400_BAD_REQUEST: "ERR_VALIDATION",
    status.HTTP_401_UNAUTHORIZED: "ERR_AUTH_REQUIRED",
    status.HTTP_403_FORBIDDEN: "ERR_FORBIDDEN_SCOPE",
    status.HTTP_404_NOT_FOUND: "ERR_NOT_FOUND",
    status.HTTP_409_CONFLICT: "ERR_CONFLICT",
    status.HTTP_413_REQUEST_ENTITY_TOO_LARGE: "ERR_PAYLOAD_TOO_LARGE",
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: "ERR_UNSUPPORTED_MEDIA_TYPE",
    status.HTTP_429_TOO_MANY_REQUESTS: "ERR_RATE_LIMITED",
}


def register_exception_handlers(app: FastAPI) -> None:
    """Register unified error envelope handlers preserving `detail` for legacy callers."""

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        code = STATUS_TO_CODE.get(exc.status_code, f"ERR_HTTP_{exc.status_code}")
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.detail,
                "code": code,
                "request_id": request_id_ctx.get(),
            },
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "detail": "Request validation failed.",
                "errors": exc.errors(),
                "code": "ERR_VALIDATION",
                "request_id": request_id_ctx.get(),
            },
        )
