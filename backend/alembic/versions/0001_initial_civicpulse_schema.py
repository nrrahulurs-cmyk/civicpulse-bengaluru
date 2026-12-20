"""Initial normalized CivicPulse Bengaluru schema."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.db.types import EmbeddingVectorType, GeoPointType, GeoPolygonType

revision: str = "0001_initial_civicpulse_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "organizations",
        sa.Column("org_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("org_type", sa.String(length=32), nullable=False),
        sa.Column("name_en", sa.String(length=160), nullable=False),
        sa.Column("name_kn", sa.String(length=200), nullable=False),
        sa.Column("parent_org_id", sa.Integer(), nullable=True),
        sa.Column("helpline", sa.String(length=32), nullable=True),
        sa.Column("portal_url", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "org_type IN ('authority', 'corporation', 'parastatal_agency', 'department')",
            name="ck_organizations_org_type_valid",
        ),
        sa.ForeignKeyConstraint(
            ["parent_org_id"], ["organizations.org_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("org_id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_organizations_org_type", "organizations", ["org_type"])

    op.create_table(
        "jurisdictions",
        sa.Column("jurisdiction_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("jurisdiction_type", sa.String(length=32), nullable=False),
        sa.Column("name_en", sa.String(length=160), nullable=False),
        sa.Column("name_kn", sa.String(length=200), nullable=False),
        sa.Column("official_ward_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("geom", GeoPolygonType(), nullable=True),
        sa.Column("dataset_version", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.org_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("jurisdiction_id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_jurisdictions_org_id", "jurisdictions", ["org_id"])

    op.create_table(
        "wards",
        sa.Column("ward_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("jurisdiction_id", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("ward_number", sa.Integer(), nullable=False),
        sa.Column("name_en", sa.String(length=160), nullable=False),
        sa.Column("name_kn", sa.String(length=200), nullable=False),
        sa.Column("bbox_min_lat", sa.Float(), nullable=True),
        sa.Column("bbox_min_lon", sa.Float(), nullable=True),
        sa.Column("bbox_max_lat", sa.Float(), nullable=True),
        sa.Column("bbox_max_lon", sa.Float(), nullable=True),
        sa.Column("geom", GeoPolygonType(), nullable=True),
        sa.Column("source_dataset", sa.String(length=120), nullable=False),
        sa.Column("dataset_version", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["jurisdiction_id"], ["jurisdictions.jurisdiction_id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.org_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("ward_id"),
        sa.UniqueConstraint("org_id", "ward_number", name="uq_wards_org_ward_number"),
    )
    op.create_index(
        "ix_wards_bbox",
        "wards",
        ["bbox_min_lat", "bbox_max_lat", "bbox_min_lon", "bbox_max_lon"],
    )

    op.create_table(
        "citizens",
        sa.Column("citizen_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("preferred_lang", sa.String(length=8), nullable=False, server_default="en"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_erased", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("erased_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consent_version", sa.String(length=32), nullable=True),
        sa.Column("consent_granted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_login_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("legacy_citizen_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("citizen_id"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("legacy_citizen_id"),
    )
    op.create_index("ix_citizens_active_erased", "citizens", ["is_active", "is_erased"])

    op.create_table(
        "officers",
        sa.Column("officer_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("jurisdiction_id", sa.Integer(), nullable=True),
        sa.Column("ward_id", sa.Integer(), nullable=True),
        sa.Column("role_code", sa.String(length=32), nullable=False),
        sa.Column("employee_code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("preferred_lang", sa.String(length=8), nullable=False, server_default="en"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("failed_login_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("legacy_officer_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "role_code IN ('field_worker', 'ward_officer', 'dept_officer', "
            "'supervisor', 'corp_admin', 'gba_admin', 'auditor')",
            name="ck_officers_officer_role_valid",
        ),
        sa.ForeignKeyConstraint(
            ["jurisdiction_id"], ["jurisdictions.jurisdiction_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.org_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ward_id"], ["wards.ward_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("officer_id"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("employee_code"),
        sa.UniqueConstraint("legacy_officer_id"),
    )
    op.create_index("ix_officers_org_role", "officers", ["org_id", "role_code"])

    op.create_table(
        "permissions",
        sa.Column("permission_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("resource", sa.String(length=48), nullable=False),
        sa.Column("action", sa.String(length=48), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.PrimaryKeyConstraint("permission_id"),
        sa.UniqueConstraint("code"),
    )

    op.create_table(
        "role_permissions",
        sa.Column("role_permission_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("role_code", sa.String(length=32), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.Column("scope", sa.String(length=24), nullable=False),
        sa.CheckConstraint(
            "scope IN ('own', 'assigned', 'ward', 'org', 'all')",
            name="ck_role_permissions_role_perm_scope_valid",
        ),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.permission_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("role_permission_id"),
        sa.UniqueConstraint("role_code", "permission_id", name="uq_role_permission"),
    )

    op.create_table(
        "user_sessions",
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("subject_type", sa.String(length=16), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=128), nullable=False),
        sa.Column("csrf_token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("session_id"),
    )
    op.create_index(
        "ix_user_sessions_subject", "user_sessions", ["subject_type", "subject_id", "revoked_at"]
    )

    op.create_table(
        "assets",
        sa.Column("asset_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("ward_id", sa.Integer(), nullable=True),
        sa.Column("asset_code", sa.String(length=64), nullable=False),
        sa.Column("asset_type", sa.String(length=40), nullable=False),
        sa.Column("name_en", sa.String(length=160), nullable=False),
        sa.Column("name_kn", sa.String(length=200), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("location_geom", GeoPointType(), nullable=True),
        sa.Column("condition_status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.org_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ward_id"], ["wards.ward_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("asset_id"),
        sa.UniqueConstraint("asset_code"),
    )
    op.create_index("ix_assets_org_ward", "assets", ["org_id", "ward_id"])

    op.create_table(
        "sla_policies",
        sa.Column("sla_policy_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=True),
        sa.Column("category_code", sa.String(length=48), nullable=False),
        sa.Column("priority", sa.String(length=24), nullable=False),
        sa.Column("sla_hours", sa.Integer(), nullable=False),
        sa.Column("escalation_l1_hours", sa.Integer(), nullable=False),
        sa.Column("escalation_l2_hours", sa.Integer(), nullable=False),
        sa.Column("is_demo_baseline", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("sla_hours > 0", name="ck_sla_policies_sla_hours_positive"),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.org_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("sla_policy_id"),
        sa.UniqueConstraint("org_id", "category_code", "priority", name="uq_sla_org_cat_priority"),
    )

    op.create_table(
        "grievances",
        sa.Column("grievance_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tracking_code", sa.String(length=40), nullable=False),
        sa.Column("citizen_id", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("jurisdiction_id", sa.Integer(), nullable=True),
        sa.Column("ward_id", sa.Integer(), nullable=True),
        sa.Column("sla_policy_id", sa.Integer(), nullable=True),
        sa.Column("category_code", sa.String(length=48), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=8), nullable=False, server_default="en"),
        sa.Column("location_text", sa.String(length=255), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("location_geom", GeoPointType(), nullable=True),
        sa.Column("embedding", EmbeddingVectorType(384), nullable=True),
        sa.Column("priority", sa.String(length=24), nullable=False),
        sa.Column("priority_reason", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("routing_disposition", sa.String(length=48), nullable=False),
        sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sla_paused_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("escalation_level", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reopen_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_of_grievance_id", sa.Integer(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("legacy_grievance_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "priority IN ('Critical', 'High', 'Medium', 'Low')",
            name="ck_grievances_grievance_priority_valid",
        ),
        sa.CheckConstraint(
            "status IN ('Submitted', 'Triaged', 'Assigned', 'Field Inspection', "
            "'In Progress', 'Pending Verification', 'Resolved', 'Escalated', 'Reopened', 'Rejected')",
            name="ck_grievances_grievance_status_valid",
        ),
        sa.ForeignKeyConstraint(["citizen_id"], ["citizens.citizen_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["duplicate_of_grievance_id"], ["grievances.grievance_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["jurisdiction_id"], ["jurisdictions.jurisdiction_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.org_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["sla_policy_id"], ["sla_policies.sla_policy_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["ward_id"], ["wards.ward_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("grievance_id"),
        sa.UniqueConstraint("legacy_grievance_id"),
        sa.UniqueConstraint("tracking_code"),
    )
    op.create_index("ix_grievances_org_status", "grievances", ["org_id", "status"])
    op.create_index("ix_grievances_citizen_created", "grievances", ["citizen_id", "created_at"])
    op.create_index("ix_grievances_ward_status", "grievances", ["ward_id", "status"])

    op.create_table(
        "attachments",
        sa.Column("attachment_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("grievance_id", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("uploaded_by_type", sa.String(length=16), nullable=False),
        sa.Column("uploaded_by_id", sa.Integer(), nullable=False),
        sa.Column("stage", sa.String(length=24), nullable=False),
        sa.Column("storage_path", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=64), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("sha256_checksum", sa.String(length=64), nullable=False),
        sa.Column("exif_stripped", sa.Boolean(), nullable=False),
        sa.Column("retention_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.grievance_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.org_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("attachment_id"),
    )
    op.create_index("ix_attachments_grievance_stage", "attachments", ["grievance_id", "stage"])

    op.create_table(
        "assignments",
        sa.Column("assignment_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("grievance_id", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("assigned_officer_id", sa.Integer(), nullable=False),
        sa.Column("assigned_by_officer_id", sa.Integer(), nullable=True),
        sa.Column("assignment_role", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("unassigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["assigned_by_officer_id"], ["officers.officer_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["assigned_officer_id"], ["officers.officer_id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.grievance_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.org_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("assignment_id"),
    )
    op.create_index("ix_assignments_grievance_active", "assignments", ["grievance_id", "is_active"])

    op.create_table(
        "work_orders",
        sa.Column("work_order_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("grievance_id", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("assigned_field_officer_id", sa.Integer(), nullable=False),
        sa.Column("asset_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completion_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'dispatched', 'in_progress', 'completed', 'cancelled')",
            name="ck_work_orders_work_order_status_valid",
        ),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.asset_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["assigned_field_officer_id"], ["officers.officer_id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.grievance_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.org_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("work_order_id"),
    )
    op.create_index("ix_work_orders_org_status", "work_orders", ["org_id", "status"])

    op.create_table(
        "appeals",
        sa.Column("appeal_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("grievance_id", sa.Integer(), nullable=False),
        sa.Column("citizen_id", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("appeal_type", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("reviewed_by_officer_id", sa.Integer(), nullable=True),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "appeal_type IN ('reopen', 'escalation', 'rejection_review')",
            name="ck_appeals_appeal_type_valid",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'under_review', 'upheld', 'dismissed')",
            name="ck_appeals_appeal_status_valid",
        ),
        sa.ForeignKeyConstraint(["citizen_id"], ["citizens.citizen_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.grievance_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.org_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["reviewed_by_officer_id"], ["officers.officer_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("appeal_id"),
    )
    op.create_index("ix_appeals_org_status", "appeals", ["org_id", "status"])

    op.create_table(
        "notifications",
        sa.Column("notification_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("recipient_type", sa.String(length=16), nullable=False),
        sa.Column("citizen_id", sa.Integer(), nullable=True),
        sa.Column("officer_id", sa.Integer(), nullable=True),
        sa.Column("grievance_id", sa.Integer(), nullable=True),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("title_en", sa.String(length=200), nullable=False),
        sa.Column("title_kn", sa.String(length=240), nullable=False),
        sa.Column("message_en", sa.Text(), nullable=False),
        sa.Column("message_kn", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("delivery_status", sa.String(length=24), nullable=False),
        sa.Column("retention_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["citizen_id"], ["citizens.citizen_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.grievance_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["officer_id"], ["officers.officer_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("notification_id"),
    )
    op.create_index(
        "ix_notifications_citizen_read", "notifications", ["citizen_id", "is_read"]
    )

    op.create_table(
        "ai_evaluations",
        sa.Column("evaluation_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("grievance_id", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("model_version", sa.String(length=32), nullable=False),
        sa.Column("predicted_category", sa.String(length=48), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("needs_review", sa.Boolean(), nullable=False),
        sa.Column("top_predictions_json", sa.Text(), nullable=False),
        sa.Column("explanation_terms_json", sa.Text(), nullable=False),
        sa.Column("advisory_only", sa.Boolean(), nullable=False),
        sa.Column("overridden_by_officer_id", sa.Integer(), nullable=True),
        sa.Column("override_category", sa.String(length=48), nullable=True),
        sa.Column("override_priority", sa.String(length=24), nullable=True),
        sa.Column("override_reason", sa.Text(), nullable=True),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("overridden_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.grievance_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.org_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["overridden_by_officer_id"], ["officers.officer_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("evaluation_id"),
    )
    op.create_index("ix_ai_evaluations_grievance", "ai_evaluations", ["grievance_id"])

    op.create_table(
        "audit_events",
        sa.Column("audit_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("actor_type", sa.String(length=24), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("actor_role", sa.String(length=32), nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=True),
        sa.Column("target_type", sa.String(length=48), nullable=False),
        sa.Column("target_id", sa.String(length=64), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=False),
        sa.Column("prev_hash", sa.String(length=64), nullable=False),
        sa.Column("entry_hash", sa.String(length=64), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("audit_id"),
    )
    op.create_index("ix_audit_events_org_created", "audit_events", ["org_id", "created_at"])
    op.create_index("ix_audit_events_target", "audit_events", ["target_type", "target_id"])

    op.create_table(
        "retention_policies",
        sa.Column("policy_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("table_name", sa.String(length=64), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=24), nullable=False),
        sa.Column("legal_basis", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("policy_id"),
        sa.UniqueConstraint("table_name"),
    )


def downgrade() -> None:
    for table in (
        "retention_policies",
        "audit_events",
        "ai_evaluations",
        "notifications",
        "appeals",
        "work_orders",
        "assignments",
        "attachments",
        "grievances",
        "sla_policies",
        "assets",
        "user_sessions",
        "role_permissions",
        "permissions",
        "officers",
        "citizens",
        "wards",
        "jurisdictions",
        "organizations",
    ):
        op.drop_table(table)
