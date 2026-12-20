from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.governance import utc_now

STAFF_ROLE_CHECK = (
    "role_code IN ('field_worker', 'ward_officer', 'dept_officer', "
    "'supervisor', 'corp_admin', 'gba_admin', 'auditor')"
)


class Citizen(Base):
    __tablename__ = "citizens"
    __table_args__ = (
        Index("ix_citizens_active_erased", "is_active", "is_erased"),
        UniqueConstraint("oidc_issuer", "oidc_subject", name="uq_citizens_oidc_identity"),
    )

    citizen_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    oidc_subject: Mapped[str | None] = mapped_column(String(128), nullable=True)
    oidc_issuer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    preferred_lang: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_erased: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    erased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consent_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    consent_granted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    password_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    legacy_citizen_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class Officer(Base):
    __tablename__ = "officers"
    __table_args__ = (
        CheckConstraint(STAFF_ROLE_CHECK, name="officer_role_valid"),
        Index("ix_officers_org_role", "org_id", "role_code"),
        UniqueConstraint("oidc_issuer", "oidc_subject", name="uq_officers_oidc_identity"),
    )

    officer_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="RESTRICT"), nullable=False
    )
    jurisdiction_id: Mapped[int | None] = mapped_column(
        ForeignKey("jurisdictions.jurisdiction_id", ondelete="SET NULL"), nullable=True
    )
    ward_id: Mapped[int | None] = mapped_column(
        ForeignKey("wards.ward_id", ondelete="SET NULL"), nullable=True
    )
    role_code: Mapped[str] = mapped_column(String(32), nullable=False)
    employee_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    oidc_subject: Mapped[str | None] = mapped_column(String(128), nullable=True)
    oidc_issuer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    preferred_lang: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mfa_secret_encrypted: Mapped[str | None] = mapped_column(String(512), nullable=True)
    mfa_recovery_codes_hash_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    mfa_enrolled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    approved_by_officer_id: Mapped[int | None] = mapped_column(
        ForeignKey("officers.officer_id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    password_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    legacy_officer_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class StaffScope(Base):
    __tablename__ = "staff_scopes"
    __table_args__ = (
        CheckConstraint(STAFF_ROLE_CHECK, name="staff_scope_role_valid"),
        Index("ix_staff_scopes_officer_active", "officer_id", "is_active"),
        Index("ix_staff_scopes_org_ward", "org_id", "ward_id"),
    )

    scope_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    officer_id: Mapped[int] = mapped_column(
        ForeignKey("officers.officer_id", ondelete="CASCADE"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="CASCADE"), nullable=False
    )
    jurisdiction_id: Mapped[int | None] = mapped_column(
        ForeignKey("jurisdictions.jurisdiction_id", ondelete="SET NULL"), nullable=True
    )
    ward_id: Mapped[int | None] = mapped_column(
        ForeignKey("wards.ward_id", ondelete="SET NULL"), nullable=True
    )
    role_code: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    granted_by_officer_id: Mapped[int | None] = mapped_column(
        ForeignKey("officers.officer_id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class OfficerOnboardingRequest(Base):
    __tablename__ = "officer_onboarding_requests"
    __table_args__ = (
        CheckConstraint(
            "requested_role_code IN ('field_worker', 'ward_officer', 'dept_officer', "
            "'supervisor', 'corp_admin', 'gba_admin', 'auditor')",
            name="onboarding_role_valid",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'activated')",
            name="onboarding_status_valid",
        ),
        Index("ix_onboarding_org_status", "requested_org_id", "status"),
        Index("ix_onboarding_email", "email"),
    )

    request_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    employee_code: Mapped[str] = mapped_column(String(64), nullable=False)
    requested_org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="RESTRICT"), nullable=False
    )
    requested_jurisdiction_id: Mapped[int | None] = mapped_column(
        ForeignKey("jurisdictions.jurisdiction_id", ondelete="SET NULL"), nullable=True
    )
    requested_ward_id: Mapped[int | None] = mapped_column(
        ForeignKey("wards.ward_id", ondelete="SET NULL"), nullable=True
    )
    requested_role_code: Mapped[str] = mapped_column(String(32), nullable=False)
    justification: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    reviewed_by_officer_id: Mapped[int | None] = mapped_column(
        ForeignKey("officers.officer_id", ondelete="SET NULL"), nullable=True
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    activation_token_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    activation_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AccountRecoveryToken(Base):
    __tablename__ = "account_recovery_tokens"
    __table_args__ = (
        CheckConstraint("subject_type IN ('citizen', 'officer')", name="recovery_subject_valid"),
        Index("ix_recovery_subject", "subject_type", "subject_id"),
    )

    recovery_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subject_type: Mapped[str] = mapped_column(String(16), nullable=False)
    subject_id: Mapped[int] = mapped_column(Integer, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    requested_ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class OidcAuthRequest(Base):
    __tablename__ = "oidc_auth_requests"
    __table_args__ = (Index("ix_oidc_auth_requests_expires", "code_expires_at"),)

    state: Mapped[str] = mapped_column(String(96), primary_key=True)
    nonce: Mapped[str] = mapped_column(String(96), nullable=False)
    code_challenge: Mapped[str] = mapped_column(String(128), nullable=False)
    code_challenge_method: Mapped[str] = mapped_column(String(16), default="S256", nullable=False)
    code_verifier: Mapped[str | None] = mapped_column(String(128), nullable=True)
    client_id: Mapped[str] = mapped_column(String(64), nullable=False)
    redirect_uri: Mapped[str] = mapped_column(String(255), nullable=False)
    portal_type: Mapped[str] = mapped_column(String(16), default="citizen", nullable=False)
    authorization_code_hash: Mapped[str | None] = mapped_column(
        String(128), unique=True, nullable=True
    )
    subject_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    subject_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    amr_json: Mapped[str | None] = mapped_column(String(128), nullable=True)
    code_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Permission(Base):
    __tablename__ = "permissions"

    permission_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    resource: Mapped[str] = mapped_column(String(48), nullable=False)
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_code", "permission_id", name="uq_role_permission"),
        CheckConstraint(
            "scope IN ('own', 'assigned', 'ward', 'org', 'all')",
            name="role_perm_scope_valid",
        ),
    )

    role_permission_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_code: Mapped[str] = mapped_column(String(32), nullable=False)
    permission_id: Mapped[int] = mapped_column(
        ForeignKey("permissions.permission_id", ondelete="CASCADE"), nullable=False
    )
    scope: Mapped[str] = mapped_column(String(24), nullable=False)


class UserSession(Base):
    __tablename__ = "user_sessions"
    __table_args__ = (
        Index("ix_user_sessions_subject", "subject_type", "subject_id", "revoked_at"),
        Index("ix_user_sessions_family", "token_family_id"),
    )

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    subject_type: Mapped[str] = mapped_column(String(16), nullable=False)
    subject_id: Mapped[int] = mapped_column(Integer, nullable=False)
    token_family_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    refresh_token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    previous_refresh_token_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    csrf_token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    auth_method: Mapped[str] = mapped_column(String(32), default="oidc_pkce", nullable=False)
    amr_json: Mapped[str] = mapped_column(String(128), default='["pwd"]', nullable=False)
    mfa_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
