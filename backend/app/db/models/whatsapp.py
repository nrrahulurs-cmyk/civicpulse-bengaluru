"""WhatsApp messaging sessions, idempotent messages, and webhook telemetry models."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.governance import utc_now


class WhatsAppSession(Base):
    __tablename__ = "whatsapp_sessions"
    __table_args__ = (
        CheckConstraint("channel IN ('whatsapp', 'telegram')", name="ck_wa_session_channel"),
        Index("ix_whatsapp_sessions_citizen", "citizen_id"),
        Index("ix_whatsapp_sessions_state", "current_state"),
    )

    session_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel: Mapped[str] = mapped_column(String(16), default="whatsapp", nullable=False)
    phone_hmac: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    masked_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    phone_encrypted: Mapped[str | None] = mapped_column(String(512), nullable=True)
    business_user_id_encrypted: Mapped[str | None] = mapped_column(String(512), nullable=True)
    citizen_id: Mapped[int | None] = mapped_column(
        ForeignKey("citizens.citizen_id", ondelete="SET NULL"), nullable=True
    )
    preferred_lang: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    current_state: Mapped[str] = mapped_column(String(64), default="welcome", nullable=False)
    draft_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    language_chosen: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    active_grievance_id: Mapped[int | None] = mapped_column(
        ForeignKey("grievances.grievance_id", ondelete="SET NULL"), nullable=True
    )
    is_interrupted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    chaos_config_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    last_cloud_inbound_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status_updates_opted_in: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notification_prefs_json: Mapped[str] = mapped_column(
        Text, default="{}", server_default="{}", nullable=False
    )
    bot_unreachable_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    bot_unreachable_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class WhatsAppMessage(Base):
    __tablename__ = "whatsapp_messages"
    __table_args__ = (
        CheckConstraint("direction IN ('inbound', 'outbound')", name="ck_wa_msg_direction"),
        CheckConstraint(
            "message_type IN ('text', 'interactive_button', 'interactive_list', "
            "'image', 'audio', 'video', 'document', 'location', 'status', 'system')",
            name="ck_wa_msg_type",
        ),
        CheckConstraint(
            "delivery_status IN ('received', 'queued', 'sent', 'delivered', 'read', 'failed')",
            name="ck_wa_delivery_status",
        ),
        Index("ix_whatsapp_messages_session_created", "session_id", "created_at"),
        Index("ix_whatsapp_messages_grievance", "grievance_id"),
        Index("ix_whatsapp_dispatch_pending", "delivery_status", "dispatch_claimed_at", "message_id"),
        Index("ix_whatsapp_session_dispatch_order", "session_id", "delivery_status", "message_id"),
    )

    message_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("whatsapp_sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    wa_message_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    message_type: Mapped[str] = mapped_column(String(32), nullable=False)
    officer_request_key: Mapped[str | None] = mapped_column(String(36), unique=True, nullable=True)
    notification_dedup_key: Mapped[str | None] = mapped_column(
        String(96), unique=True, nullable=True
    )
    original_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    media_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    media_mime: Mapped[str | None] = mapped_column(String(64), nullable=True)
    media_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    grievance_id: Mapped[int | None] = mapped_column(
        ForeignKey("grievances.grievance_id", ondelete="SET NULL"), nullable=True
    )
    delivery_status: Mapped[str] = mapped_column(String(24), default="received", nullable=False)
    delivery_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider_error_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dispatch_spec_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    dispatch_claimed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    dispatch_ready_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WhatsAppWebhookEvent(Base):
    __tablename__ = "whatsapp_webhook_events"
    __table_args__ = (
        Index("ix_whatsapp_webhook_events_wa_id", "wa_message_id"),
        Index("ix_whatsapp_webhook_events_received", "received_at"),
    )

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wa_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    ingress_digest: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    signature_valid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    outcome: Mapped[str] = mapped_column(String(48), nullable=False)
    http_status: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_payload_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
