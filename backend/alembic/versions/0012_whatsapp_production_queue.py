"""Schedule outbound retries and deduplicate signed webhook envelopes."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_whatsapp_production_queue"
down_revision: str | Sequence[str] | None = "0011_whatsapp_business_user_id"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("whatsapp_messages", sa.Column("dispatch_ready_at", sa.DateTime(timezone=True)))
    op.create_index(
        "ix_whatsapp_session_dispatch_order", "whatsapp_messages",
        ["session_id", "delivery_status", "message_id"],
    )
    with op.batch_alter_table("whatsapp_webhook_events") as batch:
        batch.add_column(sa.Column("ingress_digest", sa.String(64)))
        batch.create_unique_constraint("uq_whatsapp_webhook_events_ingress_digest", ["ingress_digest"])


def downgrade() -> None:
    with op.batch_alter_table("whatsapp_webhook_events") as batch:
        batch.drop_constraint("uq_whatsapp_webhook_events_ingress_digest", type_="unique")
        batch.drop_column("ingress_digest")
    with op.batch_alter_table("whatsapp_messages") as batch:
        batch.drop_index("ix_whatsapp_session_dispatch_order")
        batch.drop_column("dispatch_ready_at")
