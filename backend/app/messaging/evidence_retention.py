"""Expire unused drafts and media while preserving confirmed attachments."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select, text, update

from app.core.config import Settings
from app.db.base import create_session_factory
from app.db.models import Attachment, WhatsAppMessage, WhatsAppSession, WhatsAppWebhookEvent
from app.db.rls import apply_rls_context
from app.messaging.drafts import load_draft

_DRAFT_RETENTION = timedelta(days=1)
_FAILED_PAYLOAD_RETENTION = timedelta(days=7)
CLEANUP_LOCK = 447080002


def expire_staged_evidence(settings: Settings) -> None:
    """Run while the worker is idle. The lock keeps two servers from cleaning at once."""
    cutoff = datetime.now(UTC) - _DRAFT_RETENTION
    staging = Path(settings.upload_dir) / "whatsapp_cloud"
    with create_session_factory(settings.database_url)() as db:
        if db.get_bind().dialect.name == "postgresql":
            if not db.scalar(
                text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": CLEANUP_LOCK}
            ):
                return
        apply_rls_context(db, role="system_migration")
        # Payloads left by the retired WhatsApp webhook can hold personal data.
        db.execute(
            update(WhatsAppWebhookEvent)
            .where(
                WhatsAppWebhookEvent.outcome == "processing_failed",
                WhatsAppWebhookEvent.raw_payload_json != "{}",
                WhatsAppWebhookEvent.received_at < datetime.now(UTC) - _FAILED_PAYLOAD_RETENTION,
            )
            .values(raw_payload_json="{}")
        )
        # Undelivered replies can be sent again for a week.
        db.execute(
            update(WhatsAppMessage)
            .where(
                WhatsAppMessage.delivery_status == "failed",
                WhatsAppMessage.dispatch_spec_json.is_not(None),
                WhatsAppMessage.created_at < datetime.now(UTC) - _FAILED_PAYLOAD_RETENTION,
            )
            .values(dispatch_spec_json=None)
        )
        expired = db.scalars(
            select(WhatsAppSession)
            .where(
                WhatsAppSession.updated_at < cutoff,
                WhatsAppSession.draft_json != "{}",
                WhatsAppSession.current_state.in_(
                    ("report_details", "awaiting_location", "awaiting_issue_details", "awaiting_confirmation",
                     "awaiting_new_details", "awaiting_category", "awaiting_reopen_reason",
                     "awaiting_help_message", "awaiting_evidence", "main_menu", "welcome")
                ),
            )
            .with_for_update()
        )
        for session in expired:
            session.draft_json = "{}"
            session.current_state = "main_menu"
        if staging.is_dir():
            # Drafts are encrypted, so read the recent ones to see which files they still use.
            active_paths = {
                str(item.get("media_path"))
                for session in db.scalars(select(WhatsAppSession).where(
                    WhatsAppSession.updated_at >= cutoff, WhatsAppSession.draft_json != "{}",
                ))
                for item in load_draft(session, settings).get("attachments") or []
                if isinstance(item, dict)
            }
            confirmed = set(db.scalars(
                select(Attachment.storage_path).where(
                    Attachment.storage_path.like("whatsapp_cloud/%")
                )
            ))
            for path in staging.iterdir():
                storage_path = f"whatsapp_cloud/{path.name}"
                if storage_path in confirmed or not path.name.startswith("cloud_"):
                    continue
                try:
                    if path.stat().st_mtime < cutoff.timestamp():
                        # A recently active draft can contain evidence uploaded more than a day ago.
                        if storage_path not in active_paths:
                            path.unlink(missing_ok=True)
                except FileNotFoundError:
                    continue
        db.commit()
