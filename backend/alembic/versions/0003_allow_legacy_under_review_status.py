"""Allow transitional 'Under Review' status for legacy officer portal compatibility."""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_legacy_under_review"
down_revision: str | Sequence[str] | None = "0002_pg_extensions_rls_policies"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.drop_constraint("ck_grievances_grievance_status_valid", "grievances", type_="check")
    op.create_check_constraint(
        "ck_grievances_grievance_status_valid",
        "grievances",
        "status IN ('Submitted', 'Under Review', 'Triaged', 'Assigned', 'Field Inspection', "
        "'In Progress', 'Pending Verification', 'Resolved', 'Escalated', 'Reopened', 'Rejected')",
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("UPDATE grievances SET status = 'Triaged' WHERE status = 'Under Review'")
    op.drop_constraint("ck_grievances_grievance_status_valid", "grievances", type_="check")
    op.create_check_constraint(
        "ck_grievances_grievance_status_valid",
        "grievances",
        "status IN ('Submitted', 'Triaged', 'Assigned', 'Field Inspection', "
        "'In Progress', 'Pending Verification', 'Resolved', 'Escalated', 'Reopened', 'Rejected')",
    )
