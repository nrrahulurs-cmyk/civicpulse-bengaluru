"""Persist verified inbound timing, notification preference and approved resolution summaries."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_whatsapp_free_tracking"
down_revision: str | Sequence[str] | None = "0008_multimodal_evidence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("whatsapp_sessions") as batch:
        batch.add_column(sa.Column("last_cloud_inbound_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("status_updates_opted_in", sa.Boolean(), nullable=False,
                                   server_default=sa.false()))
    with op.batch_alter_table("grievances") as batch:
        batch.add_column(sa.Column("resolution_summary_en", sa.Text()))
        batch.add_column(sa.Column("resolution_summary_kn", sa.Text()))


def downgrade() -> None:
    with op.batch_alter_table("grievances") as batch:
        batch.drop_column("resolution_summary_kn")
        batch.drop_column("resolution_summary_en")
    with op.batch_alter_table("whatsapp_sessions") as batch:
        batch.drop_column("status_updates_opted_in")
        batch.drop_column("last_cloud_inbound_at")
