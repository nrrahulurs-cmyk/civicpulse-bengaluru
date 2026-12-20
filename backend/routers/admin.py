"""Administrative endpoints enforcing MFA-verified RBAC and jurisdiction isolation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_event, verify_audit_chain
from app.auth.rbac import Principal, require_permission
from app.auth.recovery import generate_opaque_secret, get_security_outbox, hash_opaque_secret
from app.auth.sessions import revoke_all_subject_sessions
from app.core.config import Settings, get_settings
from app.core.monitoring import MONITORING
from app.db.base import get_db_session
from app.db.models import (
    AuditEvent,
    Grievance,
    Jurisdiction,
    Officer,
    OfficerOnboardingRequest,
    Organization,
    StaffScope,
    TelegramUpdate,
    Ward,
    WhatsAppMessage,
    WhatsAppSession,
    WorkOrder,
)
from app.db.rls import apply_rls_context

router = APIRouter(prefix="/api/v1", tags=["Administration & Audit"])

CORP_ADMIN_GRANTABLE_ROLES = {"field_worker", "ward_officer", "dept_officer", "supervisor"}
ALL_STAFF_ROLES = {
    "field_worker",
    "ward_officer",
    "dept_officer",
    "supervisor",
    "corp_admin",
    "gba_admin",
    "auditor",
}


class OnboardingReviewPayload(BaseModel):
    review_notes: str = "Approved after credential verification."


class OfficerPermissionUpdatePayload(BaseModel):
    role_code: str
    org_id: int | None = None
    jurisdiction_id: int | None = None
    ward_id: int | None = None


def _resolve_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    return app_settings if isinstance(app_settings, Settings) else get_settings()


def _assert_corp_admin_boundary(
    *,
    principal: Principal,
    target_org_id: int,
    target_role_code: str,
) -> None:
    if principal.is_admin:
        return
    if target_org_id not in principal.org_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Corporation administrators cannot manage staff outside their organization.",
        )
    if target_role_code not in CORP_ADMIN_GRANTABLE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Corporation administrators cannot assign or approve "
                f"'{target_role_code}' privileges."
            ),
        )


@router.get("/admin/officer-onboarding")
def list_onboarding_requests(
    status_filter: str | None = Query(default=None, alias="status"),
    auth: tuple[Principal, str] = Depends(require_permission("admin:staff", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, list[dict[str, Any]]]:
    """List pending/processed officer onboarding requests scoped to admin jurisdiction."""
    principal, scope = auth
    stmt = select(OfficerOnboardingRequest).order_by(OfficerOnboardingRequest.request_id.desc())
    if status_filter:
        stmt = stmt.where(OfficerOnboardingRequest.status == status_filter)
    if scope != "all":
        stmt = stmt.where(OfficerOnboardingRequest.requested_org_id.in_(principal.org_ids))

    rows = db.scalars(stmt).all()
    return {
        "requests": [
            {
                "request_id": r.request_id,
                "email": r.email,
                "name": r.name,
                "employee_code": r.employee_code,
                "requested_org_id": r.requested_org_id,
                "requested_jurisdiction_id": r.requested_jurisdiction_id,
                "requested_ward_id": r.requested_ward_id,
                "requested_role_code": r.requested_role_code,
                "justification": r.justification,
                "status": r.status,
                "created_at": r.created_at.isoformat(),
                "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
            }
            for r in rows
        ]
    }


@router.post("/admin/officer-onboarding/{request_id}/approve")
def approve_onboarding_request(
    request_id: int,
    request: Request,
    payload: OnboardingReviewPayload | None = None,
    auth: tuple[Principal, str] = Depends(require_permission("admin:staff", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Approve an officer onboarding request and issue a 24h single-use activation token."""
    principal, _scope = auth
    req_row = db.get(OfficerOnboardingRequest, request_id)
    if req_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Onboarding request not found."
        )
    if req_row.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Onboarding request is already '{req_row.status}'.",
        )

    _assert_corp_admin_boundary(
        principal=principal,
        target_org_id=req_row.requested_org_id,
        target_role_code=req_row.requested_role_code,
    )

    now = datetime.now(UTC)
    activation_token = generate_opaque_secret(32)
    req_row.status = "approved"
    req_row.reviewed_by_officer_id = principal.user_id
    req_row.review_notes = (
        payload.review_notes if payload else "Approved after credential verification."
    )
    req_row.activation_token_hash = hash_opaque_secret(activation_token)
    req_row.activation_expires_at = now + timedelta(hours=24)
    req_row.reviewed_at = now

    settings = _resolve_settings(request)
    if settings.app_env in ("development", "test"):
        get_security_outbox(request.app).record(
            category="onboarding_activation",
            recipient_email=req_row.email,
            token=activation_token,
        )

    record_audit_event(
        db,
        event_type="OFFICER_ONBOARDING_APPROVED",
        actor_type="officer",
        actor_id=principal.user_id,
        actor_role=principal.role_code,
        org_id=req_row.requested_org_id,
        target_type="officer_onboarding_request",
        target_id=str(req_row.request_id),
        details={"email": req_row.email, "role_code": req_row.requested_role_code},
    )
    return {
        "message": "Onboarding request approved; activation instructions queued.",
        "request_id": req_row.request_id,
        "status": req_row.status,
    }


@router.post("/admin/officer-onboarding/{request_id}/reject")
def reject_onboarding_request(
    request_id: int,
    payload: OnboardingReviewPayload,
    auth: tuple[Principal, str] = Depends(require_permission("admin:staff", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Reject a pending officer onboarding request."""
    principal, _scope = auth
    req_row = db.get(OfficerOnboardingRequest, request_id)
    if req_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Onboarding request not found."
        )
    if req_row.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Onboarding request is already '{req_row.status}'.",
        )

    _assert_corp_admin_boundary(
        principal=principal,
        target_org_id=req_row.requested_org_id,
        target_role_code=req_row.requested_role_code,
    )

    req_row.status = "rejected"
    req_row.reviewed_by_officer_id = principal.user_id
    req_row.review_notes = payload.review_notes
    req_row.reviewed_at = datetime.now(UTC)

    record_audit_event(
        db,
        event_type="OFFICER_ONBOARDING_REJECTED",
        actor_type="officer",
        actor_id=principal.user_id,
        actor_role=principal.role_code,
        org_id=req_row.requested_org_id,
        target_type="officer_onboarding_request",
        target_id=str(req_row.request_id),
        details={"reason": payload.review_notes},
    )
    return {
        "message": "Onboarding request rejected.",
        "request_id": req_row.request_id,
        "status": req_row.status,
    }


@router.get("/admin/officers")
def list_officers(
    auth: tuple[Principal, str] = Depends(require_permission("admin:staff", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, list[dict[str, Any]]]:
    """List officers within the administrator's permitted organization scope."""
    principal, scope = auth
    stmt = (
        select(Officer, Organization.code)
        .join(Organization, Organization.org_id == Officer.org_id)
        .order_by(Officer.officer_id.asc())
    )
    if scope != "all":
        stmt = stmt.where(Officer.org_id.in_(principal.org_ids))

    rows = db.execute(stmt).all()
    return {
        "officers": [
            {
                "officer_id": off.officer_id,
                "name": off.name,
                "email": off.email,
                "role_code": off.role_code,
                "org_id": off.org_id,
                "org_code": org_code,
                "jurisdiction_id": off.jurisdiction_id,
                "ward_id": off.ward_id,
                "is_active": off.is_active,
                "mfa_enabled": off.mfa_enabled,
            }
            for off, org_code in rows
        ]
    }


@router.patch("/admin/officers/{officer_id}/permissions")
def update_officer_permissions(
    officer_id: int,
    payload: OfficerPermissionUpdatePayload,
    auth: tuple[Principal, str] = Depends(require_permission("admin:staff", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Update an officer's RBAC role and jurisdiction scope respecting strict admin boundaries."""
    principal, _scope = auth
    if payload.role_code not in ALL_STAFF_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid staff role '{payload.role_code}'.",
        )

    target = db.get(Officer, officer_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Officer not found.")

    new_org_id = payload.org_id if payload.org_id is not None else target.org_id
    if db.get(Organization, new_org_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Target organization not found."
        )

    _assert_corp_admin_boundary(
        principal=principal,
        target_org_id=target.org_id,
        target_role_code=target.role_code,
    )
    _assert_corp_admin_boundary(
        principal=principal,
        target_org_id=new_org_id,
        target_role_code=payload.role_code,
    )

    if payload.jurisdiction_id is not None:
        jur = db.get(Jurisdiction, payload.jurisdiction_id)
        if jur is None or jur.org_id != new_org_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Jurisdiction does not belong to target organization.",
            )

    if payload.ward_id is not None:
        ward = db.get(Ward, payload.ward_id)
        if ward is None or ward.org_id != new_org_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Ward does not belong to target organization.",
            )

    old_role = target.role_code
    old_org = target.org_id
    target.role_code = payload.role_code
    target.org_id = new_org_id
    target.jurisdiction_id = payload.jurisdiction_id
    target.ward_id = payload.ward_id

    for existing_scope in db.scalars(
        select(StaffScope).where(StaffScope.officer_id == target.officer_id)
    ).all():
        existing_scope.is_active = False

    db.add(
        StaffScope(
            officer_id=target.officer_id,
            org_id=new_org_id,
            jurisdiction_id=payload.jurisdiction_id,
            ward_id=payload.ward_id,
            role_code=payload.role_code,
            is_active=True,
            granted_by_officer_id=principal.user_id,
        )
    )

    revoked_count = revoke_all_subject_sessions(
        db, subject_type="officer", subject_id=target.officer_id
    )
    record_audit_event(
        db,
        event_type="OFFICER_PERMISSIONS_UPDATED",
        actor_type="officer",
        actor_id=principal.user_id,
        actor_role=principal.role_code,
        org_id=new_org_id,
        target_type="officer",
        target_id=str(target.officer_id),
        details={
            "from_role": old_role,
            "to_role": payload.role_code,
            "from_org_id": old_org,
            "to_org_id": new_org_id,
            "revoked_sessions": revoked_count,
        },
    )
    return {
        "message": "Officer role and jurisdiction scope updated.",
        "officer_id": target.officer_id,
        "role_code": target.role_code,
        "org_id": target.org_id,
        "jurisdiction_id": target.jurisdiction_id,
        "ward_id": target.ward_id,
        "revoked_sessions": revoked_count,
    }


@router.post("/admin/users/{subject_type}/{subject_id}/revoke-sessions")
def admin_revoke_user_sessions(
    subject_type: str,
    subject_id: int,
    auth: tuple[Principal, str] = Depends(require_permission("admin:staff", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Forcibly revoke all active sessions for a citizen or scoped staff user."""
    principal, scope = auth
    if subject_type not in ("citizen", "officer"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="subject_type must be 'citizen' or 'officer'.",
        )

    target_org_id: int | None = None
    if subject_type == "citizen":
        if scope != "all":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only GBA administrators may revoke citizen sessions globally.",
            )
    else:
        target = db.get(Officer, subject_id)
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Officer not found."
            )
        target_org_id = target.org_id
        _assert_corp_admin_boundary(
            principal=principal,
            target_org_id=target.org_id,
            target_role_code=target.role_code,
        )

    revoked_count = revoke_all_subject_sessions(
        db, subject_type=subject_type, subject_id=subject_id
    )
    record_audit_event(
        db,
        event_type="ADMIN_FORCED_SESSION_REVOCATION",
        actor_type="officer",
        actor_id=principal.user_id,
        actor_role=principal.role_code,
        org_id=target_org_id,
        target_type=subject_type,
        target_id=str(subject_id),
        details={"revoked_count": revoked_count},
    )
    return {
        "message": "Sessions revoked.",
        "subject_type": subject_type,
        "subject_id": subject_id,
        "revoked_count": revoked_count,
    }


@router.get("/audit/logs")
def read_audit_logs(
    before: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    auth: tuple[Principal, str] = Depends(require_permission("audit:read", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, list[dict[str, Any]]]:
    """Read hash-chained audit logs strictly limited to authorized roles and org scope."""
    principal, scope = auth
    stmt = select(AuditEvent).order_by(AuditEvent.audit_id.desc()).limit(limit)
    if before is not None:
        stmt = stmt.where(AuditEvent.audit_id < before)
    if scope != "all":
        stmt = stmt.where(AuditEvent.org_id.in_(principal.org_ids))

    events = db.scalars(stmt).all()
    return {
        "logs": [
            {
                "audit_id": e.audit_id,
                "event_type": e.event_type,
                "actor_type": e.actor_type,
                "actor_id": e.actor_id,
                "actor_role": e.actor_role,
                "org_id": e.org_id,
                "target_type": e.target_type,
                "target_id": e.target_id,
                "entry_hash": e.entry_hash,
                "request_id": e.request_id,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ]
    }


@router.get("/audit/verify")
def verify_audit_logs(
    auth: tuple[Principal, str] = Depends(require_permission("audit:read", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Check that no recorded audit event was changed, removed or inserted."""
    _principal, scope = auth
    if scope != "all":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only city-wide auditors can check the whole audit log.",
        )
    return verify_audit_chain(db)


@router.get("/admin/monitoring/summary")
def get_monitoring_summary(
    request: Request,
    auth: tuple[Principal, str] = Depends(require_permission("audit:read", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """City-wide operational telemetry, queue depths, and sanitized alerts for admins/auditors."""
    _principal, scope = auth
    if scope != "all":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only city-wide administrators or auditors may inspect system monitoring telemetry.",
        )
    settings = _resolve_settings(request)
    pending_updates = int(
        db.scalar(select(func.count()).select_from(TelegramUpdate).where(TelegramUpdate.status == "pending")) or 0
    )
    failed_updates = int(
        db.scalar(select(func.count()).select_from(TelegramUpdate).where(TelegramUpdate.status == "failed")) or 0
    )
    queued_outbound = int(
        db.scalar(
            select(func.count())
            .select_from(WhatsAppMessage)
            .where(WhatsAppMessage.direction == "outbound", WhatsAppMessage.delivery_status == "queued")
        )
        or 0
    )
    failed_outbound = int(
        db.scalar(
            select(func.count())
            .select_from(WhatsAppMessage)
            .where(WhatsAppMessage.direction == "outbound", WhatsAppMessage.delivery_status == "failed")
        )
        or 0
    )
    unreachable_chats = int(
        db.scalar(
            select(func.count())
            .select_from(WhatsAppSession)
            .where(WhatsAppSession.bot_unreachable_reason.is_not(None))
        )
        or 0
    )
    open_grievances = int(
        db.scalar(
            select(func.count())
            .select_from(Grievance)
            .where(Grievance.status.not_in(("Resolved", "Closed", "Rejected")))
        )
        or 0
    )
    audit_events = int(db.scalar(select(func.count()).select_from(AuditEvent)) or 0)

    return {
        "environment": settings.app_env,
        "free_only": settings.free_only,
        "telegram_mode": settings.telegram_mode if settings.telegram_bot_token else "disabled",
        "queues": {
            "telegram_inbox_pending": pending_updates,
            "telegram_inbox_failed": failed_updates,
            "telegram_outbox_queued": queued_outbound,
            "telegram_outbox_failed": failed_outbound,
            "unreachable_chats": unreachable_chats,
        },
        "domain": {
            "open_grievances": open_grievances,
            "audit_events_total": audit_events,
        },
        "runtime": MONITORING.snapshot(),
    }


@router.get("/admin/operations")
def admin_operations(
    auth: tuple[Principal, str] = Depends(require_permission("admin:staff", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Citywide directory and work counts without case content or staff contact data."""
    principal, scope = auth
    if not principal.is_admin or scope != "all":
        raise HTTPException(status_code=403, detail="Citywide administration required.")
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SET LOCAL ROLE civicpulse_app"))
    apply_rls_context(db, role=principal.role_code, user_id=principal.user_id, org_id=principal.org_id)
    workload = db.execute(
        select(WorkOrder.assigned_field_officer_id, WorkOrder.status, func.count())
        .group_by(WorkOrder.assigned_field_officer_id, WorkOrder.status)
    )
    return {
        "viewer": principal.user_id,
        "organizations": [
            {"id": org.org_id, "code": org.code, "name": org.name_en,
             "type": org.org_type, "active": org.is_active}
            for org in db.scalars(select(Organization).order_by(Organization.name_en))
        ],
        "workload": [
            {"worker": worker, "status": state, "count": count}
            for worker, state, count in workload
        ],
    }
