"""Centralized 8-role RBAC, jurisdiction scope enforcement, CSRF, and admin MFA gates."""

from __future__ import annotations

import hmac
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.oidc import verify_oidc_jwt
from app.auth.recovery import hash_opaque_secret
from app.auth.sessions import ACCESS_COOKIE_NAME
from app.core.config import Settings, get_settings
from app.db.base import get_db_session
from app.db.models import (
    Assignment,
    Citizen,
    Grievance,
    Officer,
    Permission,
    RolePermission,
    StaffScope,
    UserSession,
    WorkOrder,
)

ADMIN_MFA_REQUIRED_ROLES = frozenset({"gba_admin", "corp_admin"})
MUTATING_HTTP_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


@dataclass(frozen=True)
class Principal:
    subject_type: str
    user_id: int
    role_code: str
    email: str
    name: str
    session_id: str
    org_id: int | None
    org_ids: frozenset[int]
    jurisdiction_ids: frozenset[int]
    ward_ids: frozenset[int]
    mfa_verified: bool
    mfa_enrolled: bool
    amr: tuple[str, ...]
    auth_via_cookie: bool

    @property
    def is_admin(self) -> bool:
        return self.role_code == "gba_admin"

    @property
    def is_staff(self) -> bool:
        return self.subject_type == "officer" and self.role_code != "citizen"


def _resolve_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    return app_settings if isinstance(app_settings, Settings) else get_settings()


def _extract_token_and_transport(request: Request) -> tuple[str | None, bool]:
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        if token:
            return token, False

    cookie_token = request.cookies.get(ACCESS_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip(), True

    return None, False


def _authenticate_principal(
    request: Request,
    db: Session,
    *,
    allow_unverified_admin_mfa: bool = False,
) -> Principal:
    settings = _resolve_settings(request)
    token, via_cookie = _extract_token_and_transport(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    claims = verify_oidc_jwt(
        token,
        settings=settings,
        expected_typ="Bearer",
        allow_bff_session=True,
    )
    session_id = str(claims.get("sid") or "")
    if not session_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing tracked session identifier (sid).",
        )

    session_row = db.get(UserSession, session_id)
    now = datetime.now(UTC)
    if session_row is None or session_row.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked or expired.",
        )
    sess_exp = (
        session_row.expires_at.replace(tzinfo=UTC)
        if session_row.expires_at.tzinfo is None
        else session_row.expires_at
    )
    if sess_exp <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired.",
        )

    if via_cookie and request.method.upper() in MUTATING_HTTP_METHODS:
        csrf_header = (request.headers.get("X-CSRF-Token") or "").strip()
        if not csrf_header or not hmac.compare_digest(
            hash_opaque_secret(csrf_header), session_row.csrf_token_hash
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Missing or invalid CSRF token (X-CSRF-Token).",
            )

    subject_type = session_row.subject_type
    subject_id = session_row.subject_id

    if subject_type == "citizen":
        cit = db.get(Citizen, subject_id)
        if cit is None or not cit.is_active or cit.is_erased:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Citizen account is inactive or erased.",
            )
        locked_until = (
            cit.locked_until.replace(tzinfo=UTC)
            if cit.locked_until and cit.locked_until.tzinfo is None
            else cit.locked_until
        )
        if locked_until is not None and locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account is currently locked.",
            )

        amr = tuple(str(x) for x in json.loads(session_row.amr_json or '["pwd"]'))
        return Principal(
            subject_type="citizen",
            user_id=cit.citizen_id,
            role_code="citizen",
            email=cit.email or "",
            name=cit.name,
            session_id=session_row.session_id,
            org_id=None,
            org_ids=frozenset(),
            jurisdiction_ids=frozenset(),
            ward_ids=frozenset(),
            mfa_verified=session_row.mfa_verified,
            mfa_enrolled=cit.mfa_enabled,
            amr=amr,
            auth_via_cookie=via_cookie,
        )

    off = db.get(Officer, subject_id)
    if off is None or not off.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Staff account is inactive or awaiting approval.",
        )

    locked_until = (
        off.locked_until.replace(tzinfo=UTC)
        if off.locked_until and off.locked_until.tzinfo is None
        else off.locked_until
    )
    if locked_until is not None and locked_until > now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is currently locked.",
        )

    amr = tuple(str(x) for x in json.loads(session_row.amr_json or '["pwd"]'))
    if not allow_unverified_admin_mfa and off.role_code in ADMIN_MFA_REQUIRED_ROLES:
        if not off.mfa_enabled:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator accounts must enroll TOTP MFA before accessing protected APIs.",
            )
        if not session_row.mfa_verified or "otp" not in amr:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator MFA verification required for this session.",
            )

    extra_scopes = db.scalars(
        select(StaffScope).where(
            StaffScope.officer_id == off.officer_id,
            StaffScope.is_active.is_(True),
        )
    ).all()
    org_ids = {off.org_id, *(s.org_id for s in extra_scopes)}
    jurisdiction_ids = {
        *( [off.jurisdiction_id] if off.jurisdiction_id is not None else [] ),
        *(s.jurisdiction_id for s in extra_scopes if s.jurisdiction_id is not None),
    }
    ward_ids = {
        *( [off.ward_id] if off.ward_id is not None else [] ),
        *(s.ward_id for s in extra_scopes if s.ward_id is not None),
    }

    return Principal(
        subject_type="officer",
        user_id=off.officer_id,
        role_code=off.role_code,
        email=off.email,
        name=off.name,
        session_id=session_row.session_id,
        org_id=off.org_id,
        org_ids=frozenset(org_ids),
        jurisdiction_ids=frozenset(jurisdiction_ids),
        ward_ids=frozenset(ward_ids),
        mfa_verified=session_row.mfa_verified,
        mfa_enrolled=off.mfa_enabled,
        amr=amr,
        auth_via_cookie=via_cookie,
    )


def get_current_principal(
    request: Request,
    db: Session = Depends(get_db_session),
) -> Principal:
    """Require an authenticated, non-revoked, MFA-compliant Principal."""
    return _authenticate_principal(request, db, allow_unverified_admin_mfa=False)


def get_enrollment_principal(
    request: Request,
    db: Session = Depends(get_db_session),
) -> Principal:
    """Allow an authenticated officer undergoing MFA enrollment or logout."""
    return _authenticate_principal(request, db, allow_unverified_admin_mfa=True)


def get_role_permission_scope(db: Session, role_code: str, permission_code: str) -> str | None:
    """Look up the authorized permission scope for a role from the DB RBAC matrix."""
    return db.scalar(
        select(RolePermission.scope)
        .join(Permission, Permission.permission_id == RolePermission.permission_id)
        .where(
            RolePermission.role_code == role_code,
            Permission.code == permission_code,
        )
    )


def require_permission(
    permission_code: str,
    *,
    staff_only: bool = False,
) -> Callable[..., tuple[Principal, str]]:
    """FastAPI dependency factory enforcing normalized DB RBAC permission checks."""

    def _dependency(
        principal: Principal = Depends(get_current_principal),
        db: Session = Depends(get_db_session),
    ) -> tuple[Principal, str]:
        if staff_only and not principal.is_staff:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Municipal or agency staff role required.",
            )
        scope = get_role_permission_scope(db, principal.role_code, permission_code)
        if scope is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{principal.role_code}' lacks '{permission_code}' permission.",
            )
        return principal, scope

    return _dependency


def status_transition_permission(target_status: str, current_status: str | None = None) -> str:
    """Map grievance status change target to its required RBAC permission."""
    if target_status == "Escalated":
        # Only supervisors and administrators hold this permission, and only they escalate by hand.
        return "grievance:reject"
    if target_status == "In Progress" and current_status == "Pending Verification":
        # Sending work back is a verification decision, so a field worker cannot make it.
        return "grievance:resolve"
    if target_status == "Resolved":
        return "grievance:resolve"
    if target_status == "Rejected":
        return "grievance:reject"
    if target_status == "Reopened":
        return "grievance:reopen"
    if target_status in ("Triaged", "Under Review"):
        return "grievance:triage"
    if target_status == "Assigned":
        return "grievance:assign"
    return "grievance:work"


def is_field_worker_assigned(db: Session, officer_id: int, grievance_id: int) -> bool:
    """Verify whether a field worker holds an active Assignment or WorkOrder for a grievance."""
    assignment_hit = db.scalar(
        select(Assignment.assignment_id).join(Grievance).where(
            Assignment.grievance_id == grievance_id,
            Assignment.org_id == Grievance.org_id,
            Assignment.assigned_officer_id == officer_id,
            Assignment.is_active.is_(True),
        )
    )
    if assignment_hit is not None:
        return True
    work_order_hit = db.scalar(
        select(WorkOrder.work_order_id).join(Grievance, Grievance.grievance_id == WorkOrder.grievance_id).where(
            WorkOrder.grievance_id == grievance_id,
            WorkOrder.assigned_field_officer_id == officer_id,
            WorkOrder.org_id == Grievance.org_id,
            WorkOrder.status.in_(("pending", "dispatched", "in_progress")),
        ).limit(1)
    )
    return work_order_hit is not None


def authorize_grievance_scope(
    db: Session,
    *,
    principal: Principal,
    grievance: Grievance,
    scope: str,
    mutating: bool = False,
) -> None:
    """Enforce jurisdiction, organization, ward, assignment, or ownership scope on a grievance."""
    if mutating and principal.role_code == "auditor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Auditor role is strictly read-only.",
        )

    if scope == "all":
        return

    if scope == "own":
        if principal.subject_type != "citizen" or grievance.citizen_id != principal.user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to access another citizen's grievance.",
            )
        return

    if grievance.source_channel == "telegram" and grievance.routing_disposition == "unassigned_triage":
        raise HTTPException(status_code=403, detail="This grievance is awaiting citywide triage.")

    if scope == "assigned":
        if not is_field_worker_assigned(db, principal.user_id, grievance.grievance_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not assigned to this grievance or work order.",
            )
        return

    if grievance.org_id not in principal.org_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access grievances outside your organization.",
        )

    if principal.jurisdiction_ids and grievance.jurisdiction_id is not None:
        if grievance.jurisdiction_id not in principal.jurisdiction_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to access grievances outside your jurisdiction.",
            )

    if scope == "ward":
        if not principal.ward_ids or grievance.ward_id not in principal.ward_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to access grievances outside your assigned ward.",
            )
        return

    if scope == "org":
        if principal.ward_ids and grievance.ward_id is not None:
            if grievance.ward_id not in principal.ward_ids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You are not authorized to access grievances outside your ward scope.",
                )
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Insufficient scope to access this grievance.",
    )
