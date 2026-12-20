"""Remember a chosen language, and a citizen's unanswered question to the staff."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017_telegram_conversation"
down_revision: str | Sequence[str] | None = "0016_telegram_updates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "whatsapp_sessions",
        sa.Column("language_chosen", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("grievances", sa.Column("help_requested_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("grievances", "help_requested_at")
    op.drop_column("whatsapp_sessions", "language_chosen")
