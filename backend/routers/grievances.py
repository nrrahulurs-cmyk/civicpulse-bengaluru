"""Grievance lifecycle routes with RBAC, jurisdiction scope, PostgreSQL RLS, and audit logging."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import case, func, or_, select, text
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_event
from app.auth.rbac import (
    Principal,
    authorize_grievance_scope,
    get_current_principal,
    get_role_permission_scope,
    require_permission,
    status_transition_permission,
)
from app.core.config import Settings, get_settings
from app.db.base import get_db_session
from app.db.models import (
    AiEvaluation,
    Appeal,
    Assignment,
    Attachment,
    AuditEvent,
    Citizen,
    Grievance,
    Jurisdiction,
    Notification,
    Officer,
    Organization,
    Ward,
    WorkOrder,
)
from app.db.rls import apply_rls_context
from app.jurisdiction.routing import TRIAGE, authorized_officers, department_for
from app.media.validator import MediaValidationError, validate_and_sanitize_media
from app.messaging.conversation import (
    push_appeal_outcome_update,
    push_grievance_assignment_update,
    push_grievance_status_update,
    push_work_order_update,
)
from app.services.grievance_service import (
    GrievanceServiceError,
    attachment_map,
    attachments_detail_map,
    change_grievance_status,
    correct_grievance_route,
    create_grievance_record,
    create_work_order,
    list_citizen_grievances_records,
    reopen_grievance_by_citizen,
    review_appeal,
    review_needed_ids,
    serialize_grievance,
    update_work_order_status,
    ward_detail_map,
)
from app.services.grievance_workflow import STATUSES, next_statuses, status_history
from app.services.redaction import redact_text

router = APIRouter(tags=["Grievances"])

DEFAULT_UPLOAD_GRIEVANCES_DIR = Path(__file__).resolve().parent.parent / "uploads" / "grievances"
UPLOAD_GRIEVANCES_DIR = DEFAULT_UPLOAD_GRIEVANCES_DIR
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MIME_BY_EXTENSION = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

class StatusUpdateRequest(BaseModel):
    status: str
    # The citizen sees this note.
    remark: str = ""


class ReopenRequest(BaseModel):
    reason: str



class RoutingCorrectionRequest(BaseModel):
    organization_code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,39}$")
    ward_id: int | None = Field(default=None, gt=0)
    officer_id: int | None = Field(default=None, gt=0)
    reason: str = Field(min_length=15, max_length=500)
    expected_org_id: int = Field(gt=0)


class WorkOrderCreateRequest(BaseModel):
    assigned_field_officer_id: int = Field(gt=0)
    title: str = Field(min_length=3, max_length=200)
    instructions: str = Field(min_length=5, max_length=1000)


class WorkOrderUpdateRequest(BaseModel):
    status: str = Field(pattern=r"^(pending|dispatched|in_progress|completed|cancelled)$")
    completion_notes: str = Field(default="", max_length=500)


class AppealReviewRequest(BaseModel):
    status: str = Field(pattern=r"^(under_review|upheld|dismissed)$")
    resolution_notes: str = Field(default="", max_length=500)


def _require_routing_admin(auth: tuple[Principal, str]) -> Principal:
    principal, scope = auth
    if principal.role_code != "gba_admin" or scope != "all":
        raise HTTPException(status_code=403, detail="GBA administrator access is required for routing corrections.")
    return principal


@router.get("/grievances/officer/routing-options")
def routing_options(
    ward_id: int,
    auth: tuple[Principal, str] = Depends(require_permission("grievance:triage", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    _require_routing_admin(auth)
    ward = db.get(Ward, ward_id)
    if ward is None:
        raise HTTPException(status_code=404, detail="Ward not found.")
    options = []
    organizations = db.scalars(select(Organization).where(
        Organization.is_active.is_(True),
        or_(Organization.org_id == ward.org_id, Organization.org_type.in_(("parastatal_agency", "department"))),
    ).order_by(Organization.name_en)).all()
    for organization in organizations:
        if organization.org_type == "department" and organization.parent_org_id != ward.org_id:
            continue
        jurisdiction_id = ward.jurisdiction_id if organization.org_id == ward.org_id else db.scalar(
            select(Jurisdiction.jurisdiction_id).where(Jurisdiction.org_id == organization.org_id)
            .order_by(Jurisdiction.jurisdiction_id).limit(1)
        )
        officers = authorized_officers(db, organization, ward, jurisdiction_id)
        if officers:
            options.append({
                "code": organization.code, "name": organization.name_en,
                "officers": [{"id": officer.officer_id, "name": officer.name} for officer in officers],
            })
    return {"organizations": options}


@router.post("/grievances/officer/grievances/{grievance_id}/routing")
def apply_routing_correction(
    grievance_id: int,
    payload: RoutingCorrectionRequest,
    http_request: Request,
    auth: tuple[Principal, str] = Depends(require_permission("grievance:triage", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    principal = _require_routing_admin(auth)
    _bind_staff_rls(db, principal)
    grievance = db.scalar(select(Grievance).where(Grievance.grievance_id == grievance_id).with_for_update())
    if grievance is None:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if grievance.org_id != payload.expected_org_id:
        raise HTTPException(status_code=409, detail="This route changed. Reload the grievance and review it again.")
    ward = db.get(Ward, payload.ward_id) if payload.ward_id else None
    if payload.ward_id and ward is None:
        raise HTTPException(status_code=404, detail="Ward not found.")
    reason = redact_text(payload.reason.strip())[0]
    if len(reason) < 15:
        raise HTTPException(status_code=422, detail="Enter a routing reason of at least 15 characters.")
    try:
        result = correct_grievance_route(
            db, grievance=grievance, actor_id=principal.user_id, ward=ward,
            organization_code=payload.organization_code, officer_id=payload.officer_id, reason=reason,
        )
    except GrievanceServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    if result.get("routing_disposition") != TRIAGE:
        app_settings = getattr(http_request.app.state, "settings", None)
        effective_settings = app_settings if isinstance(app_settings, Settings) else get_settings()
        push_grievance_assignment_update(
            db,
            grievance=grievance,
            settings=effective_settings,
            assigned_officer_id=result.get("assigned_officer_id"),
        )
    db.commit()
    return result


def _resolve_upload_dir(request: Request) -> Path:
    if UPLOAD_GRIEVANCES_DIR != DEFAULT_UPLOAD_GRIEVANCES_DIR:
        return UPLOAD_GRIEVANCES_DIR
    app_settings = getattr(request.app.state, "settings", None)
    if app_settings is not None:
        return Path(app_settings.upload_dir) / "grievances"
    return UPLOAD_GRIEVANCES_DIR


def _save_uploaded_image(image: UploadFile, target_dir: Path) -> tuple[str, str, int, str]:
    """Validate magic bytes, strip EXIF PII, and save an uploaded grievance photo under uploads/grievances/."""
    original_name = Path(image.filename or "").name
    content = image.file.read(MAX_UPLOAD_BYTES + 1)
    try:
        validated = validate_and_sanitize_media(
            content=content,
            expected_media_kind="image",
            claimed_mime=image.content_type,
            filename=original_name,
        )
    except MediaValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    target_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid4().hex}{validated.extension}"
    target_path = target_dir / stored_name
    target_path.write_bytes(validated.content)
    return (
        f"grievances/{stored_name}",
        validated.mime_type,
        validated.byte_size,
        validated.sha256_checksum,
    )


def _bind_staff_rls(db: Session, principal: Principal) -> None:
    org_id = principal.org_id or (next(iter(principal.org_ids)) if principal.org_ids else None)
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SET LOCAL ROLE civicpulse_app"))
    apply_rls_context(
        db,
        role=principal.role_code,
        user_id=principal.user_id,
        org_id=org_id,
    )


def _apply_staff_grievance_filters(stmt: Any, *, principal: Principal, scope: str) -> Any:
    if scope == "all":
        return stmt

    stmt = stmt.where(or_(Grievance.source_channel != "telegram", Grievance.routing_disposition != TRIAGE))
    if scope == "assigned":
        assigned_via_assignment = select(Assignment.grievance_id).where(
            Assignment.assigned_officer_id == principal.user_id,
            Assignment.org_id == Grievance.org_id,
            Assignment.is_active.is_(True),
        ).correlate(Grievance)
        assigned_via_wo = select(WorkOrder.grievance_id).where(
            WorkOrder.assigned_field_officer_id == principal.user_id,
            WorkOrder.org_id == Grievance.org_id,
            WorkOrder.status.in_(("pending", "dispatched", "in_progress")),
        ).correlate(Grievance)
        return stmt.where(
            or_(
                Grievance.grievance_id.in_(assigned_via_assignment),
                Grievance.grievance_id.in_(assigned_via_wo),
            )
        )

    stmt = stmt.where(Grievance.org_id.in_(principal.org_ids))
    if principal.jurisdiction_ids:
        stmt = stmt.where(
            or_(
                Grievance.jurisdiction_id.is_(None),
                Grievance.jurisdiction_id.in_(principal.jurisdiction_ids),
            )
        )
    if scope == "ward":
        if not principal.ward_ids:
            return stmt.where(text("1 = 0"))
        return stmt.where(Grievance.ward_id.in_(principal.ward_ids))
    if principal.ward_ids:
        stmt = stmt.where(
            or_(
                Grievance.ward_id.is_(None),
                Grievance.ward_id.in_(principal.ward_ids),
            )
        )
    return stmt


@router.post("/grievances/submit", status_code=status.HTTP_201_CREATED)
@router.post("/api/v1/grievances", status_code=status.HTTP_201_CREATED)
def submit_grievance(
    request: Request,
    citizen_id: int | None = Form(None),
    title: str = Form(...),
    category: str = Form(...),
    location: str = Form(...),
    description: str = Form(...),
    org_code: str | None = Form(None),
    ward_id: int | None = Form(None),
    image: UploadFile | None = File(None),
    auth: tuple[Principal, str] = Depends(require_permission("grievance:create")),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Submit a grievance strictly as the authenticated citizen principal."""
    principal, _scope = auth
    if principal.subject_type != "citizen":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only registered citizen accounts can submit grievances here.",
        )

    if citizen_id is not None and citizen_id != principal.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot submit a grievance on behalf of another citizen.",
        )
    effective_citizen_id = principal.user_id

    citizen = db.get(Citizen, effective_citizen_id)
    if citizen is None or not citizen.is_active or citizen.is_erased:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Citizen account not found.",
        )

    uploaded_meta: tuple[str, str, int, str] | None = None
    if image is not None and image.filename:
        uploaded_meta = _save_uploaded_image(image, _resolve_upload_dir(request))

    try:
        result = create_grievance_record(
            db,
            citizen=citizen,
            title=title,
            category=category,
            location=location,
            description=description,
            org_code=org_code,
            ward_id=ward_id,
            attachments_meta=[uploaded_meta] if uploaded_meta is not None else None,
            source_channel="web",
            enforce_authorized_routing=request.app.state.settings.app_env != "test",
        )
    except GrievanceServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    return {
        "message": result["message"],
        "grievance_id": result["grievance_id"],
        "tracking_code": result["tracking_code"],
        "priority": result["priority"],
        "priority_reason": result["priority_reason"],
        "category": result["category"],
        "ai_category": result["ai_category"],
        "status": result["status"],
        "source_channel": result["source_channel"],
        "image_path": result["image_path"],
    }


def _assert_citizen_resource_owner(principal: Principal, citizen_id: int) -> None:
    if principal.subject_type == "citizen" and principal.user_id == citizen_id:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You are not authorized to access another citizen's records.",
    )


@router.get("/grievances/my/{citizen_id}")
def get_my_grievances(
    citizen_id: int,
    auth: tuple[Principal, str] = Depends(require_permission("grievance:read")),
    db: Session = Depends(get_db_session),
) -> dict[str, list[dict[str, Any]]]:
    """Return grievances owned strictly by the authenticated citizen."""
    principal, _scope = auth
    _assert_citizen_resource_owner(principal, citizen_id)

    return {"grievances": list_citizen_grievances_records(db, citizen_id=citizen_id)}


@router.get("/api/v1/grievances")
def list_scoped_grievances(
    auth: tuple[Principal, str] = Depends(require_permission("grievance:read")),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Unified role- and jurisdiction-scoped grievance listing endpoint."""
    principal, scope = auth
    if principal.subject_type == "citizen":
        items = list_citizen_grievances_records(db, citizen_id=principal.user_id)
        return {"total": len(items), "items": items}

    _bind_staff_rls(db, principal)
    stmt = _apply_staff_grievance_filters(
        select(Grievance, Citizen.name)
        .join(Citizen, Citizen.citizen_id == Grievance.citizen_id)
        .order_by(Grievance.grievance_id.desc()),
        principal=principal,
        scope=scope,
    )
    pairs = db.execute(stmt).all()
    gids = [grv.grievance_id for grv, _ in pairs]
    attachments = attachment_map(db, gids)
    att_details = attachments_detail_map(db, gids)
    wards = ward_detail_map(db, [grv.ward_id for grv, _ in pairs])
    unsure = review_needed_ids(db, gids)
    visible_ids = set(gids)
    items = [
        serialize_grievance(
            grv,
            image_path=attachments.get(grv.grievance_id),
            citizen_name=cname,
            attachments=att_details.get(grv.grievance_id),
            ward=wards.get(grv.ward_id) if grv.ward_id else None,
            needs_review=grv.grievance_id in unsure,
            related_incident_id=(
                grv.duplicate_of_grievance_id if grv.duplicate_of_grievance_id in visible_ids else None
            ),
        )
        for grv, cname in pairs
    ]
    return {"total": len(items), "items": items}


@router.get("/grievances/stats/{citizen_id}")
def get_citizen_stats(
    citizen_id: int,
    auth: tuple[Principal, str] = Depends(require_permission("grievance:read")),
    db: Session = Depends(get_db_session),
) -> dict[str, int]:
    """Return dashboard counts strictly for the authenticated citizen."""
    principal, _scope = auth
    _assert_citizen_resource_owner(principal, citizen_id)

    total_grievances, pending_count, resolved_count = db.execute(
        select(
            func.count(Grievance.grievance_id),
            func.sum(case((Grievance.status.notin_(("Resolved", "Rejected")), 1), else_=0)),
            func.sum(case((Grievance.status == "Resolved", 1), else_=0)),
        ).where(Grievance.citizen_id == citizen_id)
    ).one()

    unread_notifications = db.scalar(
        select(func.count(Notification.notification_id)).where(
            Notification.citizen_id == citizen_id,
            Notification.is_read.is_(False),
        )
    )

    return {
        "total_grievances": int(total_grievances or 0),
        "pending": int(pending_count or 0),
        "resolved": int(resolved_count or 0),
        "notifications": int(unread_notifications or 0),
    }


@router.get("/grievances/track/{grievance_id}")
@router.get("/api/v1/grievances/{grievance_id}")
def track_grievance(
    grievance_id: int,
    auth: tuple[Principal, str] = Depends(require_permission("grievance:read")),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Return grievance details enforcing ownership/jurisdiction authorization."""
    principal, scope = auth
    row = db.get(Grievance, grievance_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grievance not found.",
        )

    authorize_grievance_scope(db, principal=principal, grievance=row, scope=scope)
    attachments = attachment_map(db, [row.grievance_id])
    att_details = attachments_detail_map(db, [row.grievance_id])
    wards = ward_detail_map(db, [row.ward_id])
    return {
        **serialize_grievance(
            row,
            image_path=attachments.get(row.grievance_id),
            attachments=att_details.get(row.grievance_id),
            ward=wards.get(row.ward_id) if row.ward_id else None,
            needs_review=bool(review_needed_ids(db, [row.grievance_id])),
        ),
        "status_history": status_history(db, row),
    }


@router.post("/api/v1/grievances/{grievance_id}/reopen")
def reopen_grievance(
    grievance_id: int,
    payload: ReopenRequest,
    auth: tuple[Principal, str] = Depends(require_permission("grievance:reopen")),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Let a citizen reopen their own resolved complaint, under the same rules as Telegram."""
    principal, scope = auth
    grievance = db.get(Grievance, grievance_id)
    if grievance is None:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    authorize_grievance_scope(db, principal=principal, grievance=grievance, scope=scope, mutating=True)
    citizen = db.get(Citizen, principal.user_id)
    if principal.subject_type != "citizen" or citizen is None:
        raise HTTPException(status_code=403, detail="Only the citizen who filed a complaint can reopen it.")
    try:
        return reopen_grievance_by_citizen(
            db, citizen=citizen, grievance=grievance, reason=payload.reason, channel="web"
        )
    except GrievanceServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get("/grievances/notifications/{citizen_id}")
def get_citizen_notifications(
    citizen_id: int,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, list[dict[str, Any]]]:
    """Return notifications strictly for the authenticated citizen."""
    _assert_citizen_resource_owner(principal, citizen_id)

    rows = db.scalars(
        select(Notification)
        .where(Notification.citizen_id == citizen_id)
        .order_by(Notification.notification_id.desc())
    ).all()

    return {
        "notifications": [
            {
                "notification_id": n.notification_id,
                "citizen_id": n.citizen_id,
                "grievance_id": n.grievance_id,
                "title": n.title_en,
                "message": n.message_en,
                "is_read": 1 if n.is_read else 0,
                "created_at": n.created_at.isoformat(),
            }
            for n in rows
        ]
    }


@router.put("/grievances/notifications/read/{notification_id}")
def mark_notification_read(
    notification_id: int,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, str | int]:
    """Mark a notification as read only when owned by the authenticated recipient."""
    notif = db.get(Notification, notification_id)
    if notif is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )
    if principal.subject_type != "citizen" or notif.citizen_id != principal.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to modify another user's notifications.",
        )
    notif.is_read = True
    db.flush()

    return {
        "message": "Notification marked as read.",
        "notification_id": notification_id,
    }


@router.get("/grievances/officer/my-grievances")
def get_officer_grievances(
    auth: tuple[Principal, str] = Depends(require_permission("grievance:read", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Return organization/ward/assignment-scoped grievances for authenticated staff."""
    principal, scope = auth
    org = db.get(Organization, principal.org_id) if principal.org_id is not None else None
    _bind_staff_rls(db, principal)

    stmt = _apply_staff_grievance_filters(
        select(Grievance, Citizen.name)
        .join(Citizen, Citizen.citizen_id == Grievance.citizen_id)
        .order_by(Grievance.grievance_id.desc()),
        principal=principal,
        scope=scope,
    )
    rows = db.execute(stmt).all()
    gids = [grv.grievance_id for grv, _ in rows]
    attachments = attachment_map(db, gids)
    att_details = attachments_detail_map(db, gids)
    wards = ward_detail_map(db, [grv.ward_id for grv, _ in rows])
    unsure = review_needed_ids(db, gids)
    visible_ids = set(gids)
    grievances = [
        serialize_grievance(
            grv,
            image_path=attachments.get(grv.grievance_id),
            citizen_name=citizen_name,
            attachments=att_details.get(grv.grievance_id),
            ward=wards.get(grv.ward_id) if grv.ward_id else None,
            needs_review=grv.grievance_id in unsure,
            related_incident_id=(
                grv.duplicate_of_grievance_id if grv.duplicate_of_grievance_id in visible_ids else None
            ),
        )
        for grv, citizen_name in rows
    ]

    for ticket, (record, _) in zip(grievances, rows, strict=True):
        ticket["sla_paused"] = record.sla_paused_at is not None

    pending = sum(
        1
        for g in grievances
        if g["status"] in ("Submitted", "Under Review", "Triaged", "Assigned", "Escalated", "Reopened")
    )
    in_progress = sum(
        1 for g in grievances if g["status"] in ("In Progress", "Field Inspection", "Pending Verification")
    )
    resolved = sum(1 for g in grievances if g["status"] == "Resolved")

    return {
        "department_id": principal.org_id,
        "department_name": org.name_en if org else None,
        "role_code": principal.role_code,
        "statistics": {
            "total": len(grievances),
            "pending": pending,
            "in_progress": in_progress,
            "resolved": resolved,
        },
        "grievances": grievances,
    }


@router.get("/grievances/officer/work-board")
def municipal_work_board(
    auth: tuple[Principal, str] = Depends(require_permission("grievance:read", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Return work orders from the officer's authorized grievance queue."""
    principal, scope = auth
    _bind_staff_rls(db, principal)
    stmt = _apply_staff_grievance_filters(
        select(WorkOrder, Grievance.tracking_code, Officer.name)
        .join(Grievance, (Grievance.grievance_id == WorkOrder.grievance_id)
              & (Grievance.org_id == WorkOrder.org_id))
        .outerjoin(Officer, (Officer.officer_id == WorkOrder.assigned_field_officer_id)
                   & (Officer.org_id == WorkOrder.org_id))
        .order_by(WorkOrder.work_order_id.desc()),
        principal=principal,
        scope=scope,
    )
    if scope == "assigned":
        stmt = stmt.where(WorkOrder.assigned_field_officer_id == principal.user_id)
    return {"orders": [
        {"id": order.work_order_id, "case_id": order.grievance_id, "reference": reference,
         "title": order.title, "status": order.status, "assignee": assignee,
         "assignee_id": order.assigned_field_officer_id if assignee else None}
        for order, reference, assignee in db.execute(stmt)
    ]}


@router.get("/grievances/officer/grievances/{grievance_id}")
def get_officer_grievance_detail(
    grievance_id: int,
    auth: tuple[Principal, str] = Depends(require_permission("grievance:read", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Return full grievance details only within the caller's authorized scope."""
    principal, scope = auth
    row = db.execute(
        select(Grievance, Citizen.name)
        .join(Citizen, Citizen.citizen_id == Grievance.citizen_id)
        .where(Grievance.grievance_id == grievance_id)
    ).first()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grievance not found.",
        )

    grv, citizen_name = row
    authorize_grievance_scope(db, principal=principal, grievance=grv, scope=scope)
    _bind_staff_rls(db, principal)
    attachments = attachment_map(db, [grv.grievance_id])
    att_details = attachments_detail_map(db, [grv.grievance_id])
    wards = ward_detail_map(db, [grv.ward_id])
    can_approve_resolution_evidence = grv.status in ("Pending Verification", "Resolved") and _may(
        db, principal, grv, "grievance:resolve"
    )
    related_id = None
    if grv.duplicate_of_grievance_id is not None:
        related_id = db.scalar(_apply_staff_grievance_filters(
            select(Grievance.grievance_id).where(Grievance.grievance_id == grv.duplicate_of_grievance_id),
            principal=principal, scope=scope,
        ))
    responsible_org = db.get(Organization, grv.org_id)
    ward = wards.get(grv.ward_id) if grv.ward_id else None
    corporation = db.get(Organization, ward.org_id) if ward else None
    assignment_id = db.scalar(select(Assignment.assigned_officer_id).where(
        Assignment.grievance_id == grv.grievance_id, Assignment.org_id == grv.org_id,
        Assignment.is_active.is_(True),
    ).order_by(Assignment.assignment_id.desc()).limit(1))
    evaluation = db.scalar(select(AiEvaluation).where(
        AiEvaluation.grievance_id == grievance_id,
    ).order_by(AiEvaluation.evaluation_id.desc()).limit(1))
    explanation = json.loads(evaluation.explanation_terms_json) if evaluation else {}
    advisory = explanation if isinstance(explanation, dict) else {}
    assignments = select(Assignment, Organization.name_en).join(
        Organization, Organization.org_id == Assignment.org_id,
    ).where(Assignment.grievance_id == grievance_id)
    if scope != "all":
        assignments = assignments.where(Assignment.org_id == grv.org_id)
    transfer_events = select(AuditEvent).where(
        AuditEvent.target_type == "grievance", AuditEvent.target_id == str(grievance_id),
        AuditEvent.event_type.in_(("GRIEVANCE_SUBMITTED", "GRIEVANCE_ROUTE_CORRECTED")),
    ).order_by(AuditEvent.audit_id)
    if scope != "all":
        transfer_events = transfer_events.where(AuditEvent.org_id == grv.org_id)
    transfers = []
    routing_reason = None
    for event in db.scalars(transfer_events):
        details = json.loads(event.details_json)
        if event.event_type == "GRIEVANCE_SUBMITTED":
            routing_reason = (details.get("routing") or {}).get("reason")
        else:
            transfers.append({
                "at": event.created_at.isoformat(), "from_office_id": details.get("previous_org_id"),
                "to_office_id": event.org_id, "reason": redact_text(str(details.get("reason") or ""))[0],
            })
    if grv.routing_disposition != TRIAGE:
        routing_reason = None
    elif transfers:
        routing_reason = transfers[-1]["reason"]
    work_orders_rows = list(
        db.scalars(
            select(WorkOrder)
            .where(WorkOrder.grievance_id == grievance_id)
            .order_by(WorkOrder.work_order_id.desc())
        )
    )
    appeals_rows = list(
        db.scalars(
            select(Appeal)
            .where(Appeal.grievance_id == grievance_id)
            .order_by(Appeal.appeal_id.desc())
        )
    )
    can_manage_work_orders = grv.status not in ("Resolved", "Rejected") and _may(
        db, principal, grv, "work_order:manage"
    )
    can_review_appeals = _may(db, principal, grv, "grievance:resolve") or _may(
        db, principal, grv, "grievance:triage"
    )
    eligible_field_officers: list[dict[str, Any]] = []
    if can_manage_work_orders:
        field_staff = db.scalars(
            select(Officer)
            .where(Officer.org_id == grv.org_id, Officer.is_active.is_(True))
            .order_by(Officer.officer_id)
            .limit(50)
        )
        eligible_field_officers = [
            {"id": o.officer_id, "name": o.name, "role_code": o.role_code}
            for o in field_staff
        ]
    return {
        "can_correct_routing": principal.role_code == "gba_admin" and scope == "all",
        "can_manage_work_orders": can_manage_work_orders,
        "can_review_appeals": can_review_appeals,
        "eligible_field_officers": eligible_field_officers,
        "work_orders": [
            {
                "work_order_id": wo.work_order_id,
                "title": wo.title,
                "instructions": wo.instructions,
                "status": wo.status,
                "assigned_field_officer_id": wo.assigned_field_officer_id,
                "completion_notes": wo.completion_notes,
                "created_at": wo.created_at.isoformat(),
                "completed_at": wo.completed_at.isoformat() if wo.completed_at else None,
            }
            for wo in work_orders_rows
        ],
        "appeals": [
            {
                "appeal_id": ap.appeal_id,
                "appeal_type": ap.appeal_type,
                "reason": ap.reason,
                "status": ap.status,
                "reviewed_by_officer_id": ap.reviewed_by_officer_id,
                "resolution_notes": ap.resolution_notes,
                "created_at": ap.created_at.isoformat(),
                "resolved_at": ap.resolved_at.isoformat() if ap.resolved_at else None,
            }
            for ap in appeals_rows
        ],
        "assignment_history": [
            {
                "officer_id": assignment.assigned_officer_id, "office": office,
                "assigned_at": assignment.assigned_at.isoformat(),
                "unassigned_at": assignment.unassigned_at.isoformat() if assignment.unassigned_at else None,
                "active": assignment.is_active,
            }
            for assignment, office in db.execute(assignments.order_by(Assignment.assignment_id))
        ],
        "transfer_history": transfers,
        "ai_suggestion": {
            "category": evaluation.predicted_category, "model": evaluation.model_version,
            "priority": advisory.get("recommended_priority"), "reason": advisory.get("reason"),
        } if evaluation else None,
        "routing": {
            "reason": routing_reason,
            "responsible_office": responsible_org.name_en if responsible_org else None,
            "city_corporation": corporation.name_en if corporation else None,
            "department": department_for(grv.category_code),
            "assigned_officer_id": assignment_id,
            "ward_dataset": ward.dataset_version if ward else None,
        },
        "sla_paused": grv.sla_paused_at is not None,
        "can_approve_resolution_evidence": can_approve_resolution_evidence,
        "next_statuses": [
            name for name in next_statuses(db, grv)
            if _may(db, principal, grv, status_transition_permission(name, grv.status))
        ],
        "status_history": status_history(db, grv),
        "grievance": serialize_grievance(
            grv,
            image_path=attachments.get(grv.grievance_id),
            citizen_name=citizen_name,
            attachments=att_details.get(grv.grievance_id),
            ward=wards.get(grv.ward_id) if grv.ward_id else None,
            needs_review=bool(review_needed_ids(db, [grv.grievance_id])),
            related_incident_id=related_id,
        )
    }


def _may(db: Session, principal: Principal, grievance: Grievance, permission: str) -> bool:
    """Whether this officer may change this complaint with the given permission."""
    scope = get_role_permission_scope(db, principal.role_code, permission)
    if scope is None:
        return False
    try:
        authorize_grievance_scope(db, principal=principal, grievance=grievance, scope=scope, mutating=True)
    except HTTPException as exc:
        if exc.status_code != 403:
            raise
        return False
    return True


@router.put("/grievances/officer/grievances/{grievance_id}/status")
def update_grievance_status(
    grievance_id: int,
    payload: StatusUpdateRequest,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Update grievance status enforcing RBAC action permission, scope, and RLS."""
    if not principal.is_staff:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Municipal or agency staff role required.",
        )

    new_status = payload.status.strip()
    if new_status not in STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status '{new_status}'.",
        )

    required_perm = status_transition_permission(new_status)
    scope = get_role_permission_scope(db, principal.role_code, required_perm)
    if scope is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{principal.role_code}' is not permitted to transition to '{new_status}'.",
        )

    grv = db.get(Grievance, grievance_id, with_for_update=True)
    if grv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grievance not found.",
        )

    authorize_grievance_scope(db, principal=principal, grievance=grv, scope=scope, mutating=True)
    _bind_staff_rls(db, principal)

    if new_status == grv.status:
        return {"message": "Grievance status is unchanged.", "grievance_id": grievance_id, "status": new_status}
    if not _may(db, principal, grv, status_transition_permission(new_status, grv.status)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{principal.role_code}' cannot move a complaint from '{grv.status}' to '{new_status}'.",
        )
    try:
        previous_status = change_grievance_status(
            db, grievance=grv, new_status=new_status, remark=payload.remark,
            officer_id=principal.user_id, role_code=principal.role_code,
        )
    except GrievanceServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    app_settings = getattr(request.app.state, "settings", None)
    effective_settings = app_settings if isinstance(app_settings, Settings) else get_settings()
    delivery_status = _notify_citizen(db, grv, previous_status, effective_settings, payload.remark.strip())

    return {
        "message": "Grievance status updated successfully.",
        "grievance_id": grievance_id,
        "status": new_status,
        "delivery_status": delivery_status,
    }


def _notify_citizen(
    db: Session,
    grievance: Grievance,
    previous_status: str,
    settings: Settings,
    remark: str = "",
    *,
    dedup_key: str | None = None,
) -> str:
    """Commit the officer's change together with the citizen's queued update."""
    effective_dedup = dedup_key or (
        f"status:{grievance.grievance_id}:{previous_status}->{grievance.status}:{grievance.updated_at.isoformat()}"
    )
    delivery = push_grievance_status_update(
        db,
        grievance=grievance,
        previous_status=previous_status,
        new_status=grievance.status,
        settings=settings,
        remark=remark,
        dedup_key=effective_dedup,
    )
    db.commit()
    return delivery.delivery_status if delivery else "on_demand"


@router.post("/grievances/officer/grievances/{grievance_id}/resolution-evidence", status_code=201)
def approve_resolution_evidence(
    grievance_id: int,
    request: Request,
    summary_en: str = Form(..., min_length=1, max_length=250),
    summary_kn: str = Form(..., min_length=1, max_length=250),
    photo: UploadFile = File(...),
    auth: tuple[Principal, str] = Depends(require_permission("grievance:resolve")),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Approve one scoped resolution photo for the citizen."""
    principal, scope = auth
    if not principal.is_staff:
        raise HTTPException(status_code=403, detail="Officer permission is required.")
    grievance = db.get(Grievance, grievance_id, with_for_update=True)
    if grievance is None:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    authorize_grievance_scope(db, principal=principal, grievance=grievance, scope=scope, mutating=True)
    _bind_staff_rls(db, principal)
    if grievance.status not in ("Pending Verification", "Resolved"):
        raise HTTPException(status_code=409, detail="Resolution evidence requires a verification or resolved status.")
    summary_en, summary_kn = summary_en.strip(), summary_kn.strip()
    if not summary_en or not summary_kn:
        raise HTTPException(status_code=422, detail="Both resolution summaries are required.")
    limit = 5 * 1024 * 1024
    content = photo.file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(status_code=413, detail="Resolution photo exceeds 5 MB.")
    settings = getattr(request.app.state, "settings", None) or get_settings()
    try:
        validated = validate_and_sanitize_media(
            content=content, claimed_mime=photo.content_type, filename=photo.filename,
            expected_media_kind="image", settings=settings,
        )
    except MediaValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if validated.mime_type not in ("image/jpeg", "image/png") or validated.byte_size > limit:
        raise HTTPException(status_code=422, detail="Use a JPEG or PNG photo under 5 MB.")

    directory = settings.upload_dir / "grievances"
    directory.mkdir(parents=True, exist_ok=True)
    name = f"resolution_{uuid4().hex}{validated.extension}"
    path = directory / name
    attachment = Attachment(
        grievance_id=grievance_id, org_id=grievance.org_id, uploaded_by_type="officer",
        uploaded_by_id=principal.user_id, stage="approved_resolution", media_kind="image",
        original_filename=Path(photo.filename or name).name[:255], storage_path=f"grievances/{name}",
        mime_type=validated.mime_type, byte_size=validated.byte_size,
        sha256_checksum=validated.sha256_checksum, exif_stripped=validated.exif_stripped,
    )
    try:
        with path.open("xb") as output:
            output.write(validated.content)
        grievance.resolution_summary_en = summary_en
        grievance.resolution_summary_kn = summary_kn
        db.add(attachment)
        db.flush()
        record_audit_event(
            db, event_type="GRIEVANCE_RESOLUTION_EVIDENCE_APPROVED", actor_type="officer",
            actor_id=principal.user_id, actor_role=principal.role_code, org_id=grievance.org_id,
            target_type="grievance", target_id=str(grievance_id),
            details={"attachment_id": attachment.attachment_id},
        )
        delivery = _notify_citizen(
            db,
            grievance,
            grievance.status,
            settings,
            dedup_key=f"res_photo:{grievance_id}:{attachment.attachment_id}",
        )
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return {"attachment_id": attachment.attachment_id, "delivery_status": delivery}


@router.post("/grievances/officer/grievances/{grievance_id}/work-orders", status_code=201)
def create_grievance_work_order(
    grievance_id: int,
    payload: WorkOrderCreateRequest,
    request: Request,
    auth: tuple[Principal, str] = Depends(require_permission("work_order:manage", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Dispatch a scoped field work order and notify opted-in Telegram citizens."""
    principal, scope = auth
    grievance = db.get(Grievance, grievance_id, with_for_update=True)
    if grievance is None:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    authorize_grievance_scope(db, principal=principal, grievance=grievance, scope=scope, mutating=True)
    _bind_staff_rls(db, principal)
    try:
        wo, _prev = create_work_order(
            db,
            grievance=grievance,
            assigned_field_officer_id=payload.assigned_field_officer_id,
            title=payload.title,
            instructions=payload.instructions,
            actor_id=principal.user_id,
            role_code=principal.role_code,
        )
    except GrievanceServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    app_settings = getattr(request.app.state, "settings", None)
    effective_settings = app_settings if isinstance(app_settings, Settings) else get_settings()
    delivery = push_work_order_update(db, grievance=grievance, work_order=wo, settings=effective_settings)
    db.commit()
    return {
        "work_order_id": wo.work_order_id,
        "grievance_id": grievance.grievance_id,
        "status": wo.status,
        "grievance_status": grievance.status,
        "delivery_status": delivery.delivery_status if delivery else "on_demand",
    }


@router.put("/grievances/officer/work-orders/{work_order_id}")
def update_grievance_work_order(
    work_order_id: int,
    payload: WorkOrderUpdateRequest,
    request: Request,
    auth: tuple[Principal, str] = Depends(require_permission("work_order:manage", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Advance a scoped work order status and queue citizen milestone notifications."""
    principal, scope = auth
    wo = db.get(WorkOrder, work_order_id, with_for_update=True)
    if wo is None:
        raise HTTPException(status_code=404, detail="Work order not found.")
    grievance = db.get(Grievance, wo.grievance_id, with_for_update=True)
    if grievance is None:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    authorize_grievance_scope(db, principal=principal, grievance=grievance, scope=scope, mutating=True)
    _bind_staff_rls(db, principal)
    try:
        updated_wo, _prev = update_work_order_status(
            db,
            work_order=wo,
            grievance=grievance,
            new_status=payload.status,
            completion_notes=payload.completion_notes,
            actor_id=principal.user_id,
            role_code=principal.role_code,
        )
    except GrievanceServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    app_settings = getattr(request.app.state, "settings", None)
    effective_settings = app_settings if isinstance(app_settings, Settings) else get_settings()
    delivery = push_work_order_update(db, grievance=grievance, work_order=updated_wo, settings=effective_settings)
    db.commit()
    return {
        "work_order_id": updated_wo.work_order_id,
        "grievance_id": grievance.grievance_id,
        "status": updated_wo.status,
        "grievance_status": grievance.status,
        "delivery_status": delivery.delivery_status if delivery else "on_demand",
    }


@router.post("/grievances/officer/appeals/{appeal_id}/review")
def review_grievance_appeal(
    appeal_id: int,
    payload: AppealReviewRequest,
    request: Request,
    auth: tuple[Principal, str] = Depends(require_permission("grievance:triage", staff_only=True)),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Review an open citizen appeal within officer scope and notify the citizen of the outcome."""
    principal, scope = auth
    appeal = db.get(Appeal, appeal_id, with_for_update=True)
    if appeal is None:
        raise HTTPException(status_code=404, detail="Appeal not found.")
    grievance = db.get(Grievance, appeal.grievance_id, with_for_update=True)
    if grievance is None:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    authorize_grievance_scope(db, principal=principal, grievance=grievance, scope=scope, mutating=True)
    _bind_staff_rls(db, principal)
    try:
        outcome = review_appeal(
            db,
            appeal=appeal,
            grievance=grievance,
            decision=payload.status,
            resolution_notes=payload.resolution_notes,
            officer_id=principal.user_id,
            role_code=principal.role_code,
        )
    except GrievanceServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    app_settings = getattr(request.app.state, "settings", None)
    effective_settings = app_settings if isinstance(app_settings, Settings) else get_settings()
    delivery = push_appeal_outcome_update(db, grievance=grievance, appeal=appeal, settings=effective_settings)
    db.commit()
    return {**outcome, "delivery_status": delivery.delivery_status if delivery else "on_demand"}
