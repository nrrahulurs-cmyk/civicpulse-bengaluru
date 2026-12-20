"""Let Telegram conversations share the messaging tables and grievance intake."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014_telegram_channel"
down_revision: str | Sequence[str] | None = "0013_whatsapp_delivery_recovery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SOURCE_CHECK = "ck_grievances_grievance_source_channel_valid"
_SOURCES = "'web', 'whatsapp', 'field_pwa', 'import'"


def _allow_sources(sources: str) -> None:
    # Migration 0007 created this check only on PostgreSQL.
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint(op.f(_SOURCE_CHECK), "grievances", type_="check")
        op.create_check_constraint(op.f(_SOURCE_CHECK), "grievances", f"source_channel IN ({sources})")


def upgrade() -> None:
    with op.batch_alter_table("whatsapp_sessions") as batch:
        batch.add_column(sa.Column("channel", sa.String(16), nullable=False, server_default="whatsapp"))
        batch.create_check_constraint(
            op.f("ck_whatsapp_sessions_ck_wa_session_channel"), "channel IN ('whatsapp', 'telegram')"
        )
    _allow_sources(f"{_SOURCES}, 'telegram'")


def downgrade() -> None:
    # Fails while Telegram complaints exist, rather than relabelling where they came from.
    _allow_sources(_SOURCES)
    with op.batch_alter_table("whatsapp_sessions") as batch:
        batch.drop_constraint(op.f("ck_whatsapp_sessions_ck_wa_session_channel"), type_="check")
        batch.drop_column("channel")
