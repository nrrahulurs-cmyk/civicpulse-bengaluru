"""Add encrypted WhatsApp business identity and a durable outbound queue."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_whatsapp_business_user_id"
down_revision: str | Sequence[str] | None = "0010_whatsapp_dashboard_replies"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("whatsapp_sessions", sa.Column("business_user_id_encrypted", sa.String(512)))
    op.add_column("whatsapp_messages", sa.Column("dispatch_spec_json", sa.Text()))
    op.add_column("whatsapp_messages", sa.Column("dispatch_claimed_at", sa.DateTime(timezone=True)))
    op.create_index(
        "ix_whatsapp_dispatch_pending", "whatsapp_messages",
        ["delivery_status", "dispatch_claimed_at", "message_id"],
    )


def downgrade() -> None:
    with op.batch_alter_table("whatsapp_messages") as batch:
        batch.drop_index("ix_whatsapp_dispatch_pending")
        batch.drop_column("dispatch_claimed_at")
        batch.drop_column("dispatch_spec_json")
    with op.batch_alter_table("whatsapp_sessions") as batch:
        batch.drop_column("business_user_id_encrypted")
