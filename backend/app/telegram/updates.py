"""Translate Telegram updates into the inbound message shape used by the shared conversation."""

from __future__ import annotations

import re
from typing import Any

from app.core.config import Settings
from app.messaging.security import telegram_identity_digest

ALLOWED_UPDATES = ["message", "callback_query"]
# Telegram on a computer cannot send a pin. Google Maps copies a point in this form.
_COORDINATES = re.compile(r"\s*\(?(-?\d{1,2}\.\d{3,15})\s*,\s*(-?\d{1,3}\.\d{3,15})\)?\s*")
_COMMANDS = {
    "/start": "home", "/report": "report", "/status": "status", "/myreports": "my_reports",
    "/services": "services", "/language": "language", "/help": "help", "/cancel": "cancel", "/privacy": "privacy",
    "/track": "status", "/menu": "home",
}


def provider_message_id(user_digest: str, message_id: int) -> str:
    """Telegram numbers messages per chat, so scope the stored ID to the citizen."""
    return f"tg.{user_digest[:16]}.{message_id}"


def to_inbound_message(update: dict[str, Any], settings: Settings) -> dict[str, Any] | None:
    """Return None for anything that is not a person writing to the bot in a private chat."""
    callback = update.get("callback_query")
    message = callback.get("message") if isinstance(callback, dict) else update.get("message")
    sender = (callback or message or {}).get("from")
    update_id = update.get("update_id")
    if (
        not isinstance(message, dict) or not isinstance(sender, dict) or type(update_id) is not int
        or (message.get("chat") or {}).get("type") != "private"
        or type(sender.get("id")) is not int or sender.get("is_bot")
        # In a private chat the chat is the person. Replies go to this ID, so both must agree.
        or (message.get("chat") or {}).get("id") != sender["id"]
    ):
        return None
    user_id = f"TG.{sender['id']}"
    digest = telegram_identity_digest(user_id, settings)
    # Update IDs restart when the bot is replaced, so scope them to the bot as well.
    bot_id = settings.telegram_bot_token.partition(":")[0]
    inbound: dict[str, Any] = {"id": f"tg.in.{bot_id}.{update_id}", "from_user_id": user_id}
    # Used for the greeting in this turn. It is not added to the citizen's record.
    inbound["first_name"] = sender.get("first_name")

    if isinstance(callback, dict):
        return inbound | _button(str(callback.get("data") or ""), str(callback.get("data") or ""))

    replied_to = (message.get("reply_to_message") or {}).get("message_id")
    if type(replied_to) is int:
        inbound["context"] = {"id": provider_message_id(digest, replied_to)}

    text = message.get("text")
    if isinstance(text, str):
        command, _, rest = text.strip().partition(" ")
        action = _COMMANDS.get(command.partition("@")[0].lower())
        if action in ("report", "status") and rest.strip():
            text = rest.strip()  # "/status CP-BLR-2026-00001" or "/report Broken street light"
        elif action:
            return inbound | _button(action, command)
        if point := _COORDINATES.fullmatch(text):
            return inbound | {"type": "location", "location": {
                "latitude": float(point[1]), "longitude": float(point[2]),
            }}
        return inbound | {"type": "text", "text": {"body": text}}
    if isinstance(message.get("location"), dict):
        venue = message.get("venue") or {}
        return inbound | {"type": "location", "location": {
            "latitude": message["location"].get("latitude"),
            "longitude": message["location"].get("longitude"),
            "name": venue.get("title"), "address": venue.get("address"),
        }}

    kind, media = _media(message)
    if media is None:
        return inbound | {"type": "unsupported"}
    album = message.get("media_group_id")
    return inbound | {"type": kind, "album": album if isinstance(album, str) and len(album) <= 64 else None, kind: {
        "id": media.get("file_id"), "mime_type": media.get("mime_type"),
        "filename": media.get("file_name"), "caption": message.get("caption"),
        "file_size": media.get("file_size"), "duration_seconds": media.get("duration"),
    }}


def _button(action_id: str, title: str) -> dict[str, Any]:
    return {"type": "interactive", "interactive": {
        "type": "button_reply", "button_reply": {"id": action_id, "title": title},
    }}


def _media(message: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    sizes = [size for size in message.get("photo") or [] if isinstance(size, dict)]
    if sizes:
        # Telegram re-encodes photos as JPEG and lists them in several sizes.
        largest = max(sizes, key=lambda size: int(size.get("width") or 0) * int(size.get("height") or 0))
        return "image", {**largest, "mime_type": "image/jpeg"}
    for field, kind in (("voice", "audio"), ("audio", "audio"), ("video", "video"), ("video_note", "video"), ("document", "document")):
        media = message.get(field)
        if isinstance(media, dict):
            family = str(media.get("mime_type") or "").partition("/")[0]
            # People can attach a photo or recording "as a file".
            return (family if kind == "document" and family in ("image", "audio", "video") else kind), media
    return "unsupported", None
