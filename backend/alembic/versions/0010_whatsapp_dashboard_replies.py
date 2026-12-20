"""Preserve original WhatsApp text and uniquely reserve officer replies."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_whatsapp_dashboard_replies"
down_revision: str | Sequence[str] | None = "0009_whatsapp_free_tracking"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("whatsapp_messages") as batch:
        batch.add_column(sa.Column("original_text", sa.Text()))
        batch.add_column(sa.Column("officer_request_key", sa.String(36)))
        batch.create_unique_constraint("uq_whatsapp_message_officer_request_key", ["officer_request_key"])


def downgrade() -> None:
    with op.batch_alter_table("whatsapp_messages") as batch:
        batch.drop_constraint("uq_whatsapp_message_officer_request_key", type_="unique")
        batch.drop_column("officer_request_key")
        batch.drop_column("original_text")
