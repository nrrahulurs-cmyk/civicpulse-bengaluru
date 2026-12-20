"""Grievance-scoped message history, replies, and operational health."""

import json
import re
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, StringConstraints
from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_event
from app.auth.rbac import (
    Principal,
    authorize_grievance_scope,
    get_role_permission_scope,
    require_permission,
)
from app.core.config import Settings
from app.db.base import get_db_session
from app.db.models import (
    Attachment,
    Citizen,
    Grievance,
    WhatsAppMessage,
    WhatsAppSession,
)
from app.messaging.adapter import OutboundReplySpec
from app.messaging.outbox import queue_reply
from app.messaging.texts import say
from app.telegram.health import queue_health

router = APIRouter(prefix="/grievances/officer", tags=["Officer Messaging"])
_READ = Depends(require_permission("grievance:read", staff_only=True))
_REPLY = Depends(require_permission("grievance:work", staff_only=True))
_PHONE = re.compile(r"(?<![\w-])(?:\+?\d[ .()]*){10,15}(?![\w-])")


class OfficerReply(BaseModel):
    request_id: UUID
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4096)]


def _case(db: Session, grievance_id: int, principal: Principal, scope: str, *, write: bool = False) -> Grievance:
    grievance = db.get(Grievance, grievance_id)
    if grievance is None:
        raise HTTPException(404, "Grievance not found.")
    authorize_grievance_scope(db, principal=principal, grievance=grievance, scope=scope, mutating=write)
    return grievance


def _case_messages(grievance: Grievance) -> Select[tuple[WhatsAppMessage]]:
    return select(WhatsAppMessage).join(WhatsAppSession).where(
        WhatsAppMessage.grievance_id == grievance.grievance_id,
        WhatsAppSession.citizen_id == grievance.citizen_id,
    )


def _case_session(db: Session, grievance: Grievance) -> WhatsAppSession | None:
    message = db.scalar(
        _case_messages(grievance)
        .where(
            WhatsAppMessage.direction == "inbound",
            WhatsAppSession.channel == "telegram",
        )
        .order_by(WhatsAppMessage.message_id.desc()).limit(1)
    )
    return db.get(WhatsAppSession, message.session_id) if message is not None else None


def _reply_block(
    settings: Settings, grievance: Grievance, session: WhatsAppSession | None, citizen: Citizen | None,
) -> str | None:
    if grievance.source_channel not in ("telegram", "whatsapp"):
        return "This complaint was not sent by message. The citizen can track it in the web portal."
    if not settings.can_message(grievance.source_channel):
        return (
            "Telegram is not set up on this server." if grievance.source_channel == "telegram"
            else "WhatsApp has been retired. This conversation is kept as a record."
        )
    if session is None or citizen is None or not citizen.is_active or citizen.is_erased:
        return "No active recipient is linked to this grievance."
    if session.bot_unreachable_reason == "blocked_by_user":
        return "The citizen has blocked the bot on Telegram. Replies are paused until they message again."
    if session.bot_unreachable_reason in ("user_deactivated", "account_deleted"):
        return "The citizen's Telegram account is deactivated or deleted."
    if session.bot_unreachable_reason == "chat_not_found":
        return "The citizen's Telegram chat is currently unavailable."
    return None


def _masked(content: str) -> str:
    def replace(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group())
        return f"••••• {digits[-4:]}"
    return _PHONE.sub(replace, content)


def _original(message: WhatsAppMessage) -> str | None:
    # Inbound plain text pre-dates the dedicated original-text column and was never transcribed.
    if message.direction != "inbound":
        return None
    value = message.original_text
    if value is None and message.message_type == "text":
        value = message.body_text
    return _masked(value) if value else None


def _utc_timestamp(value: datetime | None) -> str | None:
    if value is None:
        return None
    return (value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)).isoformat()


def _history_body(message: WhatsAppMessage, *, mask_telegram_receipt: bool) -> str:
    body = _masked(message.body_text)
    if not mask_telegram_receipt:
        return body
    if message.direction == "inbound" and re.fullmatch(r"submit_grievance:[a-f0-9]{10}", body):
        return "Citizen confirmed submission."
    if message.direction == "outbound" and message.officer_request_key is None:
        # Older automated receipts addressed the citizen by their Telegram profile name.
        for prefix in ("Your complaint is registered. Thank you", "ದೂರು ದಾಖಲಾಗಿದೆ. ಧನ್ಯವಾದ"):
            if body.startswith(f"{prefix}, "):
                _, separator, rest = body.partition("\n")
                return f"{prefix}.{separator}{rest}"
    return body


def _message(message: WhatsAppMessage, *, mask_telegram_receipt: bool = False) -> dict[str, Any]:
    payload = json.loads(message.payload_json or "{}")
    status = message.delivery_status
    notice = None
    if status == "failed":
        notice = "Delivery failed or could not be confirmed. Check with the citizen before resending."
    elif status == "queued":
        notice = "Dispatch is pending or unconfirmed. Avoid sending a second copy."

    return {
        "id": message.message_id,
        "direction": message.direction,
        "kind": message.message_type,
        "body": _history_body(message, mask_telegram_receipt=mask_telegram_receipt),
        "original": _original(message),
        "created_at": _utc_timestamp(message.created_at),
        "status": status,
        "delivered_at": _utc_timestamp(message.delivered_at),
        "read_at": _utc_timestamp(message.read_at),
        "delivery_history": payload.get("_delivery_history", []),
        "notice": notice,
    }


@router.get("/grievances/{grievance_id}/conversation")
def conversation_history(
    grievance_id: int,
    request: Request,
    auth: tuple[Principal, str] = _READ,
    db: Session = Depends(get_db_session),
    before: int | None = Query(None, gt=0),
    latest: int = Query(30, ge=1, le=50),
) -> dict[str, Any]:
    principal, scope = auth
    grievance = _case(db, grievance_id, principal, scope)
    settings: Settings = request.app.state.settings
    query = _case_messages(grievance)
    recipient = _case_session(db, grievance)
    source_session = recipient
    if source_session is None:
        source_message = db.scalar(query.order_by(WhatsAppMessage.message_id).limit(1))
        source_session = db.get(WhatsAppSession, source_message.session_id) if source_message else None
    # The receipt is the first reply linked to the case. Text after it is follow-up, not the complaint.
    receipt_id = db.scalar(query.with_only_columns(func.min(WhatsAppMessage.message_id)).where(
        WhatsAppMessage.direction == "outbound",
    ))
    original = db.scalar(query.where(
        WhatsAppMessage.direction == "inbound",
        *([WhatsAppMessage.message_id < receipt_id] if receipt_id else []),
        ((WhatsAppMessage.original_text.is_not(None) & (WhatsAppMessage.original_text != ""))
         | (WhatsAppMessage.message_type == "text")),
    ).order_by(WhatsAppMessage.message_id).limit(1))
    original_text = _original(original) if original else None
    transcript = None if original_text else db.scalar(select(Attachment.transcript_text).where(
        Attachment.grievance_id == grievance.grievance_id,
        Attachment.uploaded_by_type == "citizen",
        Attachment.uploaded_by_id == grievance.citizen_id,
        Attachment.transcript_text.is_not(None), Attachment.transcript_text != "",
    ).order_by(Attachment.attachment_id).limit(1))

    reply_scope = get_role_permission_scope(db, principal.role_code, "grievance:work")
    may_reply = False
    if reply_scope:
        try:
            authorize_grievance_scope(db, principal=principal, grievance=grievance, scope=reply_scope, mutating=True)
            may_reply = True
        except HTTPException as exc:
            if exc.status_code != 403:
                raise
    block = _reply_block(settings, grievance, recipient, db.get(Citizen, grievance.citizen_id))

    if before is not None:
        query = query.where(WhatsAppMessage.message_id < before)
    rows = list(db.scalars(query.order_by(WhatsAppMessage.message_id.desc()).limit(latest + 1)))
    return {
        "masked_phone": source_session.masked_phone if source_session else None,
        "bot_unreachable_reason": recipient.bot_unreachable_reason if recipient else None,
        "original_message": original_text or (_masked(transcript) if transcript else None),
        "original_is_transcript": bool(transcript),
        "can_reply": may_reply and block is None,
        "reply_block": block if may_reply else "Your role cannot send replies for this grievance.",
        "messages": [
            _message(row, mask_telegram_receipt=grievance.source_channel == "telegram")
            for row in rows[:latest]
        ],
        "next_before": rows[latest - 1].message_id if len(rows) > latest else None,
    }


@router.post("/grievances/{grievance_id}/conversation/replies")
def reply_to_citizen(
    grievance_id: int,
    reply: OfficerReply,
    request: Request,
    auth: tuple[Principal, str] = _REPLY,
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    principal, scope = auth
    read_scope = get_role_permission_scope(db, principal.role_code, "grievance:read")
    if read_scope is None:
        raise HTTPException(403, "Grievance read permission is required.")
    grievance = _case(db, grievance_id, principal, read_scope)
    authorize_grievance_scope(db, principal=principal, grievance=grievance, scope=scope, mutating=True)
    request_key = str(reply.request_id)
    replay = _case_messages(grievance).where(WhatsAppMessage.officer_request_key == request_key)
    existing = db.scalar(replay)
    if existing is not None:
        if existing.grievance_id != grievance_id or existing.body_text != reply.text:
            raise HTTPException(409, "This reply identifier has already been used.")
        return _message(existing)

    settings: Settings = request.app.state.settings
    session = _case_session(db, grievance)
    block = _reply_block(settings, grievance, session, db.get(Citizen, grievance.citizen_id))
    if block or session is None:
        raise HTTPException(409, block or "No active recipient.")
    message = WhatsAppMessage(
        session_id=session.session_id, grievance_id=grievance_id,
        wa_message_id=f"officer.{request_key}", officer_request_key=request_key,
        direction="outbound", message_type="text", body_text=reply.text,
        delivery_status="queued", is_simulated=False,
    )
    try:
        db.add(message)
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(replay)
        if existing is None or existing.grievance_id != grievance_id or existing.body_text != reply.text:
            raise HTTPException(409, "This reply identifier has already been used.") from exc
        return _message(existing)

    record_audit_event(
        db, event_type="GRIEVANCE_MESSAGE_REPLY_REQUESTED", actor_type="officer",
        actor_id=principal.user_id, actor_role=principal.role_code, org_id=grievance.org_id,
        target_type="grievance", target_id=str(grievance_id), details={"message_id": message.message_id},
    )
    grievance.help_requested_at = None
    lang = session.preferred_lang
    queue_reply(
        db, session, OutboundReplySpec(
            message_type="text", body_text=reply.text, grievance_id=grievance_id,
            header_text=say("staff_message", lang, code=grievance.tracking_code),
            buttons=[(f"human:{grievance_id}", say("b_reply", lang))],
        ), reserved=message,
    )
    db.commit()
    return _message(message)


@router.get("/messaging/health")
def messaging_health(
    request: Request,
    _auth: tuple[Principal, str] = _READ,
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    on_telegram = WhatsAppMessage.session_id.in_(
        select(WhatsAppSession.session_id).where(WhatsAppSession.channel == "telegram")
    )
    last_activity = db.scalar(select(func.max(WhatsAppMessage.created_at)).where(
        on_telegram, WhatsAppMessage.direction == "inbound",
    ))
    last_reply_status = db.scalar(select(WhatsAppMessage.delivery_status).where(
        on_telegram, WhatsAppMessage.direction == "outbound", WhatsAppMessage.delivery_status != "queued",
    ).order_by(WhatsAppMessage.message_id.desc()).limit(1))
    return {
        "telegram": getattr(request.app.state, "telegram_status", {"state": "off", "username": None}),
        "last_activity": _utc_timestamp(last_activity),
        "last_reply_failed": last_reply_status == "failed",
        **queue_health(db),
    }
