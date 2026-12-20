"""Unfinished reports are kept encrypted, because they hold the citizen's words and map pin."""

from __future__ import annotations

import json
from typing import Any

from app.core.config import Settings
from app.db.models import WhatsAppSession
from app.messaging.security import decrypt_text, encrypt_text

_PREFIX = "enc1:"
EMPTY = "{}"


def load_draft(session: WhatsAppSession, settings: Settings) -> dict[str, Any]:
    """Read the draft. A plain draft from before TG-04 is still read, and saved encrypted next time."""
    raw = session.draft_json or EMPTY
    try:
        text = decrypt_text(raw.removeprefix(_PREFIX), settings) if raw.startswith(_PREFIX) else raw
        value = json.loads(text)
    except (ValueError, json.JSONDecodeError):
        return {}  # Unreadable, for example after the key changed. The citizen starts again.
    return value if isinstance(value, dict) else {}


def save_draft(session: WhatsAppSession, draft: dict[str, Any], settings: Settings) -> None:
    # An empty draft stays "{}" so that clean-up can find drafts without decrypting every row.
    session.draft_json = (
        _PREFIX + encrypt_text(json.dumps(draft, ensure_ascii=False), settings) if draft else EMPTY
    )
