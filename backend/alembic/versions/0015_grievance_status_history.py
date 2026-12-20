"""Keep every status a complaint has had."""

import json
from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa

from alembic import op
from app.db.rls import HISTORY_RLS_TABLES, build_rls_statements

revision: str = "0015_grievance_status_history"
down_revision: str | Sequence[str] | None = "0014_telegram_channel"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    history = op.create_table(
        "grievance_status_history",
        sa.Column("history_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "grievance_id", sa.Integer(),
            sa.ForeignKey("grievances.grievance_id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "org_id", sa.Integer(), sa.ForeignKey("organizations.org_id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "citizen_id", sa.Integer(), sa.ForeignKey("citizens.citizen_id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("changed_by_type", sa.String(16), nullable=False),
        sa.Column("changed_by_id", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_grievance_status_history_grievance", "grievance_status_history", ["grievance_id", "history_id"]
    )
    if not op.get_context().as_sql:  # A printed SQL script cannot read the records it would copy.
        _copy_known_history(history)
    if op.get_bind().dialect.name == "postgresql":
        for statement in build_rls_statements(citizen_and_org=HISTORY_RLS_TABLES, org_only=()):
            op.execute(statement)
        # The app can add to the history, and cannot rewrite it.
        op.execute("REVOKE ALL ON grievance_status_history FROM civicpulse_app")
        op.execute("GRANT SELECT, INSERT ON grievance_status_history TO civicpulse_app")
        op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO civicpulse_app")


def _copy_known_history(history: sa.Table) -> None:
    """Fill in the past from each complaint's filing time and from the audit log, and nothing else."""
    bind = op.get_bind()
    complaints = {
        str(row.grievance_id): row
        for row in bind.execute(sa.text("SELECT grievance_id, org_id, citizen_id FROM grievances"))
    }
    grievances = sa.table(
        "grievances", sa.column("grievance_id", sa.Integer), sa.column("created_at", sa.DateTime(timezone=True))
    )
    events = sa.table(
        "audit_events", sa.column("audit_id", sa.Integer), sa.column("event_type", sa.String),
        sa.column("actor_type", sa.String), sa.column("actor_id", sa.Integer),
        sa.column("target_id", sa.String), sa.column("details_json", sa.Text),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )

    def entry(key: str, old: str | None, new: str, by: str, who: int | None, why: str | None, at: datetime) -> dict:
        complaint = complaints[key]
        return {
            "grievance_id": complaint.grievance_id, "org_id": complaint.org_id,
            "citizen_id": complaint.citizen_id, "from_status": old, "to_status": new,
            "changed_by_type": by, "changed_by_id": who, "remark": why, "created_at": at,
        }

    rows = [
        entry(
            str(row.grievance_id), None, "Submitted", "citizen",
            complaints[str(row.grievance_id)].citizen_id, None, row.created_at,
        )
        for row in bind.execute(sa.select(grievances).order_by(grievances.c.grievance_id))
    ]
    for event in bind.execute(
        sa.select(events)
        .where(events.c.event_type.in_(("GRIEVANCE_STATUS_UPDATED", "GRIEVANCE_REOPENED")))
        .order_by(events.c.audit_id)
    ):
        details = json.loads(event.details_json)
        new_status = details.get("to_status") or (
            "Reopened" if event.event_type == "GRIEVANCE_REOPENED" else None
        )
        if event.target_id in complaints and new_status:
            rows.append(entry(
                event.target_id, details.get("from_status"), new_status, event.actor_type, event.actor_id,
                details.get("reason"), event.created_at,
            ))
    if rows:
        op.bulk_insert(history, rows)


def downgrade() -> None:
    op.drop_index("ix_grievance_status_history_grievance", table_name="grievance_status_history")
    op.drop_table("grievance_status_history")
