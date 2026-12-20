"""Add multimodal attachment metadata columns and allow 'video' in whatsapp_messages."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_multimodal_evidence"
down_revision: str | Sequence[str] | None = "0007_grievance_source_dedup"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_WA_TYPES_WITH_VIDEO = (
    "message_type IN ('text', 'interactive_button', 'interactive_list', "
    "'image', 'audio', 'video', 'document', 'location', 'status', 'system')"
)
_WA_TYPES_LEGACY = (
    "message_type IN ('text', 'interactive_button', 'interactive_list', "
    "'image', 'audio', 'document', 'location', 'status', 'system')"
)


def upgrade() -> None:
    bind = op.get_bind()

    with op.batch_alter_table("attachments") as batch_op:
        batch_op.add_column(
            sa.Column(
                "media_kind",
                sa.String(length=16),
                nullable=False,
                server_default="image",
            )
        )
        batch_op.add_column(sa.Column("original_filename", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("transcript_text", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("transcript_lang", sa.String(length=16), nullable=True))
        batch_op.add_column(sa.Column("transcript_engine", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("duration_seconds", sa.Float(), nullable=True))
        if bind.dialect.name == "postgresql":
            batch_op.create_check_constraint(
                "attachment_media_kind_valid",
                "media_kind IN ('image', 'audio', 'video', 'document')",
            )

    bind.execute(
        sa.text(
            "UPDATE attachments SET media_kind = CASE "
            "WHEN mime_type LIKE 'audio/%' THEN 'audio' "
            "WHEN mime_type LIKE 'video/%' THEN 'video' "
            "WHEN mime_type IN ('application/pdf', 'text/plain') THEN 'document' "
            "ELSE 'image' END"
        )
    )

    if bind.dialect.name == "postgresql":
        op.drop_constraint("ck_wa_msg_type", "whatsapp_messages", type_="check")
        op.create_check_constraint("ck_wa_msg_type", "whatsapp_messages", _WA_TYPES_WITH_VIDEO)
    else:
        with op.batch_alter_table(
            "whatsapp_messages",
            naming_convention={"ck": "ck_%(table_name)s_%(constraint_name)s"},
        ) as batch_op:
            batch_op.drop_constraint("ck_wa_msg_type", type_="check")
            batch_op.create_check_constraint("ck_wa_msg_type", _WA_TYPES_WITH_VIDEO)


def downgrade() -> None:
    bind = op.get_bind()

    if bind.dialect.name == "postgresql":
        op.drop_constraint("ck_wa_msg_type", "whatsapp_messages", type_="check")
        op.create_check_constraint("ck_wa_msg_type", "whatsapp_messages", _WA_TYPES_LEGACY)
    else:
        with op.batch_alter_table(
            "whatsapp_messages",
            naming_convention={"ck": "ck_%(table_name)s_%(constraint_name)s"},
        ) as batch_op:
            batch_op.drop_constraint("ck_wa_msg_type", type_="check")
            batch_op.create_check_constraint("ck_wa_msg_type", _WA_TYPES_LEGACY)

    if bind.dialect.name == "postgresql":
        op.drop_constraint("attachment_media_kind_valid", "attachments", type_="check")

    with op.batch_alter_table("attachments") as batch_op:
        batch_op.drop_column("duration_seconds")
        batch_op.drop_column("transcript_engine")
        batch_op.drop_column("transcript_lang")
        batch_op.drop_column("transcript_text")
        batch_op.drop_column("original_filename")
        batch_op.drop_column("media_kind")
