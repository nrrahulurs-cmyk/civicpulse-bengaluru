"""One key per confirmed Telegram summary, so a repeated confirmation cannot file twice."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0018_grievance_intake_key"
down_revision: str | Sequence[str] | None = "0017_telegram_conversation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("grievances") as batch:
        batch.add_column(sa.Column("intake_key", sa.String(64), nullable=True))
        batch.create_unique_constraint("uq_grievances_intake_key", ["intake_key"])


def downgrade() -> None:
    with op.batch_alter_table("grievances") as batch:
        batch.drop_constraint("uq_grievances_intake_key", type_="unique")
        batch.drop_column("intake_key")
