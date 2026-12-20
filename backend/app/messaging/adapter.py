"""Channel-neutral replies, and how a sent reply is recorded."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import WhatsAppMessage

CONFIRM_ACTION_PREFIX = "submit_grievance:"
SEND_OUTCOME_UNKNOWN = "Send outcome unknown. Check with the citizen before resending."


@dataclass
class OutboundSendResult:
    wa_message_id: str
    delivery_status: str
    payload: dict[str, Any]
    delivery_error: str | None = None
    message_id: int | None = None
    retryable: bool = False
    retry_after: int | None = None
    unreachable_reason: str | None = None


@dataclass
class OutboundReplySpec:
    message_type: str  # text | interactive_button | interactive_list | image
    body_text: str
    header_text: str | None = None
    footer_text: str | None = None
    buttons: list[tuple[str, str]] = field(default_factory=list)
    list_sections: list[dict[str, Any]] = field(default_factory=list)
    button_rows: list[int] = field(default_factory=list)  # how many buttons in each row; one each by default
    keyboard: str | None = None  # main | location: the keys under the citizen's text box
    media_path: str | None = None
    media_mime: str | None = None
    media_sha256: str | None = None
    grievance_id: int | None = None
    reserved_message_id: int | None = None


def store_outbound(db: Session, spec: OutboundReplySpec, **values: Any) -> WhatsAppMessage:
    if spec.reserved_message_id is None:
        message = WhatsAppMessage(**values)
        db.add(message)
    else:
        reserved = db.get(WhatsAppMessage, spec.reserved_message_id)
        if (
            reserved is None
            or reserved.delivery_status != "queued"
            or reserved.session_id != values["session_id"]
            or reserved.grievance_id != values["grievance_id"]
        ):
            raise RuntimeError("Invalid reserved reply.")
        message = reserved
        for field_name, value in values.items():
            if field_name != "created_at":
                setattr(message, field_name, value)
    db.flush()
    return message
