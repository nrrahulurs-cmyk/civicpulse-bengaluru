"""Add TG-08 satisfaction feedback, SLA delay tracking, notification preferences, dedup, and unreachable-chat state."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0019_tg08_lifecycle"
down_revision: str | Sequence[str] | None = "0018_grievance_intake_key"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("grievances") as batch:
        batch.add_column(sa.Column("satisfaction_rating", sa.SmallInteger(), nullable=True))
        batch.add_column(sa.Column("satisfaction_comment", sa.Text(), nullable=True))
        batch.add_column(sa.Column("satisfaction_channel", sa.String(16), nullable=True))
        batch.add_column(sa.Column("satisfaction_submitted_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(
            sa.Column("sla_delay_notified_level", sa.SmallInteger(), server_default="0", nullable=False)
        )
        batch.create_check_constraint(
            op.f("ck_grievances_satisfaction_rating_valid"),
            "satisfaction_rating IS NULL OR (satisfaction_rating >= 1 AND satisfaction_rating <= 5)",
        )

    with op.batch_alter_table("whatsapp_sessions") as batch:
        batch.add_column(
            sa.Column("notification_prefs_json", sa.Text(), server_default="{}", nullable=False)
        )
        batch.add_column(sa.Column("bot_unreachable_reason", sa.String(32), nullable=True))
        batch.add_column(sa.Column("bot_unreachable_at", sa.DateTime(timezone=True), nullable=True))

    with op.batch_alter_table("whatsapp_messages") as batch:
        batch.add_column(sa.Column("notification_dedup_key", sa.String(96), nullable=True))
        batch.create_unique_constraint(
            "uq_whatsapp_messages_notification_dedup_key", ["notification_dedup_key"]
        )


def downgrade() -> None:
    with op.batch_alter_table("whatsapp_messages") as batch:
        batch.drop_constraint("uq_whatsapp_messages_notification_dedup_key", type_="unique")
        batch.drop_column("notification_dedup_key")

    with op.batch_alter_table("whatsapp_sessions") as batch:
        batch.drop_column("bot_unreachable_at")
        batch.drop_column("bot_unreachable_reason")
        batch.drop_column("notification_prefs_json")

    with op.batch_alter_table("grievances") as batch:
        batch.drop_constraint(op.f("ck_grievances_satisfaction_rating_valid"), type_="check")
        batch.drop_column("sla_delay_notified_level")
        batch.drop_column("satisfaction_submitted_at")
        batch.drop_column("satisfaction_channel")
        batch.drop_column("satisfaction_comment")
        batch.drop_column("satisfaction_rating")
