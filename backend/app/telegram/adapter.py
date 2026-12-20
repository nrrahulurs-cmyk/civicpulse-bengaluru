"""Send conversation replies through the Telegram Bot API."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import WhatsAppSession
from app.messaging.adapter import (
    SEND_OUTCOME_UNKNOWN,
    OutboundReplySpec,
    OutboundSendResult,
    store_outbound,
)
from app.messaging.security import decrypt_user_id
from app.messaging.texts import say
from app.telegram.client import TelegramError, call, new_client
from app.telegram.updates import provider_message_id

_MAX_PHOTO_BYTES = 5 * 1024 * 1024


def build_telegram_payload(spec: OutboundReplySpec, *, lang: str) -> dict[str, Any]:
    """Build the text and keyboard. Text is sent without markup, so citizen input needs no escaping."""
    body = "\n\n".join(part for part in (spec.header_text, spec.body_text, spec.footer_text) if part)
    payload: dict[str, Any] = (
        {"caption": body[:1024]} if spec.message_type == "image"
        else {"text": body[:4096], "link_preview_options": {"is_disabled": True}}
    )
    choices = list(spec.buttons)
    for section in spec.list_sections:
        for row in section.get("rows") or []:
            label = " · ".join(str(row[key]) for key in ("title", "description") if row.get(key))
            choices.append((str(row.get("id") or ""), label))
    buttons = [
        {"text": title[:64], "callback_data": action}
        for action, title in choices if 0 < len(action.encode()) <= 64
    ]
    if buttons:
        rows, sizes = [], iter(spec.button_rows)
        while buttons:
            size = next(sizes, 1)
            rows.append(buttons[:size])
            buttons = buttons[size:]
        payload["reply_markup"] = {"inline_keyboard": rows}
    elif spec.keyboard:
        payload["reply_markup"] = _keyboard(spec.keyboard, lang)
    return payload


def _keyboard(name: str, lang: str) -> dict[str, Any]:
    if name in ("location", "location_review"):
        return {
            "keyboard": [
                [{"text": say("key_location", lang), "request_location": True}],
                [{"text": say("b_location_review" if name == "location_review" else "location_unknown", lang)}],
                [{"text": say("key_back", lang)}, {"text": say("key_cancel", lang)}],
            ],
            "resize_keyboard": True, "is_persistent": True,
            "input_field_placeholder": say("location_placeholder", lang),
        }
    return {
        "keyboard": [
            [{"text": say("key_report", lang)}, {"text": say("key_my", lang)}],
            [{"text": say("key_services", lang)}, {"text": say("key_help", lang)}],
        ],
        "resize_keyboard": True, "input_field_placeholder": say("type_here", lang),
    }


class TelegramMessagingAdapter:
    def __init__(self, settings: Settings, *, http_client: httpx.Client | None = None) -> None:
        self.settings = settings
        self.http_client = http_client

    def send_reply(
        self,
        db: Session,
        *,
        wa_session: WhatsAppSession,
        spec: OutboundReplySpec,
    ) -> OutboundSendResult:
        payload = build_telegram_payload(spec, lang=wa_session.preferred_lang)
        provider_id = f"tg.local.{uuid4().hex}"
        error: str | None = None
        failure: TelegramError | None = None
        try:
            sent = self._send(wa_session, spec, payload)
            provider_id = provider_message_id(wa_session.phone_hmac, sent)
        except TelegramError as exc:
            failure = exc
            if exc.unreachable_reason == "blocked_by_user":
                error = "The citizen has blocked the bot on Telegram."
            elif exc.unreachable_reason in ("user_deactivated", "account_deleted"):
                error = "The citizen's Telegram account is deactivated or deleted."
            elif exc.unreachable_reason == "chat_not_found":
                error = "The citizen's Telegram chat is no longer available."
            else:
                error = {
                    "retry": "Telegram is temporarily unavailable.",
                    "credential": "Telegram rejected the bot token.",
                    "unknown": SEND_OUTCOME_UNKNOWN,
                    "permanent": "Telegram could not deliver this. The citizen may have blocked the bot.",
                }[exc.kind]
        except ValueError as exc:
            error = str(exc)
        status = "failed" if error else "sent"
        message = store_outbound(
            db, spec,
            session_id=wa_session.session_id, wa_message_id=provider_id, direction="outbound",
            message_type=spec.message_type, body_text=spec.body_text,
            payload_json=json.dumps(payload, ensure_ascii=False),
            media_path=spec.media_path, media_mime=spec.media_mime, media_sha256=spec.media_sha256,
            grievance_id=spec.grievance_id, delivery_status=status, delivery_error=error,
            provider_error_code=failure.code if failure else None,
            is_simulated=False, created_at=datetime.now(UTC),
        )
        return OutboundSendResult(
            wa_message_id=provider_id, delivery_status=status, payload=payload, delivery_error=error,
            message_id=message.message_id,
            # With a rejected token nothing was sent, so the reply waits for the token to be corrected.
            retryable=failure is not None and failure.kind in ("retry", "credential"),
            retry_after=failure.retry_after if failure else None,
            unreachable_reason=failure.unreachable_reason if failure else None,
        )

    def _send(self, wa_session: WhatsAppSession, spec: OutboundReplySpec, payload: dict[str, Any]) -> int:
        if wa_session.channel != "telegram" or not wa_session.business_user_id_encrypted:
            raise ValueError("No Telegram recipient is linked to this conversation.")
        user_id = decrypt_user_id(wa_session.business_user_id_encrypted, self.settings)
        request = {"chat_id": int(user_id.removeprefix("TG.")), **payload}
        files = {"photo": self._approved_photo(spec)} if spec.message_type == "image" else None
        client = self.http_client or new_client(self.settings)
        try:
            result = call(client, self.settings, "sendPhoto" if files else "sendMessage", request, files=files)
        finally:
            if self.http_client is None:
                client.close()
        message_id = result.get("message_id") if isinstance(result, dict) else None
        if type(message_id) is not int:
            raise TelegramError("unknown")
        return message_id

    def _approved_photo(self, spec: OutboundReplySpec) -> tuple[str, bytes, str]:
        unavailable = ValueError("Approved resolution image is unavailable.")
        root = self.settings.upload_dir.resolve()
        path = (root / (spec.media_path or "")).resolve()
        if root not in path.parents or spec.media_mime not in ("image/jpeg", "image/png"):
            raise unavailable
        try:
            with path.open("rb") as file:
                content = file.read(_MAX_PHOTO_BYTES + 1)
        except OSError:
            raise unavailable from None
        if len(content) > _MAX_PHOTO_BYTES or hashlib.sha256(content).hexdigest() != spec.media_sha256:
            raise unavailable
        return path.name, content, spec.media_mime
