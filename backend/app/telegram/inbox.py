"""Save each Telegram update first, then process it in the background with retries."""

from __future__ import annotations

import json
import logging
import random
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import delete, or_, select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import aliased

from app.core.config import Settings
from app.core.monitoring import MONITORING
from app.db.base import create_session_factory
from app.db.models import TelegramUpdate
from app.messaging.conversation import process_inbound_message
from app.messaging.security import decrypt_text, encrypt_text, telegram_identity_digest
from app.messaging.texts import say
from app.telegram.client import TelegramError, call
from app.telegram.updates import to_inbound_message

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 5
_CLAIM_TIMEOUT = timedelta(minutes=10)
_FAILED_CONTENT_RETENTION = timedelta(days=7)
# Telegram repeats an update for at most a day. The rest is kept as an operating record.
_RECORD_RETENTION = timedelta(days=30)


class _SenderFloodLimiter:
    """Thread-safe per-sender sliding-window limiter preventing citizen message floods."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._notified_at: dict[str, float] = {}

    def allow(self, sender_digest: str, *, max_messages: int, window_seconds: int) -> tuple[bool, bool]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[sender_digest]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_messages:
                last_notice = self._notified_at.get(sender_digest, 0.0)
                should_notify = (now - last_notice) >= window_seconds
                if should_notify:
                    self._notified_at[sender_digest] = now
                return False, should_notify
            bucket.append(now)
            return True, False

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
            self._notified_at.clear()


_SENDER_LIMITER = _SenderFloodLimiter()


def reset_sender_rate_limiter() -> None:
    """Clear per-sender Telegram flood counters (used in tests)."""
    _SENDER_LIMITER.reset()


def accept_updates(settings: Settings, updates: list[dict[str, Any]]) -> None:
    """Commit the updates. Only after this returns may Telegram be told that they arrived."""
    rows = []
    for item in updates:
        try:
            message = to_inbound_message(item, settings)
            digest = telegram_identity_digest(message["from_user_id"], settings) if message else None
            keep = message is not None
        except Exception:
            # One unexpected message must not stop the rest. Processing it will record the error.
            digest, keep = None, True
        rows.append({
            "bot_id": settings.telegram_bot_id,
            "update_id": item["update_id"],
            "sender_digest": digest,
            # Groups, other bots and unknown updates are counted, and their content is not kept.
            "payload_encrypted": encrypt_text(json.dumps(item), settings) if keep else None,
            "status": "pending" if keep else "ignored",
            "attempt_count": 0,
            "received_at": datetime.now(UTC),
        })
    if not rows:
        return
    with create_session_factory(settings.database_url)() as db:
        dialect = postgresql if db.get_bind().dialect.name == "postgresql" else sqlite
        db.execute(
            dialect.insert(TelegramUpdate).on_conflict_do_nothing(index_elements=["bot_id", "update_id"]), rows
        )
        db.commit()


def process_next_update(settings: Settings, client: httpx.Client) -> bool:
    """Handle the next waiting update. Different citizens run in parallel, and each citizen in order."""
    claimed = _claim(settings)
    if claimed is None:
        return False
    if claimed.attempt_count > MAX_ATTEMPTS:
        # The server stopped during every attempt, so no error was recorded.
        _finish(settings, claimed.id, status="failed", last_error="Interrupted")
        return True
    started = time.perf_counter()
    fields: dict[str, Any] = {"update_id": claimed.update_id, "attempt": claimed.attempt_count}
    content: dict[str, Any] = {}
    try:
        content = json.loads(decrypt_text(claimed.payload_encrypted or "", settings))
        if claimed.attempt_count == 1:
            _stop_button_animation(settings, client, content)
        if claimed.sender_digest:
            allowed, should_notify = _SENDER_LIMITER.allow(
                claimed.sender_digest,
                max_messages=settings.telegram_user_rate_limit_max,
                window_seconds=settings.telegram_user_rate_limit_window_seconds,
            )
            if not allowed:
                MONITORING.record_telegram_rate_limit()
                MONITORING.emit_alert(
                    severity="warning",
                    code="telegram_sender_rate_limited",
                    message="Per-sender Telegram flood limit exceeded.",
                    details={"sender_prefix": claimed.sender_digest[:12], "update_id": claimed.update_id},
                    alert_webhook_url=settings.alert_webhook_url,
                )
                if should_notify:
                    _send_rate_limit_notice(settings, client, content)
                _finish(
                    settings,
                    claimed.id,
                    status="ignored",
                    payload_encrypted=None,
                    last_error="rate_limited",
                    finished_at=datetime.now(UTC),
                )
                return True
        message = to_inbound_message(content, settings)
        with create_session_factory(settings.database_url)() as db:
            if message is not None:
                if message.get("album") and claimed.sender_digest:
                    following = db.scalar(select(TelegramUpdate.payload_encrypted).where(
                        TelegramUpdate.bot_id == claimed.bot_id,
                        TelegramUpdate.sender_digest == claimed.sender_digest,
                        TelegramUpdate.status == "pending",
                        TelegramUpdate.update_id > claimed.update_id,
                    ).order_by(TelegramUpdate.update_id).limit(1))
                    if following:
                        try:
                            next_message = to_inbound_message(json.loads(decrypt_text(following, settings)), settings)
                            message["album_more"] = bool(next_message and next_message.get("album") == message["album"])
                        except (ValueError, TypeError, AttributeError):
                            pass
                process_inbound_message(db, raw_message=message, settings=settings, http_client=client)
            # The complaint, the replies and this mark are committed together.
            db.execute(update(TelegramUpdate).where(TelegramUpdate.id == claimed.id).values(
                status="processed", payload_encrypted=None, claimed_at=None, last_error=None,
                finished_at=datetime.now(UTC),
            ))
            db.commit()
    except Exception as exc:
        fields["error"] = type(exc).__name__
        if claimed.attempt_count < MAX_ATTEMPTS:
            wait = 2 * 4 ** (claimed.attempt_count - 1) * random.uniform(1.0, 1.25)  # noqa: S311
            _finish(
                settings, claimed.id, status="pending", last_error=type(exc).__name__,
                next_attempt_at=datetime.now(UTC) + timedelta(seconds=wait),
            )
            logger.warning("Telegram update will be retried", extra={"fields": fields | {"retry_in": round(wait)}})
            return True
        _finish(settings, claimed.id, status="failed", last_error=type(exc).__name__)
        logger.error("Telegram update failed after all retries", extra={"fields": fields})
        _ask_to_resend(settings, client, content)
        return True
    fields["duration_ms"] = round((time.perf_counter() - started) * 1000)
    logger.info("Telegram update processed", extra={"fields": fields})
    return True


def _claim(settings: Settings) -> TelegramUpdate | None:
    now = datetime.now(UTC)
    earlier = aliased(TelegramUpdate)
    with create_session_factory(settings.database_url)() as db:
        while True:
            row = db.scalar(
                select(TelegramUpdate).where(
                    TelegramUpdate.bot_id == settings.telegram_bot_id,
                    TelegramUpdate.status == "pending",
                    or_(TelegramUpdate.next_attempt_at.is_(None), TelegramUpdate.next_attempt_at <= now),
                    or_(TelegramUpdate.claimed_at.is_(None), TelegramUpdate.claimed_at < now - _CLAIM_TIMEOUT),
                    ~select(earlier.id).where(
                        earlier.bot_id == TelegramUpdate.bot_id,
                        earlier.sender_digest == TelegramUpdate.sender_digest,
                        earlier.status == "pending",
                        earlier.update_id < TelegramUpdate.update_id,
                    ).exists(),
                ).order_by(TelegramUpdate.update_id).limit(1).with_for_update(skip_locked=True)
            )
            if row is None:
                return None
            # SQLite has no row locks, so the attempt number decides which worker gets the update.
            won = db.scalar(
                update(TelegramUpdate).where(
                    TelegramUpdate.id == row.id, TelegramUpdate.status == "pending",
                    TelegramUpdate.attempt_count == row.attempt_count,
                ).values(claimed_at=now, attempt_count=row.attempt_count + 1)
                .returning(TelegramUpdate.id).execution_options(synchronize_session=False)
            )
            db.commit()
            db.refresh(row)
            if won is not None:
                return row


def _finish(settings: Settings, row_id: int, **values: Any) -> None:
    if values["status"] == "failed":
        values["finished_at"] = datetime.now(UTC)
    with create_session_factory(settings.database_url)() as db:
        db.execute(update(TelegramUpdate).where(TelegramUpdate.id == row_id).values(claimed_at=None, **values))
        db.commit()


def _stop_button_animation(settings: Settings, client: httpx.Client, content: dict[str, Any]) -> None:
    callback = content.get("callback_query")
    if isinstance(callback, dict) and callback.get("id"):
        try:
            call(client, settings, "answerCallbackQuery", {"callback_query_id": callback["id"]})
        except TelegramError:
            pass


def _ask_to_resend(settings: Settings, client: httpx.Client, content: dict[str, Any]) -> None:
    """Sent directly, because the conversation itself could not be processed."""
    sender = (content.get("callback_query") or content.get("message") or {}).get("from") or {}
    if not sender.get("id"):
        return
    try:
        call(client, settings, "sendMessage", {"chat_id": sender["id"], "text": (
            "Sorry, we could not process your last message. Please send it again.\n"
            "ಕ್ಷಮಿಸಿ, ನಿಮ್ಮ ಕೊನೆಯ ಸಂದೇಶವನ್ನು ಪ್ರಕ್ರಿಯೆಗೊಳಿಸಲು ಆಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಕಳುಹಿಸಿ."
        )})
    except TelegramError:
        pass


def _send_rate_limit_notice(settings: Settings, client: httpx.Client, content: dict[str, Any]) -> None:
    """Notify a flooding sender at most once per window without creating DB/AI load."""
    sender = (content.get("callback_query") or content.get("message") or {}).get("from") or {}
    if not sender.get("id"):
        return
    text = f"{say('rate_limit_notice', 'en')}\n{say('rate_limit_notice', 'kn')}"
    try:
        call(client, settings, "sendMessage", {"chat_id": sender["id"], "text": text})
    except TelegramError:
        pass


def release_claims(settings: Settings) -> None:
    """After a restart nothing is being processed, so interrupted updates can continue at once."""
    with create_session_factory(settings.database_url)() as db:
        db.execute(update(TelegramUpdate).where(
            TelegramUpdate.bot_id == settings.telegram_bot_id, TelegramUpdate.status == "pending",
            TelegramUpdate.claimed_at.is_not(None),
        ).values(claimed_at=None))
        db.commit()


def retry_failed_updates(settings: Settings) -> int:
    """Queue failed updates again while their content is still kept."""
    with create_session_factory(settings.database_url)() as db:
        ids = db.scalars(update(TelegramUpdate).where(
            TelegramUpdate.bot_id == settings.telegram_bot_id, TelegramUpdate.status == "failed",
            TelegramUpdate.payload_encrypted.is_not(None),
        ).values(
            status="pending", attempt_count=0, next_attempt_at=None, finished_at=None,
        ).returning(TelegramUpdate.id)).all()
        db.commit()
        return len(ids)


def expire_updates(settings: Settings) -> None:
    now = datetime.now(UTC)
    with create_session_factory(settings.database_url)() as db:
        db.execute(update(TelegramUpdate).where(
            TelegramUpdate.status == "failed", TelegramUpdate.payload_encrypted.is_not(None),
            TelegramUpdate.received_at < now - _FAILED_CONTENT_RETENTION,
        ).values(payload_encrypted=None))
        db.execute(delete(TelegramUpdate).where(
            TelegramUpdate.status != "pending", TelegramUpdate.received_at < now - _RECORD_RETENTION,
        ))
        db.commit()
