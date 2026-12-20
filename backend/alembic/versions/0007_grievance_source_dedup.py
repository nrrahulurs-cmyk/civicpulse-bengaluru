"""Add source_channel and intake_dedup_hash columns to grievances table."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_grievance_source_dedup"
down_revision: str | Sequence[str] | None = "0006_whatsapp_encrypted_phone"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()

    with op.batch_alter_table("grievances") as batch_op:
        batch_op.add_column(
            sa.Column(
                "source_channel",
                sa.String(length=24),
                nullable=False,
                server_default="web",
            )
        )
        batch_op.add_column(sa.Column("intake_dedup_hash", sa.String(length=64), nullable=True))
        if bind.dialect.name == "postgresql":
            batch_op.create_check_constraint(
                "grievance_source_channel_valid",
                "source_channel IN ('web', 'whatsapp', 'field_pwa', 'import')",
            )

    op.create_index(
        "ix_grievances_citizen_dedup",
        "grievances",
        ["citizen_id", "intake_dedup_hash"],
    )
    op.create_index("ix_grievances_source_channel", "grievances", ["source_channel"])


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_index("ix_grievances_source_channel", table_name="grievances")
    op.drop_index("ix_grievances_citizen_dedup", table_name="grievances")

    with op.batch_alter_table("grievances") as batch_op:
        if bind.dialect.name == "postgresql":
            batch_op.drop_constraint(
                "ck_grievances_grievance_source_channel_valid", type_="check"
            )
        batch_op.drop_column("intake_dedup_hash")
        batch_op.drop_column("source_channel")
