from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.governance import utc_now
from app.db.types import EmbeddingVectorType, GeoPointType


class Grievance(Base):
    __tablename__ = "grievances"
    __table_args__ = (
        CheckConstraint(
            "priority IN ('Critical', 'High', 'Medium', 'Low')",
            name="grievance_priority_valid",
        ),
        CheckConstraint(
            "status IN ('Submitted', 'Under Review', 'Triaged', 'Assigned', 'Field Inspection', "
            "'In Progress', 'Pending Verification', 'Resolved', 'Escalated', 'Reopened', 'Rejected')",
            name="grievance_status_valid",
        ),
        CheckConstraint(
            "source_channel IN ('web', 'whatsapp', 'field_pwa', 'import', 'telegram')",
            name="grievance_source_channel_valid",
        ),
        CheckConstraint(
            "satisfaction_rating IS NULL OR (satisfaction_rating >= 1 AND satisfaction_rating <= 5)",
            name="satisfaction_rating_valid",
        ),
        Index("ix_grievances_org_status", "org_id", "status"),
        Index("ix_grievances_citizen_created", "citizen_id", "created_at"),
        Index("ix_grievances_ward_status", "ward_id", "status"),
        Index("ix_grievances_citizen_dedup", "citizen_id", "intake_dedup_hash"),
        Index("ix_grievances_source_channel", "source_channel"),
    )

    grievance_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tracking_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    citizen_id: Mapped[int] = mapped_column(
        ForeignKey("citizens.citizen_id", ondelete="RESTRICT"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="RESTRICT"), nullable=False
    )
    jurisdiction_id: Mapped[int | None] = mapped_column(
        ForeignKey("jurisdictions.jurisdiction_id", ondelete="SET NULL"), nullable=True
    )
    ward_id: Mapped[int | None] = mapped_column(
        ForeignKey("wards.ward_id", ondelete="SET NULL"), nullable=True
    )
    sla_policy_id: Mapped[int | None] = mapped_column(
        ForeignKey("sla_policies.sla_policy_id", ondelete="SET NULL"), nullable=True
    )
    category_code: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    location_text: Mapped[str] = mapped_column(String(255), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_geom: Mapped[str | None] = mapped_column(GeoPointType(), nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(EmbeddingVectorType(384), nullable=True)
    priority: Mapped[str] = mapped_column(String(24), default="Medium", nullable=False)
    priority_reason: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="Submitted", nullable=False)
    routing_disposition: Mapped[str] = mapped_column(
        String(48), default="municipal_action", nullable=False
    )
    source_channel: Mapped[str] = mapped_column(String(24), default="web", nullable=False)
    intake_dedup_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    intake_key: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    resolution_summary_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_summary_kn: Mapped[str | None] = mapped_column(Text, nullable=True)
    help_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    satisfaction_rating: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    satisfaction_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    satisfaction_channel: Mapped[str | None] = mapped_column(String(16), nullable=True)
    satisfaction_submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    sla_delay_notified_level: Mapped[int] = mapped_column(
        SmallInteger, default=0, server_default="0", nullable=False
    )
    sla_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sla_paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    escalation_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reopen_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_of_grievance_id: Mapped[int | None] = mapped_column(
        ForeignKey("grievances.grievance_id", ondelete="SET NULL"), nullable=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    legacy_grievance_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Attachment(Base):
    __tablename__ = "attachments"
    __table_args__ = (
        CheckConstraint(
            "media_kind IN ('image', 'audio', 'video', 'document')",
            name="attachment_media_kind_valid",
        ),
        Index("ix_attachments_grievance_stage", "grievance_id", "stage"),
    )

    attachment_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[int] = mapped_column(
        ForeignKey("grievances.grievance_id", ondelete="CASCADE"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="RESTRICT"), nullable=False
    )
    uploaded_by_type: Mapped[str] = mapped_column(String(16), nullable=False)
    uploaded_by_id: Mapped[int] = mapped_column(Integer, nullable=False)
    stage: Mapped[str] = mapped_column(String(24), default="submission", nullable=False)
    media_kind: Mapped[str] = mapped_column(String(16), default="image", nullable=False)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    storage_path: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    exif_stripped: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    transcript_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    transcript_lang: Mapped[str | None] = mapped_column(String(16), nullable=True)
    transcript_engine: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    retention_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (Index("ix_assignments_grievance_active", "grievance_id", "is_active"),)

    assignment_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[int] = mapped_column(
        ForeignKey("grievances.grievance_id", ondelete="CASCADE"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="RESTRICT"), nullable=False
    )
    assigned_officer_id: Mapped[int] = mapped_column(
        ForeignKey("officers.officer_id", ondelete="RESTRICT"), nullable=False
    )
    assigned_by_officer_id: Mapped[int | None] = mapped_column(
        ForeignKey("officers.officer_id", ondelete="SET NULL"), nullable=True
    )
    assignment_role: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    unassigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WorkOrder(Base):
    __tablename__ = "work_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'dispatched', 'in_progress', 'completed', 'cancelled')",
            name="work_order_status_valid",
        ),
        Index("ix_work_orders_org_status", "org_id", "status"),
    )

    work_order_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[int] = mapped_column(
        ForeignKey("grievances.grievance_id", ondelete="CASCADE"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="RESTRICT"), nullable=False
    )
    assigned_field_officer_id: Mapped[int] = mapped_column(
        ForeignKey("officers.officer_id", ondelete="RESTRICT"), nullable=False
    )
    asset_id: Mapped[int | None] = mapped_column(
        ForeignKey("assets.asset_id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completion_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Appeal(Base):
    __tablename__ = "appeals"
    __table_args__ = (
        CheckConstraint(
            "appeal_type IN ('reopen', 'escalation', 'rejection_review')",
            name="appeal_type_valid",
        ),
        CheckConstraint(
            "status IN ('open', 'under_review', 'upheld', 'dismissed')",
            name="appeal_status_valid",
        ),
        Index("ix_appeals_org_status", "org_id", "status"),
    )

    appeal_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[int] = mapped_column(
        ForeignKey("grievances.grievance_id", ondelete="CASCADE"), nullable=False
    )
    citizen_id: Mapped[int] = mapped_column(
        ForeignKey("citizens.citizen_id", ondelete="RESTRICT"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="RESTRICT"), nullable=False
    )
    appeal_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)
    reviewed_by_officer_id: Mapped[int | None] = mapped_column(
        ForeignKey("officers.officer_id", ondelete="SET NULL"), nullable=True
    )
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_citizen_read", "citizen_id", "is_read"),)

    notification_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recipient_type: Mapped[str] = mapped_column(String(16), default="citizen", nullable=False)
    citizen_id: Mapped[int | None] = mapped_column(
        ForeignKey("citizens.citizen_id", ondelete="CASCADE"), nullable=True
    )
    officer_id: Mapped[int | None] = mapped_column(
        ForeignKey("officers.officer_id", ondelete="CASCADE"), nullable=True
    )
    grievance_id: Mapped[int | None] = mapped_column(
        ForeignKey("grievances.grievance_id", ondelete="CASCADE"), nullable=True
    )
    channel: Mapped[str] = mapped_column(String(16), default="in_app", nullable=False)
    title_en: Mapped[str] = mapped_column(String(200), nullable=False)
    title_kn: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    message_en: Mapped[str] = mapped_column(Text, nullable=False)
    message_kn: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(24), default="delivered", nullable=False)
    retention_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class GrievanceStatusHistory(Base):
    __tablename__ = "grievance_status_history"
    __table_args__ = (
        Index("ix_grievance_status_history_grievance", "grievance_id", "history_id"),
    )

    history_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[int] = mapped_column(
        ForeignKey("grievances.grievance_id", ondelete="CASCADE"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="RESTRICT"), nullable=False
    )
    citizen_id: Mapped[int] = mapped_column(
        ForeignKey("citizens.citizen_id", ondelete="RESTRICT"), nullable=False
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    changed_by_type: Mapped[str] = mapped_column(String(16), nullable=False)
    changed_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
