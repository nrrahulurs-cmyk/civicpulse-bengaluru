"""Add Fernet-encrypted recipient MSISDN column to whatsapp_sessions for Meta Cloud API replies."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_whatsapp_encrypted_phone"
down_revision: str | Sequence[str] | None = "0005_whatsapp_simulator"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("whatsapp_sessions") as batch_op:
        batch_op.add_column(sa.Column("phone_encrypted", sa.String(length=512), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("whatsapp_sessions") as batch_op:
        batch_op.drop_column("phone_encrypted")
