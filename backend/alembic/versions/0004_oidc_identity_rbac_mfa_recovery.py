"""Add OIDC identity, TOTP MFA, multi-scope RBAC, officer onboarding, and recovery tables."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_oidc_identity_rbac_mfa"
down_revision: str | Sequence[str] | None = "0003_legacy_under_review"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()

    with op.batch_alter_table("citizens") as batch_op:
        batch_op.add_column(sa.Column("oidc_subject", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("oidc_issuer", sa.String(length=255), nullable=True))
        batch_op.add_column(
            sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(
            sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_unique_constraint(
            "uq_citizens_oidc_identity", ["oidc_issuer", "oidc_subject"]
        )

    with op.batch_alter_table("officers") as batch_op:
        batch_op.add_column(sa.Column("oidc_subject", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("oidc_issuer", sa.String(length=255), nullable=True))
        batch_op.add_column(
            sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(
            sa.Column("mfa_secret_encrypted", sa.String(length=512), nullable=True)
        )
        batch_op.add_column(
            sa.Column("mfa_recovery_codes_hash_json", sa.Text(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("mfa_enrolled_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(sa.Column("approved_by_officer_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(
            sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_officers_approved_by_officer_id",
            "officers",
            ["approved_by_officer_id"],
            ["officer_id"],
            ondelete="SET NULL",
        )
        batch_op.create_unique_constraint(
            "uq_officers_oidc_identity", ["oidc_issuer", "oidc_subject"]
        )

    with op.batch_alter_table("user_sessions") as batch_op:
        batch_op.add_column(
            sa.Column("token_family_id", sa.String(length=64), nullable=False, server_default="")
        )
        batch_op.add_column(
            sa.Column("previous_refresh_token_hash", sa.String(length=128), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "auth_method", sa.String(length=32), nullable=False, server_default="oidc_pkce"
            )
        )
        batch_op.add_column(
            sa.Column("amr_json", sa.String(length=128), nullable=False, server_default='["pwd"]')
        )
        batch_op.add_column(
            sa.Column("mfa_verified", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column("ip_hash", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("user_agent", sa.String(length=255), nullable=True))
        batch_op.add_column(
            sa.Column(
                "last_seen_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            )
        )
        batch_op.create_index("ix_user_sessions_family", ["token_family_id"])

    op.create_table(
        "staff_scopes",
        sa.Column("scope_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("officer_id", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("jurisdiction_id", sa.Integer(), nullable=True),
        sa.Column("ward_id", sa.Integer(), nullable=True),
        sa.Column("role_code", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("granted_by_officer_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "role_code IN ('field_worker', 'ward_officer', 'dept_officer', "
            "'supervisor', 'corp_admin', 'gba_admin', 'auditor')",
            name="ck_staff_scopes_staff_scope_role_valid",
        ),
        sa.ForeignKeyConstraint(["officer_id"], ["officers.officer_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.org_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["jurisdiction_id"], ["jurisdictions.jurisdiction_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["ward_id"], ["wards.ward_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["granted_by_officer_id"], ["officers.officer_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("scope_id"),
    )
    op.create_index("ix_staff_scopes_officer_active", "staff_scopes", ["officer_id", "is_active"])
    op.create_index("ix_staff_scopes_org_ward", "staff_scopes", ["org_id", "ward_id"])

    op.create_table(
        "officer_onboarding_requests",
        sa.Column("request_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("employee_code", sa.String(length=64), nullable=False),
        sa.Column("requested_org_id", sa.Integer(), nullable=False),
        sa.Column("requested_jurisdiction_id", sa.Integer(), nullable=True),
        sa.Column("requested_ward_id", sa.Integer(), nullable=True),
        sa.Column("requested_role_code", sa.String(length=32), nullable=False),
        sa.Column("justification", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("reviewed_by_officer_id", sa.Integer(), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("activation_token_hash", sa.String(length=128), nullable=True),
        sa.Column("activation_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "requested_role_code IN ('field_worker', 'ward_officer', 'dept_officer', "
            "'supervisor', 'corp_admin', 'gba_admin', 'auditor')",
            name="ck_officer_onboarding_requests_onboarding_role_valid",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'activated')",
            name="ck_officer_onboarding_requests_onboarding_status_valid",
        ),
        sa.ForeignKeyConstraint(
            ["requested_org_id"], ["organizations.org_id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["requested_jurisdiction_id"],
            ["jurisdictions.jurisdiction_id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["requested_ward_id"], ["wards.ward_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["reviewed_by_officer_id"], ["officers.officer_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("request_id"),
    )
    op.create_index(
        "ix_onboarding_org_status",
        "officer_onboarding_requests",
        ["requested_org_id", "status"],
    )
    op.create_index("ix_onboarding_email", "officer_onboarding_requests", ["email"])

    op.create_table(
        "account_recovery_tokens",
        sa.Column("recovery_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("subject_type", sa.String(length=16), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("requested_ip_hash", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "subject_type IN ('citizen', 'officer')",
            name="ck_account_recovery_tokens_recovery_subject_valid",
        ),
        sa.PrimaryKeyConstraint("recovery_id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_recovery_subject", "account_recovery_tokens", ["subject_type", "subject_id"])

    op.create_table(
        "oidc_auth_requests",
        sa.Column("state", sa.String(length=96), nullable=False),
        sa.Column("nonce", sa.String(length=96), nullable=False),
        sa.Column("code_challenge", sa.String(length=128), nullable=False),
        sa.Column(
            "code_challenge_method", sa.String(length=16), nullable=False, server_default="S256"
        ),
        sa.Column("code_verifier", sa.String(length=128), nullable=True),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("redirect_uri", sa.String(length=255), nullable=False),
        sa.Column("portal_type", sa.String(length=16), nullable=False, server_default="citizen"),
        sa.Column("authorization_code_hash", sa.String(length=128), nullable=True),
        sa.Column("subject_type", sa.String(length=16), nullable=True),
        sa.Column("subject_id", sa.Integer(), nullable=True),
        sa.Column("amr_json", sa.String(length=128), nullable=True),
        sa.Column("code_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("state"),
        sa.UniqueConstraint("authorization_code_hash"),
    )
    op.create_index("ix_oidc_auth_requests_expires", "oidc_auth_requests", ["code_expires_at"])

    if bind.dialect.name == "postgresql":
        op.execute(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO civicpulse_app"
        )
        op.execute(
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO civicpulse_app"
        )


def downgrade() -> None:
    op.drop_index("ix_oidc_auth_requests_expires", table_name="oidc_auth_requests")
    op.drop_table("oidc_auth_requests")

    op.drop_index("ix_recovery_subject", table_name="account_recovery_tokens")
    op.drop_table("account_recovery_tokens")

    op.drop_index("ix_onboarding_email", table_name="officer_onboarding_requests")
    op.drop_index("ix_onboarding_org_status", table_name="officer_onboarding_requests")
    op.drop_table("officer_onboarding_requests")

    op.drop_index("ix_staff_scopes_org_ward", table_name="staff_scopes")
    op.drop_index("ix_staff_scopes_officer_active", table_name="staff_scopes")
    op.drop_table("staff_scopes")

    with op.batch_alter_table("user_sessions") as batch_op:
        batch_op.drop_index("ix_user_sessions_family")
        batch_op.drop_column("last_seen_at")
        batch_op.drop_column("user_agent")
        batch_op.drop_column("ip_hash")
        batch_op.drop_column("mfa_verified")
        batch_op.drop_column("amr_json")
        batch_op.drop_column("auth_method")
        batch_op.drop_column("previous_refresh_token_hash")
        batch_op.drop_column("token_family_id")

    with op.batch_alter_table("officers") as batch_op:
        batch_op.drop_constraint("uq_officers_oidc_identity", type_="unique")
        batch_op.drop_constraint("fk_officers_approved_by_officer_id", type_="foreignkey")
        batch_op.drop_column("password_changed_at")
        batch_op.drop_column("approved_at")
        batch_op.drop_column("approved_by_officer_id")
        batch_op.drop_column("mfa_enrolled_at")
        batch_op.drop_column("mfa_recovery_codes_hash_json")
        batch_op.drop_column("mfa_secret_encrypted")
        batch_op.drop_column("mfa_enabled")
        batch_op.drop_column("oidc_issuer")
        batch_op.drop_column("oidc_subject")

    with op.batch_alter_table("citizens") as batch_op:
        batch_op.drop_constraint("uq_citizens_oidc_identity", type_="unique")
        batch_op.drop_column("password_changed_at")
        batch_op.drop_column("mfa_enabled")
        batch_op.drop_column("oidc_issuer")
        batch_op.drop_column("oidc_subject")
