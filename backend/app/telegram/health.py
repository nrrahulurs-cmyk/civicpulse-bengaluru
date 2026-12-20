"""Queue figures for the officer dashboard and the operator script."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import TelegramUpdate, WhatsAppMessage, WhatsAppSession


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return (value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)).isoformat()


def queue_health(db: Session) -> dict[str, Any]:
    replies = WhatsAppMessage.session_id.in_(
        select(WhatsAppSession.session_id).where(WhatsAppSession.channel == "telegram")
    ) & (WhatsAppMessage.direction == "outbound")

    def count(model: type[Any], *where: Any) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    return {
        "waiting_updates": count(TelegramUpdate, TelegramUpdate.status == "pending"),
        "oldest_waiting_update_at": _iso(db.scalar(
            select(func.min(TelegramUpdate.received_at)).where(TelegramUpdate.status == "pending")
        )),
        "failed_updates": count(
            TelegramUpdate, TelegramUpdate.status == "failed", TelegramUpdate.payload_encrypted.is_not(None)
        ),
        "waiting_replies": count(WhatsAppMessage, replies, WhatsAppMessage.delivery_status == "queued"),
        # Replies that certainly did not arrive and can be sent again.
        "failed_replies": count(
            WhatsAppMessage, replies, WhatsAppMessage.delivery_status == "failed",
            WhatsAppMessage.dispatch_spec_json.is_not(None),
        ),
    }
