"""DPDP Act 2023 self-service privacy notice, consent recording, JSON export, and account erasure."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_event
from app.auth.passwords import hash_password, verify_password
from app.auth.rate_limit import enforce_rate_limit, hash_client_ip
from app.auth.rbac import Principal, get_current_principal
from app.auth.sessions import clear_auth_cookies, revoke_all_subject_sessions
from app.core.config import Settings, get_settings
from app.db.base import get_db_session
from app.db.models import (
    Appeal,
    Attachment,
    Citizen,
    Grievance,
    RetentionPolicy,
    WhatsAppMessage,
    WhatsAppSession,
)
from app.db.rls import apply_rls_context

router = APIRouter(prefix="/api/v1/privacy", tags=["Privacy & DPDP Act 2023"])

DPDP_POLICY_VERSION = "dpdp-bengaluru-v2"


class ConsentPayload(BaseModel):
    policy_version: str = Field(default=DPDP_POLICY_VERSION, min_length=3, max_length=32)
    purpose: str = Field(default="civic_grievance_redressal", min_length=3, max_length=120)
    accepted: bool = True


class ErasurePayload(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    confirm_erase: bool = False
    reason: str = Field(default="Citizen self-service erasure request", max_length=240)


def _resolve_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    return app_settings if isinstance(app_settings, Settings) else get_settings()


def _require_active_citizen(principal: Principal, db: Session) -> Citizen:
    if principal.subject_type != "citizen":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-service privacy export and erasure endpoints are restricted to citizen accounts.",
        )
    apply_rls_context(db, role="citizen", user_id=principal.user_id)
    citizen = db.get(Citizen, principal.user_id)
    if citizen is None or not citizen.is_active or citizen.is_erased:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active citizen account not found.",
        )
    return citizen


@router.get("/notice")
def get_privacy_notice(db: Session = Depends(get_db_session)) -> dict[str, Any]:
    """Return bilingual (English/Kannada) DPDP Act 2023 notice and active retention schedule."""
    policies = db.scalars(
        select(RetentionPolicy)
        .where(RetentionPolicy.is_active.is_(True))
        .order_by(RetentionPolicy.table_name.asc())
    ).all()
    return {
        "policy_version": DPDP_POLICY_VERSION,
        "framework": "Digital Personal Data Protection Act, 2023 (engineering alignment; independent pilot)",
        "data_minimization": {
            "never_requested": [
                "Aadhaar number",
                "PAN card",
                "Bank account or IFSC",
                "Debit/credit card or UPI credentials",
            ],
            "automatic_redaction": True,
            "exif_metadata_stripped": True,
        },
        "notice_en": (
            "CivicHelp Bengaluru collects only the complaint description, location/ward, optional supporting "
            "evidence (EXIF stripped), and contact identity strictly required to route and resolve Bengaluru "
            "civic grievances. Never share Aadhaar numbers or financial credentials. You may export or erase "
            "your personal data at any time via /api/v1/privacy/export and /api/v1/privacy/erase."
        ),
        "notice_kn": (
            "CivicHelp ಬೆಂಗಳೂರು ದೂರು ಪರಿಹಾರಕ್ಕೆ ಅಗತ್ಯವಿರುವ ದೂರಿನ ವಿವರ, ಸ್ಥಳ/ವಾರ್ಡ್, ಐಚ್ಛಿಕ ಪುರಾವೆ (EXIF ಅಳಿಸಲಾಗುತ್ತದೆ) "
            "ಮತ್ತು ಸಂಪರ್ಕ ಗುರುತನ್ನು ಮಾತ್ರ ಸಂಗ್ರಹಿಸುತ್ತದೆ. ಆಧಾರ್ ಸಂಖ್ಯೆ ಅಥವಾ ಬ್ಯಾಂಕ್/ಕಾರ್ಡ್ ವಿವರಗಳನ್ನು ಎಂದಿಗೂ ಹಂಚಿಕೊಳ್ಳಬೇಡಿ. "
            "ನೀವು ಯಾವಾಗ ಬೇಕಾದರೂ ನಿಮ್ಮ ಮಾಹಿತಿಯನ್ನು ರಫ್ತು ಮಾಡಬಹುದು ಅಥವಾ ಅಳಿಸಬಹುದು."
        ),
        "retention_policies": [
            {
                "table_name": p.table_name,
                "retention_days": p.retention_days,
                "action": p.action,
                "legal_basis": p.legal_basis,
            }
            for p in policies
        ],
    }


@router.post("/consent")
def record_privacy_consent(
    request: Request,
    payload: ConsentPayload,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Record explicit citizen DPDP consent version with hashed IP in the audit chain."""
    enforce_rate_limit(request, "privacy_consent")
    citizen = _require_active_citizen(principal, db)
    if not payload.accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit acceptance (accepted=true) is required to record consent.",
        )

    now = datetime.now(UTC)
    citizen.consent_version = payload.policy_version.strip()
    citizen.consent_granted_at = now

    record_audit_event(
        db,
        event_type="CITIZEN_CONSENT_RECORDED",
        actor_type="citizen",
        actor_id=citizen.citizen_id,
        actor_role="citizen",
        org_id=None,
        target_type="citizen",
        target_id=str(citizen.citizen_id),
        details={
            "policy_version": citizen.consent_version,
            "purpose": payload.purpose.strip(),
            "ip_hash": hash_client_ip(request),
        },
    )
    return {
        "status": "recorded",
        "citizen_id": citizen.citizen_id,
        "consent_version": citizen.consent_version,
        "consent_granted_at": now.isoformat(),
    }


@router.get("/export")
def export_citizen_data(
    request: Request,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Export all personal data held for the authenticated citizen (DPDP Right to Access)."""
    enforce_rate_limit(request, "privacy_export")
    citizen = _require_active_citizen(principal, db)

    grievances = db.scalars(
        select(Grievance)
        .where(Grievance.citizen_id == citizen.citizen_id)
        .order_by(Grievance.grievance_id.desc())
    ).all()
    grv_ids = [g.grievance_id for g in grievances]

    attachments = (
        db.scalars(
            select(Attachment)
            .where(Attachment.grievance_id.in_(grv_ids))
            .order_by(Attachment.attachment_id.asc())
        ).all()
        if grv_ids
        else []
    )
    appeals = (
        db.scalars(
            select(Appeal)
            .where(Appeal.citizen_id == citizen.citizen_id)
            .order_by(Appeal.appeal_id.desc())
        ).all()
    )
    sessions = db.scalars(
        select(WhatsAppSession)
        .where(WhatsAppSession.citizen_id == citizen.citizen_id)
        .order_by(WhatsAppSession.session_id.asc())
    ).all()

    record_audit_event(
        db,
        event_type="CITIZEN_DATA_EXPORTED",
        actor_type="citizen",
        actor_id=citizen.citizen_id,
        actor_role="citizen",
        org_id=None,
        target_type="citizen",
        target_id=str(citizen.citizen_id),
        details={
            "grievance_count": len(grievances),
            "attachment_count": len(attachments),
            "session_count": len(sessions),
            "ip_hash": hash_client_ip(request),
        },
    )

    return {
        "exported_at": datetime.now(UTC).isoformat(),
        "policy_version": DPDP_POLICY_VERSION,
        "citizen_profile": {
            "citizen_id": citizen.citizen_id,
            "name": citizen.name,
            "email": citizen.email,
            "phone": citizen.phone,
            "preferred_lang": citizen.preferred_lang,
            "consent_version": citizen.consent_version,
            "consent_granted_at": (
                citizen.consent_granted_at.isoformat() if citizen.consent_granted_at else None
            ),
            "created_at": citizen.created_at.isoformat(),
        },
        "grievances": [
            {
                "grievance_id": g.grievance_id,
                "tracking_code": g.tracking_code,
                "title": g.title,
                "description": g.description,
                "category_code": g.category_code,
                "status": g.status,
                "priority": g.priority,
                "location_text": g.location_text,
                "source_channel": g.source_channel,
                "satisfaction_rating": g.satisfaction_rating,
                "created_at": g.created_at.isoformat(),
            }
            for g in grievances
        ],
        "attachments": [
            {
                "attachment_id": a.attachment_id,
                "grievance_id": a.grievance_id,
                "media_kind": a.media_kind,
                "mime_type": a.mime_type,
                "sha256_checksum": a.sha256_checksum,
                "exif_stripped": a.exif_stripped,
                "created_at": a.created_at.isoformat(),
            }
            for a in attachments
        ],
        "appeals": [
            {
                "appeal_id": ap.appeal_id,
                "grievance_id": ap.grievance_id,
                "appeal_type": ap.appeal_type,
                "status": ap.status,
                "reason": ap.reason,
                "created_at": ap.created_at.isoformat(),
            }
            for ap in appeals
        ],
        "messaging_sessions": [
            {
                "session_id": s.session_id,
                "channel": s.channel,
                "masked_phone": s.masked_phone,
                "preferred_lang": s.preferred_lang,
                "status_updates_opted_in": s.status_updates_opted_in,
                "created_at": s.created_at.isoformat(),
            }
            for s in sessions
        ],
    }


@router.post("/erase")
def erase_citizen_account(
    request: Request,
    response: Response,
    payload: ErasurePayload,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Password-confirmed DPDP account erasure: scrubs PII & revokes all sessions while keeping audit chain."""
    enforce_rate_limit(request, "privacy_erase")
    settings = _resolve_settings(request)
    citizen = _require_active_citizen(principal, db)

    if not payload.confirm_erase:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation (confirm_erase=true) is required to erase your account.",
        )
    if not verify_password(payload.password, citizen.password_hash):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Password verification failed. Account was not erased.",
        )

    now = datetime.now(UTC)
    citizen.is_erased = True
    citizen.is_active = False
    citizen.erased_at = now
    citizen.name = f"Erased Citizen #{citizen.citizen_id}"
    citizen.email = None
    citizen.phone = None
    citizen.oidc_subject = None
    citizen.oidc_issuer = None
    citizen.password_hash = hash_password(secrets.token_urlsafe(32))

    # Scrub messaging sessions & transient/original inbound content
    sessions = db.scalars(
        select(WhatsAppSession).where(WhatsAppSession.citizen_id == citizen.citizen_id)
    ).all()
    session_ids = [s.session_id for s in sessions]
    for sess in sessions:
        sess.phone_encrypted = None
        sess.masked_phone = "erased"
        sess.draft_json = "{}"
        sess.status_updates_opted_in = False
        sess.bot_unreachable_reason = "account_erased"
        sess.bot_unreachable_at = now

    if session_ids:
        msgs = db.scalars(
            select(WhatsAppMessage).where(WhatsAppMessage.session_id.in_(session_ids))
        ).all()
        for msg in msgs:
            msg.original_text = None
            msg.dispatch_spec_json = None
            if msg.delivery_status == "queued":
                msg.delivery_status = "failed"
                msg.delivery_error = "Citizen account erased."

    revoked_sessions = revoke_all_subject_sessions(
        db, subject_type="citizen", subject_id=citizen.citizen_id
    )
    clear_auth_cookies(response, settings=settings)

    record_audit_event(
        db,
        event_type="CITIZEN_ACCOUNT_ERASED",
        actor_type="citizen",
        actor_id=citizen.citizen_id,
        actor_role="citizen",
        org_id=None,
        target_type="citizen",
        target_id=str(citizen.citizen_id),
        details={
            "revoked_sessions": revoked_sessions,
            "scrubbed_messaging_sessions": len(session_ids),
            "reason": payload.reason.strip()[:200],
            "ip_hash": hash_client_ip(request),
        },
    )
    return {
        "status": "erased",
        "citizen_id": citizen.citizen_id,
        "erased_at": now.isoformat(),
        "revoked_sessions": revoked_sessions,
        "message": "Personal identifiers have been scrubbed and all active sessions revoked.",
    }
