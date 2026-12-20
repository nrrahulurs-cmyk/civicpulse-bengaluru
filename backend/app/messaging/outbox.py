"""Replies are committed with the citizen's turn, then sent once by the worker with pacing & dedup."""

import json
import logging
import random
from collections import deque
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from threading import Lock
from time import monotonic
from uuid import uuid4

import httpx
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.core.config import Settings
from app.db.base import create_session_factory
from app.db.models import Attachment, Citizen, Grievance, WhatsAppMessage, WhatsAppSession
from app.db.rls import apply_rls_context
from app.messaging.adapter import (
    CONFIRM_ACTION_PREFIX,
    SEND_OUTCOME_UNKNOWN,
    OutboundReplySpec,
    OutboundSendResult,
)
from app.messaging.drafts import load_draft, save_draft
from app.telegram.adapter import TelegramMessagingAdapter

logger = logging.getLogger(__name__)
_CLAIM_TIMEOUT = timedelta(minutes=5)
_MAX_RETRIES = 8
_MAX_RETRY_DELAY = 900
_PER_CHAT_INTERVAL_SECONDS = 1.0
_GLOBAL_MAX_PER_SECOND = 20

NOTIFICATION_CATEGORIES: tuple[str, ...] = (
    "status_updates",
    "assignment_updates",
    "delay_alerts",
    "resolution_updates",
    "appeal_updates",
)


class _OutboxRateLimiter:
    """In-process conservative free-tier Telegram pacing (<=1 msg/s per chat, <=20 msg/s globally)."""

    def __init__(
        self,
        *,
        per_chat_interval: float = _PER_CHAT_INTERVAL_SECONDS,
        global_max_per_second: int = _GLOBAL_MAX_PER_SECOND,
    ) -> None:
        self._lock = Lock()
        self._per_chat_interval = per_chat_interval
        self._global_max = global_max_per_second
        self._chat_last: dict[int, float] = {}
        self._global_sent: deque[float] = deque()

    def check_wait(self, session_id: int, now_mono: float | None = None) -> float:
        now = monotonic() if now_mono is None else now_mono
        with self._lock:
            while self._global_sent and now - self._global_sent[0] >= 1.0:
                self._global_sent.popleft()
            wait = 0.0
            last = self._chat_last.get(session_id)
            if last is not None and now - last < self._per_chat_interval:
                wait = max(wait, self._per_chat_interval - (now - last))
            if len(self._global_sent) >= self._global_max:
                wait = max(wait, 1.0 - (now - self._global_sent[0]))
            return wait

    def record_sent(self, session_id: int, now_mono: float | None = None) -> None:
        now = monotonic() if now_mono is None else now_mono
        with self._lock:
            self._chat_last[session_id] = now
            self._global_sent.append(now)

    def reset(self) -> None:
        with self._lock:
            self._chat_last.clear()
            self._global_sent.clear()


OUTBOX_RATE_LIMITER = _OutboxRateLimiter()


def load_notification_prefs(session: WhatsAppSession) -> dict[str, bool]:
    """Return granular category notification preferences (all default True when opted in)."""
    try:
        raw = json.loads(session.notification_prefs_json or "{}")
    except (TypeError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    return {cat: bool(raw.get(cat, True)) for cat in NOTIFICATION_CATEGORIES}


def save_notification_prefs(session: WhatsAppSession, prefs: dict[str, bool]) -> None:
    normalized = {cat: bool(prefs.get(cat, True)) for cat in NOTIFICATION_CATEGORIES}
    session.notification_prefs_json = json.dumps(normalized, sort_keys=True)


def is_notification_allowed(session: WhatsAppSession, category: str | None = None) -> bool:
    """True when proactive notifications are opted in, the chat is reachable, and the category is enabled."""
    if session.bot_unreachable_reason:
        return False
    if not session.status_updates_opted_in:
        return False
    if category is None:
        return True
    return load_notification_prefs(session).get(category, True)


def queue_reply(
    db: Session,
    session: WhatsAppSession,
    spec: OutboundReplySpec,
    *,
    reserved: WhatsAppMessage | None = None,
    requires_updates_opt_in: bool = False,
    dedup_key: str | None = None,
    notification_category: str | None = None,
) -> OutboundSendResult:
    clean_dedup = dedup_key.strip()[:96] if dedup_key else None
    if clean_dedup:
        existing = db.scalar(
            select(WhatsAppMessage).where(WhatsAppMessage.notification_dedup_key == clean_dedup)
        )
        if existing is not None:
            return OutboundSendResult(
                existing.wa_message_id,
                existing.delivery_status,
                {},
                delivery_error=existing.delivery_error,
                message_id=existing.message_id,
            )

    message = reserved or WhatsAppMessage(
        session_id=session.session_id,
        grievance_id=spec.grievance_id,
        wa_message_id=f"pending.{uuid4().hex}",
        direction="outbound",
        message_type=spec.message_type,
        body_text=spec.body_text,
        delivery_status="queued",
        is_simulated=False,
        notification_dedup_key=clean_dedup,
    )
    if reserved is not None and clean_dedup:
        message.notification_dedup_key = clean_dedup
    message.dispatch_spec_json = json.dumps(
        {
            "spec": asdict(spec),
            "session_digest": session.phone_hmac,
            "citizen_id": session.citizen_id,
            "requires_updates_opt_in": requires_updates_opt_in,
            "notification_category": notification_category,
        },
        ensure_ascii=False,
    )
    try:
        with db.begin_nested():
            db.add(message)
            db.flush()
    except IntegrityError:
        if clean_dedup:
            existing = db.scalar(
                select(WhatsAppMessage).where(WhatsAppMessage.notification_dedup_key == clean_dedup)
            )
            if existing is not None:
                return OutboundSendResult(
                    existing.wa_message_id,
                    existing.delivery_status,
                    {},
                    delivery_error=existing.delivery_error,
                    message_id=existing.message_id,
                )
        raise
    return OutboundSendResult(message.wa_message_id, "queued", {}, message_id=message.message_id)


def _mark_session_unreachable(db: Session, session: WhatsAppSession, reason: str, now: datetime) -> None:
    session.bot_unreachable_reason = reason
    session.bot_unreachable_at = now
    # Gracefully fail any queued proactive updates for this unreachable chat so they do not pile up.
    queued = list(
        db.scalars(
            select(WhatsAppMessage).where(
                WhatsAppMessage.session_id == session.session_id,
                WhatsAppMessage.delivery_status == "queued",
                WhatsAppMessage.dispatch_spec_json.is_not(None),
            )
        )
    )
    for pending in queued:
        try:
            payload = json.loads(pending.dispatch_spec_json or "{}")
        except ValueError:
            payload = {}
        if payload.get("requires_updates_opt_in"):
            pending.delivery_status = "failed"
            pending.delivery_error = f"Chat unreachable ({reason})."
            pending.dispatch_spec_json = None
            pending.dispatch_ready_at = None
            pending.dispatch_claimed_at = None


def process_next_reply(
    settings: Settings,
    http_client: httpx.Client | None,
    *,
    enforce_rate_limit: bool | None = None,
) -> bool:
    use_limiter = (settings.app_env != "test") if enforce_rate_limit is None else enforce_rate_limit
    with create_session_factory(settings.database_url)() as db:
        now = datetime.now(UTC)
        earlier = aliased(WhatsAppMessage)
        earlier_dispatch = select(earlier.message_id).where(
            earlier.session_id == WhatsAppMessage.session_id,
            earlier.message_id < WhatsAppMessage.message_id,
            earlier.delivery_status == "queued",
            earlier.dispatch_spec_json.is_not(None),
        ).exists()
        message = db.scalar(
            select(WhatsAppMessage)
            .where(
                WhatsAppMessage.dispatch_spec_json.is_not(None),
                WhatsAppMessage.delivery_status == "queued",
                WhatsAppMessage.is_simulated.is_(False),
                WhatsAppMessage.session_id.in_(
                    select(WhatsAppSession.session_id).where(WhatsAppSession.channel == "telegram")
                ),
                ~earlier_dispatch,
                or_(WhatsAppMessage.dispatch_ready_at.is_(None), WhatsAppMessage.dispatch_ready_at <= now),
                or_(
                    WhatsAppMessage.dispatch_claimed_at.is_(None),
                    WhatsAppMessage.dispatch_claimed_at < now - _CLAIM_TIMEOUT,
                ),
            )
            .order_by(WhatsAppMessage.message_id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if message is None:
            return False
        if message.dispatch_claimed_at is not None:
            message.delivery_status = "failed"
            message.delivery_error = SEND_OUTCOME_UNKNOWN
            message.dispatch_spec_json = None
            db.commit()
            return True

        if use_limiter:
            wait = OUTBOX_RATE_LIMITER.check_wait(message.session_id)
            if wait > 0:
                message.dispatch_ready_at = now + timedelta(seconds=wait)
                db.commit()
                return False

        message_id, session_id = message.message_id, message.session_id
        message.dispatch_claimed_at = now
        db.commit()

        session = db.get(WhatsAppSession, session_id, with_for_update=True)
        message = db.get(WhatsAppMessage, message_id, with_for_update=True)
        if message is None or message.delivery_status != "queued":
            return True
        intent = json.loads(message.dispatch_spec_json or "{}")
        citizen_id = intent["citizen_id"]
        category = intent.get("notification_category")
        requires_opt_in = bool(intent.get("requires_updates_opt_in"))
        apply_rls_context(db, role="citizen", user_id=citizen_id)
        citizen = db.get(Citizen, citizen_id) if citizen_id else None
        grievance = db.get(Grievance, message.grievance_id) if message.grievance_id else None

        if (
            session is None
            or session.phone_hmac != intent["session_digest"]
            or session.citizen_id != citizen_id
            or citizen is None
            or not citizen.is_active
            or citizen.is_erased
            or (message.grievance_id and (grievance is None or grievance.citizen_id != citizen_id))
            or (requires_opt_in and not is_notification_allowed(session, category))
            or (not requires_opt_in and session.bot_unreachable_reason is not None)
        ):
            message.delivery_status = "failed"
            if session is not None and session.bot_unreachable_reason:
                message.delivery_error = f"Chat unreachable ({session.bot_unreachable_reason})."
            else:
                message.delivery_error = "The recipient is no longer authorized or has opted out."
        else:
            spec = OutboundReplySpec(**intent["spec"])
            spec.reserved_message_id = message.message_id
            if spec.message_type == "image" and not _is_approved_resolution(db, grievance, spec):
                message.delivery_status = "failed"
                message.delivery_error = "Resolution evidence is no longer approved."
            else:
                delivery = TelegramMessagingAdapter(settings, http_client=http_client).send_reply(
                    db, wa_session=session, spec=spec,
                )
                if use_limiter:
                    OUTBOX_RATE_LIMITER.record_sent(session_id)
                if delivery.unreachable_reason:
                    _mark_session_unreachable(db, session, delivery.unreachable_reason, datetime.now(UTC))
                    logger.warning(
                        "Telegram chat marked unreachable",
                        extra={"fields": {"session_id": session.session_id, "reason": delivery.unreachable_reason}},
                    )
                if delivery.retryable and message.retry_count < _MAX_RETRIES:
                    delay = max(
                        min(2 * 4 ** message.retry_count, _MAX_RETRY_DELAY) * random.uniform(1.0, 1.25),  # noqa: S311
                        delivery.retry_after or 0,
                    )
                    message.retry_count += 1
                    message.dispatch_ready_at = datetime.now(UTC) + timedelta(seconds=delay)
                    message.dispatch_claimed_at = None
                    message.delivery_status = "queued"
                    message.delivery_error = None
                    if delivery.retry_after:
                        # Telegram's limit applies to the whole bot, so every waiting reply pauses.
                        db.execute(
                            update(WhatsAppMessage)
                            .where(
                                WhatsAppMessage.delivery_status == "queued",
                                WhatsAppMessage.message_id != message.message_id,
                                or_(
                                    WhatsAppMessage.dispatch_ready_at.is_(None),
                                    WhatsAppMessage.dispatch_ready_at < message.dispatch_ready_at,
                                ),
                            )
                            .values(dispatch_ready_at=message.dispatch_ready_at)
                            .execution_options(synchronize_session=False)
                        )
                    logger.warning(
                        "Telegram reply will be retried",
                        extra={
                            "fields": {
                                "message_id": message.message_id,
                                "attempt": message.retry_count,
                                "retry_in": round(delay),
                            }
                        },
                    )
                    db.commit()
                    return True
                if delivery.delivery_status != "sent":
                    logger.error(
                        "Telegram reply failed", extra={"fields": {"message_id": message.message_id}}
                    )
                if delivery.retryable:
                    # It certainly did not arrive, so keep it for `telegram_ops.py retry-failed`.
                    message.dispatch_ready_at = None
                    db.commit()
                    return True
                if delivery.delivery_status == "sent" and spec.buttons:
                    reply_id = spec.buttons[0][0]
                    if (
                        reply_id.startswith(CONFIRM_ACTION_PREFIX)
                        and session.current_state == "awaiting_confirmation"
                    ):
                        draft = load_draft(session, settings)
                        if draft.get("confirmation_code") == reply_id.removeprefix(CONFIRM_ACTION_PREFIX):
                            draft["confirmation_message_id"] = delivery.wa_message_id
                            save_draft(session, draft, settings)
        message.dispatch_spec_json = None
        message.dispatch_ready_at = None
        db.commit()
        return True


def retry_failed_replies(settings: Settings) -> int:
    """Queue replies that certainly did not arrive. Replies with an unknown outcome stay failed."""
    with create_session_factory(settings.database_url)() as db:
        ids = db.scalars(
            update(WhatsAppMessage)
            .where(
                WhatsAppMessage.delivery_status == "failed",
                WhatsAppMessage.dispatch_spec_json.is_not(None),
            )
            .values(
                delivery_status="queued",
                delivery_error=None,
                retry_count=0,
                dispatch_claimed_at=None,
                dispatch_ready_at=None,
            )
            .returning(WhatsAppMessage.message_id)
        ).all()
        db.commit()
        return len(ids)


def _is_approved_resolution(
    db: Session, grievance: Grievance | None, spec: OutboundReplySpec,
) -> bool:
    if grievance is None or grievance.status not in ("Pending Verification", "Resolved"):
        return False
    # The worker has already verified citizen ownership of the grievance.
    apply_rls_context(db, role="system_migration")
    approved = (
        db.scalar(
            select(Attachment.attachment_id)
            .where(
                Attachment.grievance_id == grievance.grievance_id,
                Attachment.org_id == grievance.org_id,
                Attachment.stage == "approved_resolution",
                Attachment.uploaded_by_type == "officer",
                Attachment.media_kind == "image",
                Attachment.storage_path == spec.media_path,
                Attachment.sha256_checksum == spec.media_sha256,
            )
            .limit(1)
        )
        is not None
    )
    apply_rls_context(db, role="citizen", user_id=grievance.citizen_id)
    return approved
