"""Receive Telegram updates at a public HTTPS address. Off unless TELEGRAM_MODE=webhook."""

from __future__ import annotations

import hmac
import json
import logging

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.exc import SQLAlchemyError

from app.auth.rate_limit import enforce_rate_limit
from app.core.config import TELEGRAM_WEBHOOK_PATH, Settings
from app.telegram.inbox import accept_updates

logger = logging.getLogger(__name__)
router = APIRouter()
_MAX_BODY_BYTES = 1024 * 1024


@router.post(TELEGRAM_WEBHOOK_PATH, include_in_schema=False)
async def receive_update(
    request: Request,
    secret: str = Header(default="", alias="X-Telegram-Bot-Api-Secret-Token"),
) -> dict[str, bool]:
    settings: Settings = request.app.state.settings
    if not settings.telegram_bot_token or settings.telegram_mode != "webhook":
        raise HTTPException(404, "Not Found")
    enforce_rate_limit(request, "telegram_webhook", limit_multiplier=20)
    if not hmac.compare_digest(secret.encode(), settings.telegram_webhook_secret.encode()):
        logger.warning("Telegram webhook request refused: wrong secret")
        raise HTTPException(403, "Forbidden")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > _MAX_BODY_BYTES:
            raise HTTPException(413, "Update too large.")
    try:
        update = json.loads(body)
    except ValueError:
        update = None
    if not isinstance(update, dict) or type(update.get("update_id")) is not int:
        raise HTTPException(400, "Invalid update.")
    try:
        await run_in_threadpool(accept_updates, settings, [update])
    except SQLAlchemyError:
        # Telegram sends the update again when the answer is not a success.
        logger.error("Telegram update could not be saved", extra={"fields": {"update_id": update["update_id"]}})
        raise HTTPException(503, "Try again later.") from None
    return {"ok": True}
