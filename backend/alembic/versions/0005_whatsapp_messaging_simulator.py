"""Add WhatsApp messaging sessions, messages, and webhook ledger tables."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_whatsapp_simulator"
down_revision: str | Sequence[str] | None = "0004_oidc_identity_rbac_mfa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()

    op.create_table(
        "whatsapp_sessions",
        sa.Column("session_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("phone_hmac", sa.String(length=64), nullable=False),
        sa.Column("masked_phone", sa.String(length=32), nullable=False),
        sa.Column("citizen_id", sa.Integer(), nullable=True),
        sa.Column("preferred_lang", sa.String(length=8), nullable=False, server_default="en"),
        sa.Column("current_state", sa.String(length=64), nullable=False, server_default="welcome"),
        sa.Column("draft_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("active_grievance_id", sa.Integer(), nullable=True),
        sa.Column("is_interrupted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("chaos_config_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["citizen_id"], ["citizens.citizen_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["active_grievance_id"], ["grievances.grievance_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("session_id"),
        sa.UniqueConstraint("phone_hmac"),
    )
    op.create_index("ix_whatsapp_sessions_citizen", "whatsapp_sessions", ["citizen_id"])
    op.create_index("ix_whatsapp_sessions_state", "whatsapp_sessions", ["current_state"])

    op.create_table(
        "whatsapp_messages",
        sa.Column("message_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("wa_message_id", sa.String(length=128), nullable=False),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("message_type", sa.String(length=32), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("payload_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("media_path", sa.String(length=255), nullable=True),
        sa.Column("media_mime", sa.String(length=64), nullable=True),
        sa.Column("media_sha256", sa.String(length=64), nullable=True),
        sa.Column("grievance_id", sa.Integer(), nullable=True),
        sa.Column(
            "delivery_status", sa.String(length=24), nullable=False, server_default="received"
        ),
        sa.Column("delivery_error", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("direction IN ('inbound', 'outbound')", name="ck_wa_msg_direction"),
        sa.CheckConstraint(
            "message_type IN ('text', 'interactive_button', 'interactive_list', "
            "'image', 'audio', 'document', 'location', 'status', 'system')",
            name="ck_wa_msg_type",
        ),
        sa.CheckConstraint(
            "delivery_status IN ('received', 'queued', 'sent', 'delivered', 'read', 'failed')",
            name="ck_wa_delivery_status",
        ),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.grievance_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["session_id"], ["whatsapp_sessions.session_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("message_id"),
        sa.UniqueConstraint("wa_message_id"),
    )
    op.create_index(
        "ix_whatsapp_messages_session_created",
        "whatsapp_messages",
        ["session_id", "created_at"],
    )
    op.create_index("ix_whatsapp_messages_grievance", "whatsapp_messages", ["grievance_id"])

    op.create_table(
        "whatsapp_webhook_events",
        sa.Column("event_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("wa_message_id", sa.String(length=128), nullable=True),
        sa.Column("signature_valid", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("outcome", sa.String(length=48), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=False, server_default="200"),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("raw_payload_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("event_id"),
    )
    op.create_index(
        "ix_whatsapp_webhook_events_wa_id", "whatsapp_webhook_events", ["wa_message_id"]
    )
    op.create_index(
        "ix_whatsapp_webhook_events_received", "whatsapp_webhook_events", ["received_at"]
    )

    if bind.dialect.name == "postgresql":
        op.execute(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO civicpulse_app"
        )
        op.execute(
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO civicpulse_app"
        )


def downgrade() -> None:
    op.drop_index("ix_whatsapp_webhook_events_received", table_name="whatsapp_webhook_events")
    op.drop_index("ix_whatsapp_webhook_events_wa_id", table_name="whatsapp_webhook_events")
    op.drop_table("whatsapp_webhook_events")

    op.drop_index("ix_whatsapp_messages_grievance", table_name="whatsapp_messages")
    op.drop_index("ix_whatsapp_messages_session_created", table_name="whatsapp_messages")
    op.drop_table("whatsapp_messages")

    op.drop_index("ix_whatsapp_sessions_state", table_name="whatsapp_sessions")
    op.drop_index("ix_whatsapp_sessions_citizen", table_name="whatsapp_sessions")
    op.drop_table("whatsapp_sessions")
