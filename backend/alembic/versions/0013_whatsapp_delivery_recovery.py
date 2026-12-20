"""Space out webhook processing retries and keep Meta's delivery error codes."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_whatsapp_delivery_recovery"
down_revision: str | Sequence[str] | None = "0012_whatsapp_production_queue"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("whatsapp_messages", sa.Column("provider_error_code", sa.Integer()))
    op.add_column(
        "whatsapp_webhook_events", sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("whatsapp_webhook_events", sa.Column("next_attempt_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    with op.batch_alter_table("whatsapp_webhook_events") as batch:
        batch.drop_column("next_attempt_at")
        batch.drop_column("attempt_count")
    with op.batch_alter_table("whatsapp_messages") as batch:
        batch.drop_column("provider_error_code")
