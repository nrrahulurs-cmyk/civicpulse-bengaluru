"""Save Telegram updates before they are acknowledged."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016_telegram_updates"
down_revision: str | Sequence[str] | None = "0015_grievance_status_history"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "telegram_updates",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("bot_id", sa.BigInteger(), nullable=False),
        sa.Column("update_id", sa.BigInteger(), nullable=False),
        sa.Column("sender_digest", sa.String(64), nullable=True),
        sa.Column("payload_encrypted", sa.Text(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(120), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("bot_id", "update_id", name="uq_telegram_updates_bot_update"),
        sa.CheckConstraint(
            "status IN ('pending', 'processed', 'ignored', 'failed')",
            name=op.f("ck_telegram_updates_status_valid"),
        ),
    )
    op.create_index(
        "ix_telegram_updates_queue", "telegram_updates", ["status", "bot_id", "sender_digest", "update_id"]
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON telegram_updates TO civicpulse_app")
        op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO civicpulse_app")


def downgrade() -> None:
    op.drop_index("ix_telegram_updates_queue", table_name="telegram_updates")
    op.drop_table("telegram_updates")
