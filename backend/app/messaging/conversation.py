"""The conversation: what the bot does with each message. Its words are in `texts.py`.

Any question can be asked in the middle of a report. The report waits in the draft, and the answer
offers a button to continue it.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ai.classification_agent import CATEGORY_NAMES
from ai.priority_agent import calculate_priority
from app.ai import civic_ai, hosted_reader
from app.auth.passwords import hash_password
from app.core.config import Settings
from app.db.models import (
    Appeal,
    Attachment,
    Citizen,
    Grievance,
    Organization,
    Ward,
    WhatsAppMessage,
    WhatsAppSession,
    WorkOrder,
)
from app.db.rls import apply_rls_context
from app.jurisdiction.routing import TRIAGE, choose_route
from app.media.validator import MediaValidationError, infer_media_kind, validate_and_sanitize_media
from app.messaging.adapter import CONFIRM_ACTION_PREFIX, OutboundReplySpec, OutboundSendResult
from app.messaging.drafts import load_draft, save_draft
from app.messaging.helplines import CHECKED_ON, CIVIC, EMERGENCY, for_agency, lines
from app.messaging.intake_extractor import (
    classify_bilingual_complaint,
    extract_location_from_text,
    extract_title_and_description,
    resolve_preview_agency,
)
from app.messaging.intents import (
    danger,
    describes_problem,
    detect_language,
    exact_intent,
    phrase_intent,
)
from app.messaging.media_client import MediaDownloadError
from app.messaging.outbox import (
    NOTIFICATION_CATEGORIES,
    is_notification_allowed,
    load_notification_prefs,
    queue_reply,
    save_notification_prefs,
)
from app.messaging.security import encrypt_user_id, telegram_identity_digest, valid_user_id
from app.messaging.texts import (
    AGREE_EN,
    AGREE_KN,
    ASK_AGAIN_AFTER_AGREEING,
    CHOOSE_LANGUAGE,
    PRIORITIES,
    PRIORITY_REASONS,
    WELCOME,
    say,
)
from app.messaging.transcriber import transcribe_media_file
from app.services.grievance_service import (
    GrievanceServiceError,
    add_citizen_evidence,
    category_display,
    create_grievance_record,
    record_citizen_satisfaction,
    reopen_grievance_by_citizen,
    request_citizen_escalation,
    request_staff_help,
    resolve_ward_for_coordinates,
    submit_citizen_appeal,
)
from app.services.grievance_workflow import can_reopen, check_reopen, status_label
from app.services.redaction import SENSITIVE_PII_KINDS, redact_text
from app.telegram.client import download_telegram_media

PRIVACY_VERSION = "telegram-privacy-v2"
_MEDIA_TYPES = ("image", "audio", "video", "document")
_TRACKING_PATTERN = re.compile(r"\bCP-BLR-\d{4}-\d+(?:-[A-Z0-9]+)?\b", re.IGNORECASE)


_INTAKE_STATES = {
    "report_details", "awaiting_location", "awaiting_issue_details", "awaiting_confirmation",
    "awaiting_new_details", "awaiting_category",
}
# The next message goes to the staff or completes a lifecycle action (reopen, escalation, appeal, rating comment).
_SIDE_STATES = {
    "awaiting_reopen_reason",
    "awaiting_help_message",
    "awaiting_evidence",
    "awaiting_escalation_reason",
    "awaiting_appeal_reason",
    "awaiting_rating_comment",
}
# Buttons from before this version are still in citizens' chats.
_OLD_ACTIONS = {
    "menu_report": "report", "menu_track": "status", "menu_reopen": "my_reports", "menu_agencies": "services",
    "open_menu": "home", "cancel_flow": "cancel", "enable_status_updates": "updates_on",
}
_PAGE = 8
_CATEGORY_KN = {
    "roads": "ರಸ್ತೆ", "water": "ನೀರು", "electricity": "ವಿದ್ಯುತ್", "sanitation_drainage": "ಚರಂಡಿ, ನೈರ್ಮಲ್ಯ",
    "street_lights": "ಬೀದಿ ದೀಪ", "waste_management": "ಕಸ, ತ್ಯಾಜ್ಯ", "public_safety": "ಸಾರ್ವಜನಿಕ ಸುರಕ್ಷತೆ",
    "public_health": "ಸಾರ್ವಜನಿಕ ಆರೋಗ್ಯ", "other": "ಇತರೆ",
}

_HAZARD_KN = {
    "live_wire": "ವಿದ್ಯುತ್ ಹರಿಯುವ ತಂತಿ", "fire": "ಬೆಂಕಿ", "structure_collapse": "ಕಟ್ಟಡ ಕುಸಿತ",
    "open_manhole": "ತೆರೆದ ಮ್ಯಾನ್‌ಹೋಲ್", "flooding": "ಪ್ರವಾಹ", "fallen_tree": "ಬಿದ್ದ ಮರ",
    "sewage_overflow": "ಕೊಳಚೆ ನೀರು ಉಕ್ಕುವುದು", "child_at_risk": "ಮಗುವಿಗೆ ಅಪಾಯ",
    "deep_pothole": "ಆಳವಾದ ರಸ್ತೆ ಗುಂಡಿ", "traffic_danger": "ಸಂಚಾರಕ್ಕೆ ಅಪಾಯ",
}



def get_or_create_session(db: Session, *, user_id: str, settings: Settings) -> WhatsAppSession:
    digest = telegram_identity_digest(user_id, settings)
    if db.get_bind().dialect.name == "postgresql":
        # A transaction lock also serializes the first two turns before a session row exists.
        lock_key = int.from_bytes(bytes.fromhex(digest[:16]), "big", signed=True)
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key})
    wa_session = db.scalar(
        select(WhatsAppSession).where(WhatsAppSession.phone_hmac == digest).with_for_update()
    )
    if wa_session is None:
        now = datetime.now(UTC)
        synthetic_email = f"tg_{digest[:16]}@telegram.local"
        citizen = db.scalar(select(Citizen).where(Citizen.email == synthetic_email))
        if citizen is None:
            citizen = Citizen(
                name="Telegram Resident",
                email=synthetic_email,
                phone="Telegram user",
                password_hash=hash_password(f"Tg!{uuid4().hex}2026"),
                preferred_lang="kn",
                consent_version=None,
                consent_granted_at=None,
                is_active=True,
                # People on Telegram are real, including on a development machine.
                is_demo=False,
            )
            db.add(citizen)
            db.flush()

        wa_session = WhatsAppSession(
            channel="telegram",
            phone_hmac=digest,
            masked_phone="Telegram user",
            business_user_id_encrypted=encrypt_user_id(user_id, settings),
            citizen_id=citizen.citizen_id,
            preferred_lang=citizen.preferred_lang,
            current_state="welcome",
            draft_json="{}",
            last_message_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(wa_session)
        db.flush()
    return wa_session


def parse_inbound_message(raw_msg: dict[str, Any]) -> dict[str, Any]:
    """Flatten one message from app.telegram.updates."""
    msg_type = str(raw_msg.get("type") or "text")
    wa_message_id = raw_msg.get("id")

    result: dict[str, Any] = {
        "wa_message_id": wa_message_id,
        "db_message_type": "text",
        "action_id": None,
        "context_id": str((raw_msg.get("context") or {}).get("id") or ""),
        "caption": None,
        "media_id": None,
        "file_size": None,
        "album_more": raw_msg.get("album_more") is True,
        "location_error": False,
        "body_text": "",
        "media_path": None,
        "media_mime": None,
        "media_sha256": None,
        "filename": None,
        "latitude": None,
        "longitude": None,
        "location_name": None,
        "location_address": None,
        "duration_seconds": None,
        "transcript_text": None,
        "transcript_lang": None,
        "transcript_engine": None,
        "media_error": None,
        "album": raw_msg.get("album"),
        "unsupported": False,
        "pii_redacted_kinds": [],
    }

    if msg_type == "text":
        text_obj = raw_msg.get("text") or {}
        cleaned_body, pii_kinds = redact_text(str(text_obj.get("body") or "").strip())
        result["body_text"] = cleaned_body
        result["pii_redacted_kinds"] = pii_kinds
        result["db_message_type"] = "text"
        return result

    if msg_type == "interactive":
        inter = raw_msg.get("interactive") or {}
        itype = str(inter.get("type") or "button_reply")
        if itype == "list_reply":
            reply = inter.get("list_reply") or {}
            result["db_message_type"] = "interactive_list"
        else:
            reply = inter.get("button_reply") or {}
            result["db_message_type"] = "interactive_button"
        result["action_id"] = str(reply.get("id") or "").strip()
        result["body_text"] = str(reply.get("title") or result["action_id"]).strip()
        return result

    if msg_type in _MEDIA_TYPES:
        media_obj = raw_msg.get(msg_type) or {}
        result["db_message_type"] = msg_type
        result["media_path"] = media_obj.get("local_path") or media_obj.get("id")
        result["media_id"] = media_obj.get("id")
        default_mime = {
            "image": "image/png",
            "audio": "audio/ogg",
            "video": "video/mp4",
            "document": "application/pdf",
        }[msg_type]
        result["media_mime"] = media_obj.get("mime_type") or default_mime
        result["media_sha256"] = media_obj.get("sha256")
        filename = media_obj.get("filename")
        result["filename"] = redact_text(Path(filename).name)[0][:255] if isinstance(filename, str) else None
        result["file_size"] = media_obj.get("file_size")
        raw_dur = media_obj.get("duration_seconds")
        if isinstance(raw_dur, int | float) and math.isfinite(raw_dur) and raw_dur > 0:
            result["duration_seconds"] = float(raw_dur)
        caption, caption_pii = redact_text(str(media_obj.get("caption") or "").strip())
        result["caption"] = caption
        if caption_pii:
            result["pii_redacted_kinds"] = list(dict.fromkeys([*result["pii_redacted_kinds"], *caption_pii]))
        if msg_type == "audio":
            dur = media_obj.get("duration_seconds")
            result["body_text"] = f"[Voice note ({result['media_mime']}, {dur or '?'}s)]"
        elif msg_type == "video":
            fname = result["filename"] or "evidence.mp4"
            result["body_text"] = caption or f"[Video evidence attached ({fname})]"
        elif msg_type == "document":
            fname = result["filename"] or "document.pdf"
            result["body_text"] = f"{fname}: {caption}".strip(": ")
        else:
            result["body_text"] = caption or "[Photo evidence attached]"
        return result

    if msg_type == "location":
        loc = raw_msg.get("location") or {}
        result["db_message_type"] = "location"
        lat = loc.get("latitude")
        lon = loc.get("longitude")
        try:
            if lat is None or lon is None or isinstance(lat, bool) or isinstance(lon, bool):
                raise ValueError("Missing coordinates")
            latitude, longitude = float(lat), float(lon)
            if not (
                math.isfinite(latitude) and -90 <= latitude <= 90
                and math.isfinite(longitude) and -180 <= longitude <= 180
            ):
                raise ValueError("Invalid coordinates")
        except (TypeError, ValueError):
            result["location_error"] = True
            return result
        result["latitude"] = latitude
        result["longitude"] = longitude
        result["location_name"] = redact_text(str(loc.get("name") or "").strip())[0][:180] or None
        result["location_address"] = redact_text(str(loc.get("address") or "").strip())[0][:180] or None
        parts = [p for p in (result["location_name"], result["location_address"]) if p]
        coord_label = (
            f"({result['latitude']:.5f}, {result['longitude']:.5f})"
            if result["latitude"] is not None and result["longitude"] is not None
            else ""
        )
        result["body_text"] = " — ".join([p for p in (*parts, coord_label) if p])
        return result

    result["unsupported"] = True
    return result


def _staged_media_path(media_rel_path: str, settings: Settings) -> Path | None:
    upload_root = Path(settings.upload_dir).resolve()
    allowed_parent = (upload_root / "whatsapp_cloud").resolve()
    src = (upload_root / (media_rel_path or "").strip()).resolve()
    if allowed_parent not in src.parents or not src.is_file():
        return None
    return src


def _prepare_grievance_attachment(
    att: dict[str, Any],
    settings: Settings,
) -> dict[str, Any] | None:
    media_rel_path = str(att.get("media_path") or "")
    mime_type = str(att.get("media_mime") or "application/octet-stream")
    src = _staged_media_path(media_rel_path, settings)
    if src is None:
        return None
    raw_bytes = src.read_bytes()
    expected_kind = str(att.get("media_type") or "").strip() or infer_media_kind(
        mime_type=mime_type, filename=att.get("filename") or src.name
    )
    try:
        validated = validate_and_sanitize_media(
            content=raw_bytes,
            expected_media_kind=expected_kind,
            claimed_mime=mime_type,
            filename=str(att.get("filename") or src.name),
            settings=settings,
            inspect_av=False,
        )
    except MediaValidationError:
        return None

    if att.get("media_sha256") and validated.sha256_checksum != att["media_sha256"]:
        return None
    # The protected download route requires a committed attachment row for this path.
    storage_path = src.relative_to(Path(settings.upload_dir).resolve()).as_posix()
    return {
        "storage_path": storage_path,
        "mime_type": validated.mime_type,
        "byte_size": validated.byte_size,
        "sha256_checksum": validated.sha256_checksum,
        "media_kind": validated.media_kind,
        "exif_stripped": validated.exif_stripped,
        "original_filename": Path(str(att.get("filename") or src.name)).name[:255],
        "transcript_text": att.get("transcript_text"),
        "transcript_lang": att.get("transcript_lang"),
        "transcript_engine": att.get("transcript_engine"),
        "duration_seconds": att.get("duration_seconds"),
    }


def process_inbound_message(
    db: Session,
    *,
    raw_message: dict[str, Any],
    settings: Settings,
    http_client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Handle one citizen message and queue the replies. The caller commits both together."""
    parsed = parse_inbound_message(raw_message)
    user_id = raw_message.get("from_user_id")
    wa_message_id = parsed["wa_message_id"]
    if (
        not isinstance(wa_message_id, str)
        or not 0 < len(wa_message_id) <= 128
        or not isinstance(user_id, str) or not valid_user_id(user_id)
    ):
        return {"ignored": True, "outbound": []}

    existing_msg = db.scalar(
        select(WhatsAppMessage).where(WhatsAppMessage.wa_message_id == wa_message_id)
    )
    if existing_msg is not None:
        return {
            "duplicate": True,
            "wa_message_id": wa_message_id,
            "session_id": existing_msg.session_id,
            "outbound": [],
        }

    wa_session = get_or_create_session(db, user_id=user_id, settings=settings)
    now = datetime.now(UTC)
    citizen = db.get(Citizen, wa_session.citizen_id) if wa_session.citizen_id else None
    if citizen is None:
        raise GrievanceServiceError(500, "The linked citizen profile is missing.")
    if not citizen.is_active or citizen.is_erased:
        return {"ignored": True, "outbound": []}
    apply_rls_context(db, role="citizen", user_id=citizen.citizen_id)
    # Before acceptance, retain a deduplication marker rather than complaint content.
    awaiting_privacy = citizen.consent_version != PRIVACY_VERSION
    inbound_row = WhatsAppMessage(
        session_id=wa_session.session_id,
        wa_message_id=wa_message_id,
        direction="inbound",
        message_type=str(parsed["db_message_type"]),
        body_text="" if awaiting_privacy else str(parsed["body_text"]),
        original_text=None if awaiting_privacy else (
            str(parsed["body_text"]) if raw_message.get("type") == "text"
            else parsed.get("caption")
        ),
        payload_json=json.dumps(
            {"location": {"latitude": parsed["latitude"], "longitude": parsed["longitude"],
                           "name": parsed["location_name"], "address": parsed["location_address"]}}
            if parsed["db_message_type"] == "location" and not awaiting_privacy else {},
            ensure_ascii=False,
        ),
        media_path=None if awaiting_privacy else parsed["media_path"],
        media_mime=None if awaiting_privacy else parsed["media_mime"],
        media_sha256=None if awaiting_privacy else parsed["media_sha256"],
        delivery_status="received",
        is_simulated=False,
        created_at=now,
    )
    try:
        with db.begin_nested():
            db.add(inbound_row)
            db.flush()
    except IntegrityError:
        existing_race = db.scalar(
            select(WhatsAppMessage).where(WhatsAppMessage.wa_message_id == wa_message_id)
        )
        if existing_race is None:
            raise
        return {
            "duplicate": True,
            "wa_message_id": wa_message_id,
            "session_id": existing_race.session_id,
            "outbound": [],
        }

    wa_session.last_message_at = now
    if wa_session.bot_unreachable_reason is not None:
        wa_session.bot_unreachable_reason = None
        wa_session.bot_unreachable_at = None

    name = _first_name(raw_message.get("first_name"))
    if awaiting_privacy:
        return _queue_replies(db, wa_session, _before_consent(wa_session, citizen, parsed, name), wa_message_id)

    if parsed["db_message_type"] in _MEDIA_TYPES:
        parsed["media_path"] = None
        if parsed["db_message_type"] == "audio":
            parsed["body_text"] = ""
        try:
            saved_rel, saved_mime, _, saved_sha = download_telegram_media(
                file_id=str(parsed["media_id"] or ""),
                settings=settings,
                expected_media_kind=str(parsed["db_message_type"]),
                fallback_mime=parsed["media_mime"],
                filename_hint=parsed["filename"],
                declared_size=parsed["file_size"],
                http_client=http_client,
            )
            parsed["media_path"] = saved_rel
            parsed["media_mime"] = saved_mime
            parsed["media_sha256"] = saved_sha
        except MediaDownloadError as exc:
            parsed["media_error"] = str(exc)

    # Transcribe inbound voice notes (and optional video audio tracks) locally with zero-cost Whisper
    if parsed["db_message_type"] in ("audio", "video") and parsed["media_path"]:
        local_media = _staged_media_path(str(parsed["media_path"]), settings)
        t_res = transcribe_media_file(
            local_media if local_media is not None else Path("__missing__"),
            settings=settings,
            language_hint=wa_session.preferred_lang,
            duration_hint=parsed.get("duration_seconds"),
        )
        if t_res is not None and t_res.text:
            transcribed, voice_pii = redact_text(t_res.text)
            if voice_pii:
                parsed["pii_redacted_kinds"] = list(
                    dict.fromkeys([*parsed.get("pii_redacted_kinds", []), *voice_pii])
                )
            parsed["transcript_text"] = transcribed
            parsed["transcript_lang"] = t_res.language
            parsed["transcript_engine"] = t_res.engine
            if t_res.duration_seconds is not None:
                parsed["duration_seconds"] = t_res.duration_seconds
            if parsed["db_message_type"] == "audio":
                parsed["body_text"] = transcribed
            elif not parsed["body_text"] or str(parsed["body_text"]).startswith("[Video"):
                parsed["body_text"] = transcribed
            else:
                parsed["body_text"] = f"{parsed['body_text']} | Voice: {transcribed}"

    inbound_row.body_text = str(parsed["body_text"])
    inbound_row.media_path = parsed["media_path"]
    inbound_row.media_mime = parsed["media_mime"]
    inbound_row.media_sha256 = parsed["media_sha256"]

    db.flush()

    turn = Turn(
        db=db, session=wa_session, citizen=citizen, inbound=inbound_row, parsed=parsed, settings=settings,
        name=name, draft=load_draft(wa_session, settings),
    )
    _run(turn)
    sensitive_found = set(parsed.get("pii_redacted_kinds") or ()) & SENSITIVE_PII_KINDS
    if sensitive_found:
        warning = say("privacy_pii_warning", wa_session.preferred_lang)
        if turn.replies:
            turn.replies[0].body_text = f"{turn.replies[0].body_text}{warning}"
        else:
            turn.replies.append(OutboundReplySpec("text", warning.strip()))
    save_draft(wa_session, turn.draft, settings)
    wa_session.updated_at = now
    db.flush()
    return _queue_replies(db, wa_session, turn.replies, wa_message_id)


@dataclass
class Turn:
    """One message from a citizen, and the replies it produces."""

    db: Session
    session: WhatsAppSession
    citizen: Citizen
    inbound: WhatsAppMessage
    parsed: dict[str, Any]
    settings: Settings
    name: str
    draft: dict[str, Any]
    replies: list[OutboundReplySpec] = field(default_factory=list)

    @property
    def lang(self) -> str:
        return "en" if self.session.preferred_lang == "en" else "kn"

    @property
    def text(self) -> str:
        return str(self.parsed["body_text"] or "").strip()

    @property
    def has_report(self) -> bool:
        return any(self.draft.get(part) for part in ("texts", "attachments", "location"))

    def say(self, key: str, **values: object) -> str:
        return say(key, self.lang, **values)

    def button(self, action: str, key: str) -> tuple[str, str]:
        return action, self.say(key)

    def reply(
        self, text: str, *buttons: tuple[str, str], rows: list[int] | None = None, keyboard: str | None = None,
        case: Grievance | None = None,
    ) -> None:
        self.replies.append(OutboundReplySpec(
            message_type="interactive_button" if buttons else "text", body_text=text, buttons=list(buttons),
            button_rows=rows or [], keyboard=keyboard, grievance_id=case.grievance_id if case else None,
        ))

    def answer(self, text: str, *buttons: tuple[str, str], case: Grievance | None = None) -> None:
        """Answer a side question. An unfinished report stays one tap away."""
        if self.has_report:
            buttons = (*buttons, self.button("continue", "b_continue"))
        self.reply(text, *buttons, keyboard=None if buttons else "main", case=case)


def _first_name(value: object) -> str:
    """The name from Telegram, for greeting only. It can hold anything, so keep a short, plain part."""
    text = "".join(c for c in str(value or "") if unicodedata.category(c)[0] in "LMN" or c in " '-")
    word = " ".join(text.split())[:24].strip()
    return f", {word}" if any(c.isalpha() for c in word) else ""


def _before_consent(session: WhatsAppSession, citizen: Citizen, parsed: dict[str, Any], name: str) -> list[OutboundReplySpec]:
    """Nothing except the choice to continue is saved here. The welcome is in both languages."""
    text = str(parsed["body_text"] or "").strip()
    action = str(parsed["action_id"] or "")
    written = text if parsed["db_message_type"] == "text" else str(parsed.get("caption") or "")
    if action in ("accept_kn", "accept_en", "accept_whatsapp_privacy_v1") or (
        written.casefold() in ("consent", "agree", "i agree", "ಒಪ್ಪಿಗೆ", "ಒಪ್ಪುತ್ತೇನೆ")
    ):
        lang = {"accept_kn": "kn", "accept_en": "en"}.get(action) or detect_language(written)
        if written and lang is None:
            lang = "en" if written.isascii() else "kn"
        citizen.consent_version = PRIVACY_VERSION
        citizen.consent_granted_at = datetime.now(UTC)
        citizen.preferred_lang = session.preferred_lang = lang or session.preferred_lang
        session.current_state = "main_menu"
        return [OutboundReplySpec("text", say("agreed", session.preferred_lang, name=name), keyboard="main")]

    specs: list[OutboundReplySpec] = []
    if kind := danger(written):
        specs.append(OutboundReplySpec("text", "\n\n".join(
            say("emergency", lang, extra=say("emergency_power", lang) if kind == "power" else "") for lang in ("kn", "en")
        )))
    body = WELCOME
    intent = exact_intent(written) if written else action
    if intent == "privacy":
        body = f"{say('privacy', 'kn')}\n\n{say('privacy', 'en')}"
    elif intent in ("services", "help") and action:
        specs.append(OutboundReplySpec("text", "\n\n".join(_services_text(lang) for lang in ("kn", "en"))))
    elif not action and intent not in ("home", "report", "help"):
        body += f"\n\n{ASK_AGAIN_AFTER_AGREEING}"
    buttons = [("accept_kn", AGREE_KN), ("accept_en", AGREE_EN)]
    if intent != "privacy":
        buttons.append(("privacy", "ಗೌಪ್ಯತೆ ವಿವರ / Privacy details"))
    specs.append(OutboundReplySpec("interactive_button", body, buttons=buttons))
    return specs


def _run(turn: Turn) -> None:
    parsed, session, draft = turn.parsed, turn.session, turn.draft
    kind = parsed["db_message_type"]
    if parsed["unsupported"]:
        return turn.answer(turn.say("unreadable"))
    if parsed.get("media_error"):
        turn.answer(turn.say("file_problem"))
        if parsed.get("caption") and session.current_state not in _SIDE_STATES:
            parsed["body_text"] = parsed["caption"]
            _continue_report(turn)
        return None
    if parsed["location_error"]:
        return turn.reply(turn.say("pin_not_matched"), keyboard="location")

    action = _OLD_ACTIONS.get(str(parsed["action_id"] or ""), str(parsed["action_id"] or ""))
    written = turn.text if kind == "text" else str(parsed.get("transcript_text") or parsed.get("caption") or "")
    if not action and not session.language_chosen and (heard := detect_language(written)):
        turn.citizen.preferred_lang = session.preferred_lang = heard

    side = session.current_state in _SIDE_STATES
    if not action and (risk := danger(written)) and not draft.get("warned"):
        turn.reply(turn.say("emergency", extra=turn.say("emergency_power") if risk == "power" else ""))
        if risk == "person" and not describes_problem(written):
            if not side:
                return None
        else:
            draft["warned"] = True

    if kind == "text":
        if turn.text.casefold() == "/ai":
            return _act(turn, "hosted_ai")
        tracking = _TRACKING_PATTERN.search(turn.text)
        if tracking and not (side and len(turn.text.split()) > 3):
            case = _own_case(turn, code=tracking.group(0).upper())
            if case and phrase_intent(turn.text) == "proof":
                return _show_photo(turn, case)
            return _show_case(turn, case)
        action = exact_intent(turn.text) or ("" if side else phrase_intent(turn.text) or "")
        if side and action in ("yes", "no", "thanks"):
            action = ""  # These words belong to the citizen's message.
        if action == "services" and describes_problem(turn.text):
            action = ""
        if action == "updates_off" and (side or session.current_state in _INTAKE_STATES) and turn.text.casefold() == "stop":
            action = "cancel"
    if action:
        return _act(turn, action)

    if session.current_state == "awaiting_evidence":
        return _add_evidence(turn)
    if side:
        return _send_to_staff_or_reopen(turn, written)
    replied_case = _staff_message_replied_to(turn)
    if replied_case is not None and written:
        return _ask_staff(turn, replied_case, written)
    if session.current_state in _INTAKE_STATES or kind != "text" or describes_problem(turn.text):
        return _continue_report(turn)
    if len(turn.text.split()) >= 4:
        # Not clearly a problem, so ask once instead of filing something the citizen did not mean.
        draft["pending"] = {"text": turn.text[:1500], "message_id": turn.inbound.message_id}
        return turn.reply(
            turn.say("maybe_report", text=_short(turn.text, 300)),
            turn.button("report_this", "b_report_this"), turn.button("no", "b_not_report"), rows=[2],
        )
    return turn.reply(turn.say("fallback"), keyboard="main")


def _act(turn: Turn, action: str) -> None:
    """Commands, keyboard words and buttons all arrive here as one action."""
    session, draft = turn.session, turn.draft
    state = session.current_state
    name, _, value = action.partition(":")
    case = _own_case(turn, case_id=value) if name in (
        "track_grv", "proof_grv", "start_reopen", "human", "add_evidence",
        "start_escalate", "start_appeal", "ask_rate", "skip_rate_comment",
    ) and value else None

    if name == "hosted_ai":
        if not turn.has_report or state in _SIDE_STATES:
            return turn.answer(turn.say("hosted_ai_start_report"))
        if not hosted_reader.configured(turn.settings):
            return turn.answer(turn.say("hosted_ai_local"))
        offer = draft["hosted_ai_offer"] = uuid4().hex[:10]
        return turn.answer(
            turn.say("hosted_ai_offer"),
            turn.button(f"hosted_ai_yes:{offer}", "b_hosted_ai_yes"),
            turn.button(f"hosted_ai_no:{offer}", "b_hosted_ai_no"),
        )
    if name in ("hosted_ai_yes", "hosted_ai_no"):
        if not turn.has_report or not value or value != draft.get("hosted_ai_offer"):
            return turn.answer(turn.say("hosted_ai_expired"))
        draft.pop("hosted_ai_offer")
        enabled = name == "hosted_ai_yes" and hosted_reader.configured(turn.settings)
        draft["hosted_ai"] = enabled
        return turn.answer(turn.say("hosted_ai_allowed" if enabled else "hosted_ai_local"))

    if name in ("lang_kn", "lang_en"):
        turn.citizen.preferred_lang = session.preferred_lang = name.removeprefix("lang_")
        session.language_chosen = True
        return turn.answer(turn.say("language_set"))
    if name == "language":
        return turn.reply(CHOOSE_LANGUAGE, ("lang_kn", "ಕನ್ನಡ"), ("lang_en", "English"), rows=[2])
    if name == "cancel":
        return _cancel(turn)
    if name == "back":
        return _back(turn)
    if name == "home":
        if turn.has_report:
            return _offer_unfinished(turn)
        _leave_side_step(turn)
        return _home(turn)
    if name == "report":
        _leave_side_step(turn)
        return _offer_unfinished(turn) if turn.has_report else _new_report(turn)
    if name == "restart":
        return _new_report(turn)
    if name == "continue":
        _leave_side_step(turn)
        return _step(turn) if turn.has_report else _home(turn)
    if name == "report_this":
        return _report_pending(turn)
    if name == "thanks":
        return turn.answer(turn.say("thanks"))
    if name == "privacy":
        return turn.answer(turn.say("privacy"))
    if name == "services":
        return turn.answer(_services_text(turn.lang))
    if name == "help":
        buttons = [turn.button("human", "b_human"), turn.button("prefs", "b_prefs"),
                   turn.button("language", "b_language"), turn.button("privacy", "b_privacy")]
        if turn.has_report and hosted_reader.configured(turn.settings):
            buttons.append(turn.button("hosted_ai", "b_hosted_ai_options"))
        return turn.answer(turn.say("help"), *buttons)
    if name == "prefs":
        return _show_preferences(turn)
    if name == "pref_toggle":
        return _toggle_preference(turn, value)
    if name in ("updates_on", "updates_off"):
        session.status_updates_opted_in = name == "updates_on"
        return turn.answer(turn.say(name))
    if name == "updates_no":
        return turn.answer(turn.say("okay"))
    if name in ("status", "my_reports"):
        return _list_cases(turn, every=name == "my_reports", start=int(value) if re.fullmatch(r"\d{1,4}", value) else 0)
    if name == "proof":
        cases = _cases(turn)
        return _show_photo(turn, cases[0]) if len(cases) == 1 else _list_cases(turn, every=False)
    if name == "track_grv":
        return _show_case(turn, case)
    if name == "proof_grv":
        return _show_photo(turn, case) if case else _show_case(turn, None)
    if name == "start_reopen":
        return _ask_reopen_reason(turn, case)
    if name == "escalate":
        return _choose_for_escalation(turn)
    if name == "start_escalate":
        return _ask_escalation_reason(turn, case)
    if name == "appeal":
        return _choose_for_appeal(turn)
    if name == "start_appeal":
        return _ask_appeal_reason(turn, case)
    if name == "rate":
        return _choose_for_rating(turn)
    if name == "ask_rate":
        return _prompt_rating(turn, case)
    if name == "rate_grv":
        return _record_rating_tap(turn, value)
    if name == "skip_rate_comment":
        _leave_side_step(turn)
        return turn.answer(
            turn.say("rating_saved", code=case.tracking_code, rating=case.satisfaction_rating or "")
            if case and case.satisfaction_rating else turn.say("okay"),
            case=case,
        )
    if name == "human":
        return _ask_for_staff(turn, case) if case or not value else _show_case(turn, None)

    if name == "add_evidence":
        return _ask_for_evidence(turn, case)
    if name == "evidence_done":
        about = _own_case(turn, case_id=str(draft.get("about") or ""))
        _leave_side_step(turn)
        return turn.answer(turn.say("evidence_done", code=about.tracking_code) if about else turn.say("okay"))
    if action.startswith(CONFIRM_ACTION_PREFIX) and action != f"{CONFIRM_ACTION_PREFIX}{draft.get('confirmation_code')}":
        filed = turn.db.scalar(select(Grievance).where(
            Grievance.intake_key == _intake_key(session, action.removeprefix(CONFIRM_ACTION_PREFIX)),
            Grievance.citizen_id == turn.citizen.citizen_id,
        ))
        if filed is not None:
            # A second tap on a summary that was already filed.
            return turn.answer(
                turn.say("already_filed", code=filed.tracking_code, status=status_label(filed.status, turn.lang)),
                turn.button(f"track_grv:{filed.grievance_id}", "b_status"), case=filed,
            )

    if state in _INTAKE_STATES and turn.has_report:
        if name in ("use_written_location", "location_unknown") and state == "awaiting_location":
            if not draft.get("location"):
                draft["location"] = {"name": turn.say("location_not_provided")}
            draft["location_confirmed"] = True
            return _step(turn)
        if name == "edit_details":
            session.current_state = "awaiting_new_details"
            return turn.reply(
                turn.say("ask_new_details", details=_short(str(draft.get("description") or "-"), 600)),
                turn.button("back", "key_back"),
            )
        if name == "edit_location":
            draft.pop("location_confirmed", None)
            _stop_old_previews(draft)
            session.current_state = "awaiting_location"
            return turn.reply(turn.say("ask_location"), keyboard="location")
        if name == "edit_type":
            session.current_state = "awaiting_category"
            types = [(f"set_type:{code}", _category_label(code, turn.lang)) for code in CATEGORY_NAMES]
            return turn.reply(turn.say("ask_type"), *types, turn.button("back", "key_back"), rows=[2, 2, 2, 2, 1, 1])
        if name == "set_type" and value in CATEGORY_NAMES:
            draft["predicted_category_code"], draft["type_chosen"] = value, True
            _stop_old_previews(draft)
            return _step(turn)
        if name == "no" and state == "awaiting_confirmation":
            return turn.reply(turn.say("what_change"), *_edit_buttons(turn), rows=[2, 2])
        code = draft.get("confirmation_code")
        if state == "awaiting_confirmation" and code and _next_step(draft) == state and (
            action == f"{CONFIRM_ACTION_PREFIX}{code}"
            # A typed yes counts only after Telegram has delivered the current preview.
            or (name == "yes" and draft.get("confirmation_message_id"))
        ):
            turn.replies.extend(_submit(turn))
            return None
        return _step(turn)  # An old button, or a yes or no to a question that has passed.

    pending = draft.pop("pending", None)
    if name == "yes" and pending:
        draft["pending"] = pending
        return _report_pending(turn)
    if name == "no" and pending:
        return turn.reply(turn.say("okay"), keyboard="main")
    return turn.reply(turn.say("fallback"), keyboard="main")


def _home(turn: Turn) -> None:
    waiting = sum(case.status not in ("Resolved", "Rejected") for case in _cases(turn))
    turn.session.current_state = "main_menu"
    opened = turn.say("home_open_one") if waiting == 1 else turn.say("home_open", count=waiting) if waiting else ""
    turn.reply(turn.say("home", name=turn.name, open=opened), keyboard="main")


def _services_text(lang: str) -> str:
    return say(
        "services", lang, civic=lines(tuple(CIVIC.values()), lang), emergency=lines(EMERGENCY, lang), checked=CHECKED_ON,
    )


def _short(text: str, limit: int) -> str:
    clean = " ".join(text.split())
    return clean if len(clean) <= limit else f"{clean[:limit - 1].rstrip()}…"


# Reporting


def _new_report(turn: Turn) -> None:
    turn.draft.clear()
    turn.draft.update(texts=[], attachments=[], location=None)
    turn.session.current_state = "report_details"
    turn.reply(turn.say("ask_problem"), turn.button("cancel", "key_cancel"))


def _offer_unfinished(turn: Turn) -> None:
    _leave_side_step(turn)
    title = turn.draft.get("title") if turn.draft.get("texts") else None
    turn.reply(
        turn.say("unfinished", title=_short(str(title or _evidence_label(turn.draft, turn.lang)), 120)),
        turn.button("continue", "b_continue"), turn.button("restart", "b_restart"), turn.button("cancel", "key_cancel"),
    )


def _report_pending(turn: Turn) -> None:
    pending = turn.draft.get("pending")
    if not pending:
        return _step(turn) if turn.has_report else _new_report(turn)
    turn.draft.clear()
    turn.parsed.update(db_message_type="text", body_text=pending["text"], action_id=None)
    turn.draft["message_ids"] = [pending["message_id"]]
    return _continue_report(turn)


def _continue_report(turn: Turn) -> None:
    """Add this message to the report, then ask only for what is still missing."""
    draft, parsed = turn.draft, turn.parsed
    state = turn.session.current_state if turn.session.current_state in _INTAKE_STATES else "report_details"
    draft.pop("pending", None)
    media = parsed["db_message_type"] in _MEDIA_TYPES
    had_words = bool(draft.get("texts"))
    if state == "awaiting_new_details" and (parsed.get("transcript_text") or not media) and (
        parsed["db_message_type"] != "location"
    ):
        draft["texts"] = []
    _absorb_intake_turn(
        turn.db, draft=draft, parsed=parsed, state_hint=state, settings=turn.settings,
    )
    draft.setdefault("message_ids", []).append(turn.inbound.message_id)
    _stop_old_previews(draft)
    step = _next_step(draft)
    if parsed["album_more"]:
        if state != "awaiting_new_details":
            turn.session.current_state = step
        return None  # The queued final album item produces the next prompt.
    if step == "awaiting_issue_details" and parsed["db_message_type"] == "audio":
        turn.session.current_state = step
        return turn.reply(turn.say("voice_unclear"), turn.button("cancel", "key_cancel"))
    if step == state == "awaiting_location" and had_words and media:
        return turn.reply(turn.say("added"), keyboard="location")
    return _step(turn)


def _stop_old_previews(draft: dict[str, Any]) -> None:
    draft.pop("confirmation_code", None)
    draft.pop("confirmation_message_id", None)


def _next_step(draft: dict[str, Any]) -> str:
    if not draft.get("texts"):
        return "awaiting_issue_details"
    # A guessed place reaches the wrong agency, so a complaint needs a point inside one ward.
    location = draft.get("location") or {}
    if draft.get("location_confirmed") and location:
        return "awaiting_confirmation"
    if not location.get("ward_id") or location.get("latitude") is None or location.get("longitude") is None:
        return "awaiting_location"
    return "awaiting_confirmation"


def _step(turn: Turn) -> None:
    """Show the question that comes next in this report."""
    draft = turn.draft
    step = turn.session.current_state = _next_step(draft)
    location = draft.get("location") or {}
    if step == "awaiting_issue_details":
        if not turn.has_report:
            return turn.reply(turn.say("ask_problem"), turn.button("cancel", "key_cancel"))
        return turn.reply(turn.say("ask_details", got=_evidence_label(draft, turn.lang)), turn.button("cancel", "key_cancel"))
    if step == "awaiting_location":
        if location.get("ward_conflict"):
            return turn.reply(turn.say("pin_conflicts_with_place"), keyboard="location_review")
        if location.get("latitude") is not None:
            return turn.reply(turn.say("pin_not_matched"), keyboard="location_review")
        if place := _place(location, turn.lang):
            return turn.reply(
                turn.say("ask_pin_for_place", place=place),
                keyboard="location_review",
            )
        return turn.reply(turn.say("ask_location"), keyboard="location")

    code = draft["confirmation_code"] = uuid4().hex[:10]
    draft.pop("confirmation_message_id", None)
    category = str(draft.get("predicted_category_code") or "other")
    category_requires_review = _type_unsure(draft, category)
    ward = turn.db.get(Ward, int(location["ward_id"])) if location.get("ward_id") else None
    if turn.settings.app_env != "test" or draft.get("location_confirmed"):
        route = choose_route(
            turn.db, ward=ward, category=category, description=str(draft.get("description") or ""),
            category_requires_review=category_requires_review,
        )
        agency = route.organization
        office = turn.say("triage_office") if route.unassigned else (
            agency.name_kn if turn.lang == "kn" else agency.name_en
        )
    else:
        agency = resolve_preview_agency(turn.db, category_code=category, ward=ward)
        office = agency.name_kn if turn.lang == "kn" else agency.name_en
    labels = (
        ("ಸಮಸ್ಯೆ", "ವಿಧ", "ಸ್ಥಳ", "ಲಗತ್ತು", "ಕಚೇರಿ") if turn.lang == "kn"
        else ("Problem", "Type", "Location", "Attached", "Office")
    )
    files = draft.get("attachments")
    values = (
        _short(str(draft.get("description") or ""), 700), _category_label(category, turn.lang),
        _place(location, turn.lang), _evidence_label({"attachments": files}, turn.lang) if files else "",
        office,
    )
    summary = "\n".join(f"{label}: {text}" for label, text in zip(labels, values, strict=True) if text)
    image_reading = draft.get("image_reading") or {}
    if observation := image_reading.get(f"description_{turn.lang}"):
        summary += "\n" + turn.say("ai_image_observation", observation=_short(observation, 160))
    if any(attachment.get("transcript_text") for attachment in files or []):
        summary += "\n" + turn.say("review_voice_transcript")
    summary += "\n" + _priority_line(draft, category, turn.lang)
    if category_requires_review:
        summary += "\n" + turn.say("type_check")
    turn.reply(
        turn.say("confirm", summary=summary, hint="" if files else turn.say("photo_hint")),
        turn.button(f"{CONFIRM_ACTION_PREFIX}{code}", "b_submit"), *_edit_buttons(turn), rows=[1, 2, 2],
    )


def _priority_line(draft: dict[str, Any], category: str, lang: str) -> str:
    """The priority the service will set, worked out the same way, so the citizen sees it before filing."""
    description = str(draft.get("description") or " ".join(draft.get("texts") or []))
    result = calculate_priority("", description, category_display(category))
    index = 0 if lang == "kn" else 1
    recommendation, reason_value, hazard = _suggest_priority(draft, result)
    priority = PRIORITIES.get(recommendation, (recommendation,) * 2)[index]
    reason = (
        say(
            "ai_hazard_review", lang,
            hazard=_HAZARD_KN.get(hazard, hazard.replace("_", " ")) if lang == "kn" else hazard.replace("_", " "),
        ) if hazard else PRIORITY_REASONS.get(reason_value, (reason_value,) * 2)[index]
    )
    return say("priority_line", lang, priority=priority, reason=reason)


def _suggest_priority(draft: dict[str, Any], result: dict[str, Any]) -> tuple[str, str, str | None]:
    classification = draft.get("classification") or {}
    image = draft.get("image_reading") or {}
    hazards = dict.fromkeys(image.get("hazards") or [], "photo or video frame")
    hazards.update(dict.fromkeys(classification.get("hazards") or [], "complaint text"))
    return civic_ai.raise_priority(str(result["priority"]), str(result["reason"]), hazards)


def _type_unsure(draft: dict[str, Any], category: str) -> bool:
    if draft.get("type_chosen"):
        return False
    confidence = draft.get("predicted_confidence")
    return category == "other" or confidence is None or float(confidence) < 0.60


def _intake_key(session: WhatsAppSession, code: str) -> str:
    return f"tg:{session.session_id}:{code}"


def _edit_buttons(turn: Turn) -> tuple[tuple[str, str], ...]:
    return (
        turn.button("edit_details", "b_edit_details"), turn.button("edit_location", "b_edit_location"),
        turn.button("edit_type", "b_edit_type"), turn.button("cancel", "key_cancel"),
    )


def _leave_side_step(turn: Turn) -> None:
    turn.draft.pop("about", None)
    if turn.session.current_state in _SIDE_STATES:
        turn.session.current_state = _next_step(turn.draft) if turn.has_report else "main_menu"


def _cancel(turn: Turn) -> None:
    if turn.session.current_state in _SIDE_STATES:
        _leave_side_step(turn)
        return turn.answer(turn.say("cancelled_step"))
    if turn.session.current_state in _INTAKE_STATES or turn.draft.get("pending"):
        turn.draft.clear()
        turn.session.current_state = "main_menu"
        return turn.reply(turn.say("cancelled"), keyboard="main")
    return turn.reply(turn.say("nothing_to_cancel"), keyboard="main")


def _back(turn: Turn) -> None:
    state = turn.session.current_state
    if state in _SIDE_STATES or not turn.has_report:
        _leave_side_step(turn)
        turn.draft.clear() if not turn.has_report else None
        return _step(turn) if turn.has_report else _home(turn)
    if state == "awaiting_location" and _next_step(turn.draft) == state:
        return _act(turn, "edit_details")
    if state == "awaiting_confirmation":
        return _act(turn, "edit_location")
    return _step(turn)


# Complaints


def _cases(turn: Turn) -> list[Grievance]:
    """The citizen's own complaints, open ones first."""
    apply_rls_context(turn.db, role="citizen", user_id=turn.citizen.citizen_id)
    rows = turn.db.scalars(
        select(Grievance).where(Grievance.citizen_id == turn.citizen.citizen_id).order_by(Grievance.grievance_id.desc())
    ).all()
    return sorted(rows, key=lambda case: case.status in ("Resolved", "Rejected"))


def _own_case(turn: Turn, *, code: str | None = None, case_id: str = "") -> Grievance | None:
    query = select(Grievance).where(Grievance.citizen_id == turn.citizen.citizen_id)
    if code:
        return turn.db.scalar(query.where(Grievance.tracking_code == code))
    return turn.db.scalar(query.where(Grievance.grievance_id == int(case_id))) if re.fullmatch(r"\d{1,9}", case_id) else None


def _list_cases(turn: Turn, *, every: bool, start: int = 0) -> None:
    cases = _cases(turn)
    if not cases:
        return turn.answer(turn.say("no_complaints"))
    if len(cases) == 1 and not every:
        return _show_case(turn, cases[0])
    page = cases[start:start + _PAGE] or cases[:_PAGE]
    buttons = [(f"track_grv:{case.grievance_id}", _case_label(case, turn.lang)) for case in page]
    if start + _PAGE < len(cases):
        buttons.append(turn.button(f"{'my_reports' if every else 'status'}:{start + _PAGE}", "b_older"))
    waiting = sum(case.status not in ("Resolved", "Rejected") for case in cases)
    text = turn.say("my_reports", count=len(cases), open=waiting) if every else turn.say("choose_status")
    return turn.answer(text, *buttons)


def _case_label(case: Grievance, lang: str) -> str:
    return _short(f"{case.tracking_code.rsplit('-', 1)[-1]} · {status_label(case.status, lang)} · {case.title}", 60)


def _case_place(turn: Turn, case: Grievance) -> str:
    """The ward in the citizen's language; the stored text only when there is no ward."""
    ward = turn.db.get(Ward, case.ward_id) if case.ward_id else None
    if ward is None:
        return case.location_text or ""
    return _place({"ward_name_en": ward.name_en, "ward_name_kn": ward.name_kn, "ward_number": ward.ward_number}, turn.lang)


def _show_case(turn: Turn, case: Grievance | None) -> None:
    if case is None:
        return turn.answer(turn.say("not_found"), turn.button("my_reports", "key_my"))
    turn.session.active_grievance_id = turn.inbound.grievance_id = case.grievance_id
    agency = turn.db.get(Organization, case.org_id)
    updated = case.updated_at.replace(tzinfo=UTC) if case.updated_at.tzinfo is None else case.updated_at
    text = turn.say(
        "tracking", title=_short(case.title, 110), code=case.tracking_code, status=status_label(case.status, turn.lang),
        place=_case_place(turn, case), updated=updated.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d-%m-%Y"),
        agency=(agency.name_kn if turn.lang == "kn" else agency.name_en) if agency else "",
    )
    if case.sla_due_at is not None and case.status not in ("Resolved", "Rejected"):
        due = case.sla_due_at.replace(tzinfo=UTC) if case.sla_due_at.tzinfo is None else case.sla_due_at
        text += turn.say("tracking_sla", due=due.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d-%m-%Y %H:%M IST"))
    caller_scope = turn.db.info.get("rls_context") or {"role": "citizen", "user_id": turn.citizen.citizen_id}
    apply_rls_context(turn.db, role="system_migration")
    latest_wo = turn.db.scalar(
        select(WorkOrder).where(WorkOrder.grievance_id == case.grievance_id)
        .order_by(WorkOrder.work_order_id.desc()).limit(1)
    )
    latest_appeal = turn.db.scalar(
        select(Appeal).where(Appeal.grievance_id == case.grievance_id)
        .order_by(Appeal.appeal_id.desc()).limit(1)
    )
    open_escalation = turn.db.scalar(
        select(Appeal.appeal_id).where(
            Appeal.grievance_id == case.grievance_id,
            Appeal.appeal_type == "escalation",
            Appeal.status.in_(("open", "under_review")),
        ).limit(1)
    )
    open_rejection_appeal = turn.db.scalar(
        select(Appeal.appeal_id).where(
            Appeal.grievance_id == case.grievance_id,
            Appeal.appeal_type == "rejection_review",
            Appeal.status.in_(("open", "under_review")),
        ).limit(1)
    )
    apply_rls_context(turn.db, **caller_scope)
    if latest_wo is not None:
        text += turn.say(
            "tracking_work_order",
            title=_short(latest_wo.title, 60),
            status=latest_wo.status.replace("_", " "),
        )
    if latest_appeal is not None:
        text += turn.say(
            "tracking_appeal",
            appeal_type=latest_appeal.appeal_type.replace("_", " "),
            status=latest_appeal.status.replace("_", " "),
        )
    if case.status == "Resolved":
        if case.satisfaction_rating is not None:
            text += turn.say("tracking_rating", rating=case.satisfaction_rating)
        else:
            text += turn.say("tracking_unrated")
    buttons = []
    if note := _resolution_summary(case, turn.lang):
        text += turn.say("repair_note", note=note)
        buttons.append(turn.button(f"proof_grv:{case.grievance_id}", "b_photo"))
    if case.status == "Resolved" and case.satisfaction_rating is None:
        buttons.append(turn.button(f"ask_rate:{case.grievance_id}", "b_rate"))
    if can_reopen(case):
        buttons.append(turn.button(f"start_reopen:{case.grievance_id}", "b_reopen"))
    if case.status not in ("Resolved", "Rejected", "Closed"):
        buttons.append(turn.button(f"add_evidence:{case.grievance_id}", "b_add_evidence"))
        if open_escalation is None:
            buttons.append(turn.button(f"start_escalate:{case.grievance_id}", "b_escalate"))
    if case.status == "Rejected" and open_rejection_appeal is None:
        buttons.append(turn.button(f"start_appeal:{case.grievance_id}", "b_appeal"))
    buttons.append(turn.button(f"human:{case.grievance_id}", "b_human"))
    return turn.answer(text, *buttons, case=case)


def _show_photo(turn: Turn, case: Grievance) -> None:
    turn.inbound.grievance_id = case.grievance_id
    turn.replies.append(_resolution_proof(turn.db, case, turn.lang))


def _ask_reopen_reason(turn: Turn, case: Grievance | None) -> None:
    if case is None:
        return _show_case(turn, None)
    try:
        check_reopen(case)
    except GrievanceServiceError as exc:
        # An old message can still show the button after the complaint can no longer be reopened.
        return turn.answer(exc.detail_kn if turn.lang == "kn" else exc.detail, case=case)
    turn.session.active_grievance_id = turn.draft["about"] = case.grievance_id
    turn.session.current_state = "awaiting_reopen_reason"
    return turn.reply(
        turn.say("ask_reopen_reason", code=case.tracking_code), turn.button("cancel", "key_cancel"), case=case,
    )


def _ask_for_evidence(turn: Turn, case: Grievance | None) -> None:
    if case is None or case.status in ("Resolved", "Rejected", "Closed"):
        return _show_case(turn, case)
    turn.draft["about"] = turn.session.active_grievance_id = case.grievance_id
    turn.session.current_state = "awaiting_evidence"
    return turn.reply(
        turn.say("ask_evidence", code=case.tracking_code), turn.button("evidence_done", "b_done"), case=case,
    )


def _add_evidence(turn: Turn) -> None:
    """Media sent after "Add photo or voice note" goes to that complaint, through the grievance service."""
    parsed = turn.parsed
    case = _own_case(turn, case_id=str(turn.draft.get("about") or ""))
    if case is None or case.status in ("Resolved", "Rejected", "Closed"):
        _leave_side_step(turn)
        return _show_case(turn, case)
    done = turn.button("evidence_done", "b_done")
    if parsed["db_message_type"] not in ("image", "video", "audio", "document") or not parsed.get("media_path"):
        return turn.reply(turn.say("evidence_media_only"), done, case=case)
    prepared = _prepare_grievance_attachment({
        "media_path": parsed["media_path"], "media_mime": parsed["media_mime"],
        "media_sha256": parsed["media_sha256"], "media_type": parsed["db_message_type"],
        "filename": parsed["filename"], "transcript_text": parsed.get("transcript_text"),
        "transcript_lang": parsed.get("transcript_lang"), "transcript_engine": parsed.get("transcript_engine"),
        "duration_seconds": parsed.get("duration_seconds"),
    }, turn.settings)
    if prepared is None:
        return turn.reply(turn.say("file_problem"), done, case=case)
    added = add_citizen_evidence(
        turn.db, citizen=turn.citizen, grievance=case, attachments_meta=[prepared], channel=turn.session.channel,
    )
    turn.inbound.grievance_id = case.grievance_id
    album = parsed.get("album")
    if album and turn.draft.get("album") == album:
        return None  # One answer for a whole album.
    turn.draft["album"] = album
    key = "evidence_added" if added else "evidence_same"
    return turn.reply(turn.say(key, code=case.tracking_code), done, case=case)


def _ask_for_staff(turn: Turn, case: Grievance | None) -> None:
    cases = [case] if case else _cases(turn)
    if not cases:
        return turn.answer(turn.say("human_none", numbers=lines(tuple(CIVIC.values()), turn.lang)))
    if len(cases) > 1:
        return turn.answer(turn.say("human_choose"), *(
            (f"human:{row.grievance_id}", _case_label(row, turn.lang)) for row in cases[:_PAGE]
        ))
    turn.draft["about"] = cases[0].grievance_id
    turn.session.current_state = "awaiting_help_message"
    return turn.reply(
        turn.say("human_write", code=cases[0].tracking_code), turn.button("cancel", "key_cancel"), case=cases[0],
    )


def _show_preferences(turn: Turn) -> None:
    prefs = load_notification_prefs(turn.session)
    master = turn.say("pref_on" if turn.session.status_updates_opted_in else "pref_off")
    buttons = [
        (
            "updates_off" if turn.session.status_updates_opted_in else "updates_on",
            turn.say("b_updates_off" if turn.session.status_updates_opted_in else "b_updates_on"),
        )
    ]
    for category in NOTIFICATION_CATEGORIES:
        state_txt = turn.say("pref_on" if prefs.get(category, True) else "pref_off")
        buttons.append((f"pref_toggle:{category}", f"{turn.say(f'pref_{category}')}: {state_txt}"))
    return turn.answer(turn.say("prefs_title", master=master), *buttons)


def _toggle_preference(turn: Turn, category: str) -> None:
    if category in NOTIFICATION_CATEGORIES:
        prefs = load_notification_prefs(turn.session)
        prefs[category] = not prefs.get(category, True)
        save_notification_prefs(turn.session, prefs)
    return _show_preferences(turn)


def _choose_for_escalation(turn: Turn) -> None:
    eligible = [row for row in _cases(turn) if row.status not in ("Resolved", "Rejected", "Closed")]
    if not eligible:
        return turn.answer(turn.say("escalate_none"))
    if len(eligible) == 1:
        return _ask_escalation_reason(turn, eligible[0])
    return turn.answer(
        turn.say("escalate_choose"),
        *((f"start_escalate:{row.grievance_id}", _case_label(row, turn.lang)) for row in eligible[:_PAGE]),
    )


def _ask_escalation_reason(turn: Turn, case: Grievance | None) -> None:
    if case is None:
        return _show_case(turn, None)
    if case.status in ("Resolved", "Rejected", "Closed"):
        return _show_case(turn, case)
    turn.session.active_grievance_id = turn.draft["about"] = case.grievance_id
    turn.session.current_state = "awaiting_escalation_reason"
    return turn.reply(
        turn.say("ask_escalation_reason", code=case.tracking_code),
        turn.button("cancel", "key_cancel"),
        case=case,
    )


def _choose_for_appeal(turn: Turn) -> None:
    eligible = [row for row in _cases(turn) if row.status == "Rejected" or can_reopen(row)]
    if not eligible:
        return turn.answer(turn.say("appeal_none"))
    if len(eligible) == 1:
        case = eligible[0]
        return _ask_appeal_reason(turn, case) if case.status == "Rejected" else _ask_reopen_reason(turn, case)
    return turn.answer(
        turn.say("appeal_choose"),
        *(
            (
                f"{'start_appeal' if row.status == 'Rejected' else 'start_reopen'}:{row.grievance_id}",
                _case_label(row, turn.lang),
            )
            for row in eligible[:_PAGE]
        ),
    )


def _ask_appeal_reason(turn: Turn, case: Grievance | None) -> None:
    if case is None:
        return _show_case(turn, None)
    if case.status != "Rejected":
        return _ask_reopen_reason(turn, case) if can_reopen(case) else _ask_escalation_reason(turn, case)
    turn.session.active_grievance_id = turn.draft["about"] = case.grievance_id
    turn.session.current_state = "awaiting_appeal_reason"
    return turn.reply(
        turn.say("ask_appeal_reason", code=case.tracking_code),
        turn.button("cancel", "key_cancel"),
        case=case,
    )


def _choose_for_rating(turn: Turn) -> None:
    eligible = [row for row in _cases(turn) if row.status == "Resolved"]
    if not eligible:
        return turn.answer(turn.say("rate_none"))
    if len(eligible) == 1:
        return _prompt_rating(turn, eligible[0])
    return turn.answer(
        turn.say("rate_choose"),
        *((f"ask_rate:{row.grievance_id}", _case_label(row, turn.lang)) for row in eligible[:_PAGE]),
    )


def _prompt_rating(turn: Turn, case: Grievance | None) -> None:
    if case is None:
        return _show_case(turn, None)
    if case.status != "Resolved":
        return _show_case(turn, case)
    stars = [(f"rate_grv:{case.grievance_id}:{n}", f"{n} ★") for n in range(1, 6)]
    return turn.reply(turn.say("ask_rating", code=case.tracking_code), *stars, rows=[5], case=case)


def _record_rating_tap(turn: Turn, value: str) -> None:
    gid_s, _, score_s = value.partition(":")
    case = _own_case(turn, case_id=gid_s)
    if case is None or not score_s.isdigit():
        return _show_case(turn, case)
    try:
        saved = record_citizen_satisfaction(
            turn.db,
            citizen=turn.citizen,
            grievance=case,
            rating=int(score_s),
            channel=turn.session.channel,
        )
    except GrievanceServiceError as exc:
        return turn.answer(exc.detail_kn if turn.lang == "kn" else exc.detail, case=case)
    turn.inbound.grievance_id = case.grievance_id
    turn.session.active_grievance_id = turn.draft["about"] = case.grievance_id
    turn.draft["rating_score"] = saved["satisfaction_rating"]
    turn.session.current_state = "awaiting_rating_comment"
    return turn.reply(
        turn.say("ask_rating_comment", code=case.tracking_code, rating=saved["satisfaction_rating"]),
        turn.button(f"skip_rate_comment:{case.grievance_id}", "b_skip_comment"),
        case=case,
    )


def _send_to_staff_or_reopen(turn: Turn, written: str) -> None:
    state = turn.session.current_state
    about = turn.draft.get("about") or turn.draft.get("reopen_grievance_id") or turn.session.active_grievance_id
    case = _own_case(turn, case_id=str(about or ""))
    if case is None:
        _leave_side_step(turn)
        return _show_case(turn, None)
    if not written or turn.parsed["db_message_type"] not in ("text", "audio"):
        return turn.reply(turn.say("human_text_only"), turn.button("cancel", "key_cancel"), case=case)
    if state == "awaiting_help_message":
        _leave_side_step(turn)
        return _ask_staff(turn, case, written)
    if state == "awaiting_rating_comment":
        score = int(turn.draft.get("rating_score") or case.satisfaction_rating or 0)
        if 1 <= score <= 5:
            try:
                record_citizen_satisfaction(
                    turn.db,
                    citizen=turn.citizen,
                    grievance=case,
                    rating=score,
                    comment=written,
                    channel=turn.session.channel,
                )
            except GrievanceServiceError as exc:
                _leave_side_step(turn)
                return turn.reply(exc.detail_kn if turn.lang == "kn" else exc.detail, case=case)
        _leave_side_step(turn)
        turn.inbound.grievance_id = case.grievance_id
        return turn.answer(turn.say("rating_saved", code=case.tracking_code, rating=score), case=case)
    if state == "awaiting_escalation_reason":
        try:
            res = request_citizen_escalation(
                turn.db, citizen=turn.citizen, grievance=case, reason=written, channel=turn.session.channel
            )
        except GrievanceServiceError as exc:
            if exc.status_code == 409:
                _leave_side_step(turn)
            return turn.reply(exc.detail_kn if turn.lang == "kn" else exc.detail, case=case)
        _leave_side_step(turn)
        turn.inbound.grievance_id = case.grievance_id
        return turn.answer(
            turn.say("escalated", code=case.tracking_code, level=res["escalation_level"]), case=case
        )
    if state == "awaiting_appeal_reason":
        try:
            res = submit_citizen_appeal(
                turn.db,
                citizen=turn.citizen,
                grievance=case,
                appeal_type="rejection_review",
                reason=written,
                channel=turn.session.channel,
            )
        except GrievanceServiceError as exc:
            if exc.status_code == 409:
                _leave_side_step(turn)
            return turn.reply(exc.detail_kn if turn.lang == "kn" else exc.detail, case=case)
        _leave_side_step(turn)
        turn.inbound.grievance_id = case.grievance_id
        return turn.answer(
            turn.say("appeal_submitted", code=case.tracking_code, appeal_id=res["appeal_id"]), case=case
        )
    try:
        reopen_grievance_by_citizen(
            turn.db, citizen=turn.citizen, grievance=case, reason=written, channel=turn.session.channel,
        )
    except GrievanceServiceError as exc:
        if not can_reopen(case):
            _leave_side_step(turn)
        return turn.reply(exc.detail_kn if turn.lang == "kn" else exc.detail)
    _leave_side_step(turn)
    turn.inbound.grievance_id = case.grievance_id
    return turn.answer(turn.say("reopened", code=case.tracking_code), case=case)


def _ask_staff(turn: Turn, case: Grievance, message: str) -> None:
    request_staff_help(turn.db, citizen=turn.citizen, grievance=case, channel=turn.session.channel)
    turn.inbound.grievance_id = case.grievance_id
    agency = turn.db.get(Organization, case.org_id)
    number = for_agency(agency.code) if agency else None
    turn.answer(turn.say(
        "human_sent", code=case.tracking_code, number=number.number if number else CIVIC["GBA"].number,
    ), case=case)


def _staff_message_replied_to(turn: Turn) -> Grievance | None:
    """Telegram's own Reply on a message from the staff is an answer to the staff."""
    if not turn.parsed["context_id"]:
        return None
    case_id = turn.db.scalar(select(WhatsAppMessage.grievance_id).where(
        WhatsAppMessage.session_id == turn.session.session_id,
        WhatsAppMessage.wa_message_id == turn.parsed["context_id"],
        WhatsAppMessage.officer_request_key.is_not(None),
    ))
    return _own_case(turn, case_id=str(case_id or ""))


def _category_label(code: str, lang: str) -> str:
    return _CATEGORY_KN.get(code, category_display(code)) if lang == "kn" else category_display(code)


def _place(location: dict[str, Any], lang: str) -> str:
    written = str(location.get("address") or location.get("name") or "").strip()
    if not location.get("ward_name_en"):
        if location.get("latitude") is not None and location.get("longitude") is not None:
            return written or say("location_pin_pending", lang)
        return written
    ward = location["ward_name_kn"] if lang == "kn" else location["ward_name_en"]
    ward_text = f"{ward} ({'ವಾರ್ಡ್' if lang == 'kn' else 'Ward'} {location.get('ward_number')})"
    return f"{written}, {ward_text}" if written and str(location["ward_name_en"]).lower() not in written.lower() else ward_text


def _evidence_label(draft: dict[str, Any], lang: str) -> str:
    names = {
        "image": ("ಚಿತ್ರ", "photo"), "audio": ("ಧ್ವನಿ ಸಂದೇಶ", "voice note"),
        "video": ("ವೀಡಿಯೊ", "video"), "document": ("ದಾಖಲೆ", "document"),
    }
    kinds = [str(item.get("media_type")) for item in draft.get("attachments") or []]
    parts = [
        f"{kinds.count(kind)} {words[0] if lang == 'kn' else words[1] + ('s' if kinds.count(kind) > 1 else '')}"
        if kinds.count(kind) > 1 else words[0 if lang == "kn" else 1]
        for kind, words in names.items() if kind in kinds
    ]
    if draft.get("location"):
        parts.append("ಸ್ಥಳ" if lang == "kn" else "location")
    return ", ".join(parts)


def _resolution_summary(grv: Grievance, lang: str) -> str | None:
    if grv.status not in ("Pending Verification", "Resolved"):
        return None
    return grv.resolution_summary_kn if lang == "kn" else grv.resolution_summary_en


def _resolution_proof(db: Session, grv: Grievance, lang: str) -> OutboundReplySpec:
    summary = _resolution_summary(grv, lang)
    if summary:
        # The grievance lookup has already enforced ownership. Attachment RLS is staff-only.
        caller_scope = db.info.get("rls_context") or {"role": "citizen", "user_id": grv.citizen_id}
        apply_rls_context(db, role="system_migration")
        image = db.scalar(select(Attachment).where(
            Attachment.grievance_id == grv.grievance_id,
            Attachment.org_id == grv.org_id,
            Attachment.stage == "approved_resolution",
            Attachment.uploaded_by_type == "officer",
            Attachment.media_kind == "image",
        ).order_by(Attachment.attachment_id.desc()).limit(1))
        apply_rls_context(db, **caller_scope)
        if image is not None:
            return OutboundReplySpec(
                message_type="image", body_text=f"{grv.tracking_code}\n{summary}",
                buttons=[(f"start_reopen:{grv.grievance_id}", say("b_reopen", lang))] if can_reopen(grv) else [],
                grievance_id=grv.grievance_id, media_path=image.storage_path,
                media_mime=image.mime_type, media_sha256=image.sha256_checksum,
            )
    return OutboundReplySpec("text", say("no_photo", lang), grievance_id=grv.grievance_id)


def _location_dict_from_text(
    db: Session,
    text: str,
    *,
    allow_unmatched_short_reply: bool,
) -> dict[str, Any] | None:
    loc_text, ward = extract_location_from_text(
        db, text, allow_unmatched_short_reply=allow_unmatched_short_reply
    )
    if ward is None and not loc_text:
        return None
    org = db.get(Organization, ward.org_id) if ward is not None else None
    resolved_label = loc_text or (f"Ward {ward.ward_number}: {ward.name_en}" if ward else None)
    return {
        "latitude": None,
        "longitude": None,
        "name": resolved_label,
        "address": resolved_label,
        "ward_id": ward.ward_id if ward else None,
        "ward_number": ward.ward_number if ward else None,
        "ward_name_en": ward.name_en if ward else None,
        "ward_name_kn": ward.name_kn if ward else None,
        "org_code": org.code if org else None,
        "org_name_en": org.name_en if org else None,
    }


def _consider_written_location(db: Session, draft: dict[str, Any], text: str) -> None:
    location = draft.get("location")
    if location and (location.get("latitude") is None or location.get("written_ward_id")):
        return
    written = _location_dict_from_text(db, text, allow_unmatched_short_reply=False)
    if written is None:
        return
    if location is None:
        draft["location"] = written
    elif location.get("ward_id") and written.get("ward_id"):
        location["written_ward_id"] = written["ward_id"]
        if location["ward_id"] != written["ward_id"]:
            location["address"] = written["address"]
            location["ward_conflict"] = True
            for field in ("ward_id", "ward_number", "ward_name_en", "ward_name_kn", "org_code", "org_name_en"):
                location[field] = None
        elif not location.get("address") and not location.get("name"):
            location["address"] = written["address"]


def _absorb_intake_turn(
    db: Session,
    *,
    draft: dict[str, Any],
    parsed: dict[str, Any],
    state_hint: str = "report_details",
    settings: Settings | None = None,
) -> None:
    texts: list[str] = list(draft.get("texts") or [])
    attachments: list[dict[str, Any]] = list(draft.get("attachments") or [])

    if parsed["db_message_type"] in ("image", "audio", "video", "document") and parsed["media_path"]:
        sha = parsed.get("media_sha256")
        path_val = str(parsed["media_path"])
        already = any(
            (sha and a.get("media_sha256") == sha) or a.get("media_path") == path_val
            for a in attachments
        )
        if not already:
            attachments.append(
                {
                    "media_path": path_val,
                    "media_mime": parsed["media_mime"],
                    "media_sha256": sha,
                    "media_type": parsed["db_message_type"],
                    "filename": parsed["filename"],
                    "transcript_text": parsed.get("transcript_text"),
                    "transcript_lang": parsed.get("transcript_lang"),
                    "transcript_engine": parsed.get("transcript_engine"),
                    "duration_seconds": parsed.get("duration_seconds"),
                }
            )
        if not already and settings is not None and not draft.get("image_reading"):
            image = civic_ai.read_evidence_image(
                path_val, parsed["db_message_type"], settings, hosted=draft.get("hosted_ai") is True,
            )
            if image is not None and image.is_civic_problem:
                draft["image_reading"] = {
                    "category": image.category, "hazards": list(image.hazards), "engine": image.engine,
                    "description_en": image.description_en, "description_kn": image.description_kn,
                }
        for content in (parsed.get("caption"), parsed.get("transcript_text")):
            if content and content not in texts:
                texts.append(content)
        if parsed.get("caption"):
            _consider_written_location(db, draft, parsed["caption"])
    elif parsed["db_message_type"] == "location":
        draft.pop("location_confirmed", None)
        lat = parsed["latitude"]
        lon = parsed["longitude"]
        ward: Ward | None = None
        org: Organization | None = None
        if lat is not None and lon is not None:
            ward = resolve_ward_for_coordinates(
                db, latitude=float(lat), longitude=float(lon),
                require_unique=True,
            )
            if ward is not None:
                org = db.get(Organization, ward.org_id)
        # Keep the street or landmark the citizen wrote, because the pin only gives the ward.
        before = draft.get("location") or {}
        written = before.get("address") if before.get("latitude") is None or before.get("ward_conflict") else None
        written_ward_id = before.get("written_ward_id", before.get("ward_id")) if written else None
        ward_conflict = bool(ward is not None and written_ward_id is not None and ward.ward_id != written_ward_id)
        if ward_conflict:
            ward, org = None, None
        draft["location"] = {
            "latitude": lat,
            "longitude": lon,
            "name": parsed["location_name"],
            "address": written if ward_conflict else (
                parsed["location_address"] or (None if parsed["location_name"] else written)
            ),
            "ward_id": ward.ward_id if ward else None,
            "ward_number": ward.ward_number if ward else None,
            "ward_name_en": ward.name_en if ward else None,
            "ward_name_kn": ward.name_kn if ward else None,
            "org_code": org.code if org else None,
            "org_name_en": org.name_en if org else None,
            "written_ward_id": written_ward_id,
            "ward_conflict": ward_conflict,
        }
    elif parsed["body_text"]:
        msg_text = str(parsed["body_text"]).strip()
        if state_hint == "awaiting_location" and draft.get("texts"):
            ext_loc = _location_dict_from_text(
                db, msg_text, allow_unmatched_short_reply=True
            )
            existing_pin = draft.get("location") or {}
            if (ext_loc is not None or not describes_problem(msg_text)) and (
                existing_pin.get("latitude") is not None and existing_pin.get("longitude") is not None
                and not existing_pin.get("ward_id")
            ):
                # A landmark can help staff review an unmatched pin without replacing or routing it.
                existing_pin["address"] = msg_text[:180]
                existing_pin["written_ward_id"] = (ext_loc or {}).get("ward_id")
            elif ext_loc is not None:
                draft["location"] = ext_loc
            elif describes_problem(msg_text):
                texts.append(msg_text)
            else:
                draft["location"] = {
                    "latitude": None,
                    "longitude": None,
                    "name": msg_text[:180],
                    "address": msg_text[:180],
                    "ward_id": None,
                    "ward_number": None,
                    "ward_name_en": None,
                    "ward_name_kn": None,
                    "org_code": None,
                    "org_name_en": None,
                }
        else:
            if msg_text not in texts:
                texts.append(msg_text)
            _consider_written_location(db, draft, msg_text)

    draft["texts"] = texts
    draft["attachments"] = attachments
    combined = " ".join(texts).strip()
    if combined:
        if draft.get("classification_input") != combined:
            draft["classification"] = classify_bilingual_complaint(
                combined, settings=settings,
                hosted=draft.get("hosted_ai") is True and not any(
                    attachment.get("transcript_text") for attachment in attachments
                ),
            )
            draft["classification_input"] = combined
        clf = draft["classification"]
        image_reading = draft.get("image_reading") or {}
        suggested = str(clf["category_code"])
        image_used = suggested == "other" and bool(image_reading.get("category"))
        if image_used:
            suggested = str(image_reading["category"])
        if not draft.get("type_chosen"):
            draft["predicted_category_code"] = suggested
        draft["predicted_confidence"] = None if image_used else clf.get("confidence")
        draft["model_attribution"] = image_reading["engine"] if image_used else str(clf["model_attribution"])
        extracted_title, norm_desc = extract_title_and_description(
            combined,
            category_label=category_display(str(draft["predicted_category_code"])),
        )
        draft["title"] = (
            str(clf["llm_title_hint"])[:105]
            if clf.get("llm_title_hint")
            else extracted_title
        )
        draft["description"] = norm_desc


def _submit(turn: Turn) -> list[OutboundReplySpec]:
    db, wa_session, draft, settings = turn.db, turn.session, turn.draft, turn.settings
    citizen, lang = turn.citizen, turn.lang
    texts: list[str] = list(draft.get("texts") or [])
    attachments: list[dict[str, Any]] = list(draft.get("attachments") or [])
    loc = draft.get("location")
    description = str(draft.get("description") or "").strip() or " ".join(texts).strip()
    title = str(draft.get("title") or "").strip() or (
        (description[:110] + "...") if len(description) > 110 else description
    )
    category_hint = str(draft.get("predicted_category_code") or "other")
    location_text = "Bengaluru Civic Location"
    ward_id = None
    latitude = None
    longitude = None
    if isinstance(loc, dict):
        ward_id = loc.get("ward_id")
        latitude = loc.get("latitude")
        longitude = loc.get("longitude")
        if loc.get("ward_name_en"):
            addr_val = str(loc.get("address") or loc.get("name") or "").strip()
            if addr_val and str(loc["ward_name_en"]).lower() not in addr_val.lower():
                location_text = (
                    f"{addr_val} — Ward {loc['ward_number']} {loc['ward_name_en']} ({loc.get('org_code')})"
                )[:240]
            else:
                location_text = (
                    f"Ward {loc['ward_number']} {loc['ward_name_en']} ({loc.get('org_code')})"
                )[:240]
        elif loc.get("address") or loc.get("name"):
            location_text = str(loc.get("address") or loc.get("name"))[:240]

    copied_meta: list[dict[str, Any]] = []
    for att in attachments:
        try:
            res = _prepare_grievance_attachment(att, settings)
        except OSError:
            res = None
        if res is None:
            return [OutboundReplySpec(
                "interactive_button", say("save_failed", lang),
                buttons=[turn.button("continue", "b_continue"), turn.button("cancel", "key_cancel")],
            )]
        copied_meta.append(res)

    priority = _suggest_priority(draft, calculate_priority("", description, category_display(category_hint)))
    enforce_routing = settings.app_env != "test" or bool(draft.get("location_confirmed"))
    created = create_grievance_record(
        db,
        citizen=citizen,
        title=title,
        category=category_hint,
        location=location_text,
        description=description,
        ward_id=ward_id,
        language=lang,
        latitude=latitude,
        longitude=longitude,
        attachments_meta=copied_meta,
        ai_metadata={
            "explanation_terms": {
                "recommended_priority": priority[0], "reason": priority[1], "hazard": priority[2],
                "image_category": (draft.get("image_reading") or {}).get("category"),
                "language": (draft.get("classification") or {}).get("language"),
            },
            "embedding": civic_ai.embed(description, settings) if latitude is not None and longitude is not None else None,
            "embedding_model": settings.local_embed_model,
            "model_version": str(draft.get("model_attribution") or "sklearn+bilingual")[:32],
            # A type the citizen picked needs no check. "Other" or an unsure guess is marked for staff.
            "confidence": 1.0 if draft.get("type_chosen") else (
                None if category_hint == "other" else draft.get("predicted_confidence")
            ),
        },
        source_channel=wa_session.channel,
        enforce_authorized_routing=enforce_routing,
        location_requires_review=bool(draft.get("location_confirmed") and not ward_id),
        category_requires_review=enforce_routing and _type_unsure(draft, category_hint),
        deduplicate_open=True,
        intake_key=_intake_key(wa_session, str(draft.get("confirmation_code") or uuid4().hex[:10])),
    )

    wa_session.current_state = "main_menu"
    wa_session.active_grievance_id = int(created["grievance_id"])
    grievance_id = int(created["grievance_id"])
    turn.inbound.grievance_id = grievance_id
    if draft.get("message_ids"):
        source_messages = db.scalars(select(WhatsAppMessage).where(
            WhatsAppMessage.session_id == wa_session.session_id,
            WhatsAppMessage.direction == "inbound",
            WhatsAppMessage.message_id.in_(draft["message_ids"]),
        ))
        for message in source_messages:
            message.grievance_id = grievance_id

    grv = db.get(Grievance, grievance_id)
    assert grv is not None
    draft.clear()
    if created.get("duplicate_prevented"):
        return [
            OutboundReplySpec(
                "text", say("already_reported", lang, code=grv.tracking_code, status=status_label(grv.status, lang)),
                keyboard="main", grievance_id=grievance_id,
            ),
        ]
    replies = [OutboundReplySpec(
        "text", say(
            "submitted", lang, name=turn.name, code=grv.tracking_code, title=_short(grv.title, 110),
            agency=(
                say("triage_office", lang) if grv.routing_disposition == TRIAGE
                else created["organization_name_kn" if lang == "kn" else "organization_name_en"]
            ),
        ), keyboard="main", grievance_id=grievance_id,
    )]
    if not wa_session.status_updates_opted_in:
        replies.append(OutboundReplySpec(
            "interactive_button", say("offer_updates", lang), button_rows=[2], grievance_id=grievance_id,
            buttons=[("updates_on", say("b_updates_on", lang)), ("updates_no", say("b_updates_no", lang))],
        ))
    return replies


def _queue_replies(
    db: Session, wa_session: WhatsAppSession, specs: list[OutboundReplySpec], inbound_id: str,
) -> dict[str, Any]:
    outbound_results = [queue_reply(db, wa_session, spec) for spec in specs]
    db.flush()
    return {
        "duplicate": False,
        "wa_message_id": inbound_id,
        "session_id": wa_session.session_id,
        "current_state": wa_session.current_state,
        "outbound": [
            {
                "wa_message_id": r.wa_message_id,
                "delivery_status": r.delivery_status,
                "delivery_error": r.delivery_error,
                "payload": r.payload,
            }
            for r in outbound_results
        ],
    }


def _find_opted_in_telegram_session(
    db: Session,
    *,
    grievance: Grievance,
    settings: Settings,
    category: str,
) -> WhatsAppSession | None:
    if not settings.can_message("telegram"):
        return None
    citizen = db.get(Citizen, grievance.citizen_id)
    if citizen is None or not citizen.is_active or citizen.is_erased:
        return None
    wa_session = db.scalar(
        select(WhatsAppSession)
        .where(
            WhatsAppSession.citizen_id == grievance.citizen_id,
            WhatsAppSession.channel == "telegram",
            WhatsAppSession.status_updates_opted_in.is_(True),
            WhatsAppSession.bot_unreachable_reason.is_(None),
        )
        .order_by(WhatsAppSession.session_id.desc())
        .limit(1)
        .with_for_update()
    )
    if wa_session is None or not is_notification_allowed(wa_session, category):
        return None
    return wa_session


def push_grievance_status_update(
    db: Session,
    *,
    grievance: Grievance,
    previous_status: str,
    new_status: str,
    settings: Settings,
    remark: str = "",
    dedup_key: str | None = None,
) -> OutboundSendResult | None:
    """Queue a deduplicated status change for an opted-in, reachable Telegram citizen."""
    category = "resolution_updates" if new_status == "Resolved" else "status_updates"
    wa_session = _find_opted_in_telegram_session(
        db, grievance=grievance, settings=settings, category=category
    )
    if wa_session is None:
        return None
    lang = wa_session.preferred_lang
    body = say(
        "update", lang, title=_short(grievance.title, 110), code=grievance.tracking_code,
        status=status_label(new_status, lang),
    )
    if remark:
        body += say("update_note", lang, note=remark)
    buttons: list[tuple[str, str]] = []
    button_rows: list[int] = []
    if new_status == "Resolved" and grievance.satisfaction_rating is None:
        body += say("rate_hint", lang)
        buttons.extend((f"rate_grv:{grievance.grievance_id}:{n}", f"{n} ★") for n in range(1, 6))
        button_rows.append(5)
    buttons.append((f"track_grv:{grievance.grievance_id}", say("b_status", lang)))
    button_rows.append(1)
    if new_status != previous_status and can_reopen(grievance):
        body += say("reopen_hint", lang)
        buttons.append((f"start_reopen:{grievance.grievance_id}", say("b_reopen", lang)))
        button_rows.append(1)
    if new_status == "Rejected":
        buttons.append((f"start_appeal:{grievance.grievance_id}", say("b_appeal", lang)))
        button_rows.append(1)
    buttons.append(("updates_off", say("b_updates_off", lang)))
    button_rows.append(1)
    spec = OutboundReplySpec(
        "interactive_button", body, grievance_id=grievance.grievance_id, button_rows=button_rows
    )
    if summary := _resolution_summary(grievance, lang):
        spec.body_text += say("repair_note", lang, note=summary)
        photo = _resolution_proof(db, grievance, lang)
        if photo.message_type == "image":
            photo.body_text, photo.button_rows, spec = spec.body_text, button_rows, photo
    spec.buttons = buttons
    return queue_reply(
        db,
        wa_session,
        spec,
        requires_updates_opt_in=True,
        dedup_key=dedup_key,
        notification_category=category,
    )


def push_grievance_assignment_update(
    db: Session,
    *,
    grievance: Grievance,
    settings: Settings,
    assigned_officer_id: int | None = None,
) -> OutboundSendResult | None:
    """Queue a deduplicated assignment update from actual DB organization and ward records."""
    wa_session = _find_opted_in_telegram_session(
        db, grievance=grievance, settings=settings, category="assignment_updates"
    )
    if wa_session is None:
        return None
    lang = wa_session.preferred_lang
    org = db.get(Organization, grievance.org_id)
    ward = db.get(Ward, grievance.ward_id) if grievance.ward_id else None
    agency_name = (org.name_kn if lang == "kn" else org.name_en) if org else ""
    place = (
        _place(
            {"ward_name_en": ward.name_en, "ward_name_kn": ward.name_kn, "ward_number": ward.ward_number},
            lang,
        )
        if ward is not None
        else (grievance.location_text or "")
    )
    body = say(
        "assigned_update",
        lang,
        title=_short(grievance.title, 110),
        code=grievance.tracking_code,
        agency=agency_name,
        place=place,
    )
    spec = OutboundReplySpec(
        "interactive_button",
        body,
        grievance_id=grievance.grievance_id,
        buttons=[
            (f"track_grv:{grievance.grievance_id}", say("b_status", lang)),
            ("updates_off", say("b_updates_off", lang)),
        ],
    )
    dedup = f"assign:{grievance.grievance_id}:{grievance.org_id}:{assigned_officer_id or 0}"
    return queue_reply(
        db,
        wa_session,
        spec,
        requires_updates_opt_in=True,
        dedup_key=dedup,
        notification_category="assignment_updates",
    )


def push_work_order_update(
    db: Session,
    *,
    grievance: Grievance,
    work_order: WorkOrder,
    settings: Settings,
) -> OutboundSendResult | None:
    """Queue a deduplicated field work-order milestone notification from actual DB rows."""
    wa_session = _find_opted_in_telegram_session(
        db, grievance=grievance, settings=settings, category="status_updates"
    )
    if wa_session is None:
        return None
    lang = wa_session.preferred_lang
    body = say(
        "work_order_update",
        lang,
        title=_short(grievance.title, 110),
        code=grievance.tracking_code,
        wo_title=_short(work_order.title, 80),
        wo_status=work_order.status.replace("_", " "),
    )
    if work_order.completion_notes:
        body += say("update_note", lang, note=_short(work_order.completion_notes, 200))
    spec = OutboundReplySpec(
        "interactive_button",
        body,
        grievance_id=grievance.grievance_id,
        buttons=[
            (f"track_grv:{grievance.grievance_id}", say("b_status", lang)),
            ("updates_off", say("b_updates_off", lang)),
        ],
    )
    dedup = f"wo:{work_order.work_order_id}:{work_order.status}"
    return queue_reply(
        db,
        wa_session,
        spec,
        requires_updates_opt_in=True,
        dedup_key=dedup,
        notification_category="status_updates",
    )


def push_sla_delay_update(
    db: Session,
    *,
    grievance: Grievance,
    level: int,
    settings: Settings,
) -> OutboundSendResult | None:
    """Queue a deduplicated significant-delay / SLA escalation notification."""
    wa_session = _find_opted_in_telegram_session(
        db, grievance=grievance, settings=settings, category="delay_alerts"
    )
    if wa_session is None:
        return None
    lang = wa_session.preferred_lang
    due = grievance.sla_due_at or grievance.updated_at
    due_utc = due.replace(tzinfo=UTC) if due.tzinfo is None else due
    due_label = due_utc.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d-%m-%Y %H:%M IST")
    key = "sla_delay_l2" if level >= 2 else "sla_delay_l1"
    body = say(
        key,
        lang,
        title=_short(grievance.title, 110),
        code=grievance.tracking_code,
        due=due_label,
    )
    spec = OutboundReplySpec(
        "interactive_button",
        body,
        grievance_id=grievance.grievance_id,
        buttons=[
            (f"track_grv:{grievance.grievance_id}", say("b_status", lang)),
            (f"human:{grievance.grievance_id}", say("b_human", lang)),
            ("updates_off", say("b_updates_off", lang)),
        ],
    )
    dedup = f"sla_l{level}:{grievance.grievance_id}:{due_utc.isoformat()}"
    return queue_reply(
        db,
        wa_session,
        spec,
        requires_updates_opt_in=True,
        dedup_key=dedup,
        notification_category="delay_alerts",
    )


def push_appeal_outcome_update(
    db: Session,
    *,
    grievance: Grievance,
    appeal: Appeal,
    settings: Settings,
) -> OutboundSendResult | None:
    """Queue a deduplicated notification when a citizen appeal is reviewed or decided."""
    wa_session = _find_opted_in_telegram_session(
        db, grievance=grievance, settings=settings, category="appeal_updates"
    )
    if wa_session is None:
        return None
    lang = wa_session.preferred_lang
    body = say(
        "appeal_outcome",
        lang,
        title=_short(grievance.title, 110),
        code=grievance.tracking_code,
        appeal_id=appeal.appeal_id,
        appeal_type=appeal.appeal_type.replace("_", " "),
        decision=appeal.status.replace("_", " "),
    )
    if appeal.resolution_notes:
        body += say("update_note", lang, note=_short(appeal.resolution_notes, 250))
    spec = OutboundReplySpec(
        "interactive_button",
        body,
        grievance_id=grievance.grievance_id,
        buttons=[
            (f"track_grv:{grievance.grievance_id}", say("b_status", lang)),
            ("updates_off", say("b_updates_off", lang)),
        ],
    )
    dedup = f"appeal:{appeal.appeal_id}:{appeal.status}"
    return queue_reply(
        db,
        wa_session,
        spec,
        requires_updates_opt_in=True,
        dedup_key=dedup,
        notification_category="appeal_updates",
    )
