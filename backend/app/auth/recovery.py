"""Secure account recovery & onboarding token helpers with dev/test delivery outbox."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_event
from app.auth.passwords import hash_password, validate_password_strength
from app.auth.rate_limit import clear_failed_logins
from app.db.models import AccountRecoveryToken, Citizen, Officer, UserSession

RECOVERY_TTL_MINUTES = 15


def hash_opaque_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def generate_opaque_secret(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


@dataclass(frozen=True)
class OutboxMessage:
    category: str
    recipient_email: str
    token: str
    created_at: datetime


class SecurityDeliveryOutbox:
    """Non-production outbox sink capturing recovery & activation secrets cleanly for verification."""

    def __init__(self) -> None:
        self._messages: list[OutboxMessage] = []

    def record(self, *, category: str, recipient_email: str, token: str) -> None:
        self._messages.append(
            OutboxMessage(
                category=category,
                recipient_email=recipient_email,
                token=token,
                created_at=datetime.now(UTC),
            )
        )

    def latest_token(self, recipient_email: str, *, category: str) -> str | None:
        target = recipient_email.strip().lower()
        for msg in reversed(self._messages):
            if msg.recipient_email == target and msg.category == category:
                return msg.token
        return None


def get_security_outbox(app: FastAPI) -> SecurityDeliveryOutbox:
    outbox = getattr(app.state, "security_outbox", None)
    if not isinstance(outbox, SecurityDeliveryOutbox):
        outbox = SecurityDeliveryOutbox()
        app.state.security_outbox = outbox
    return outbox


def create_recovery_request(
    db: Session,
    *,
    email: str,
    subject_type: str,
    ip_hash: str,
    app_env: str,
    outbox: SecurityDeliveryOutbox,
) -> None:
    """Create a 15-minute single-use recovery token when account is active."""
    clean_email = email.strip().lower()
    subject_id: int | None = None
    org_id: int | None = None

    if subject_type == "citizen":
        cit = db.scalar(select(Citizen).where(Citizen.email == clean_email))
        if cit and cit.is_active and not cit.is_erased:
            subject_id = cit.citizen_id
    elif subject_type == "officer":
        off = db.scalar(select(Officer).where(Officer.email == clean_email))
        if off and off.is_active:
            subject_id = off.officer_id
            org_id = off.org_id

    if subject_id is None:
        return

    raw_token = generate_opaque_secret(32)
    now = datetime.now(UTC)
    db.add(
        AccountRecoveryToken(
            subject_type=subject_type,
            subject_id=subject_id,
            token_hash=hash_opaque_secret(raw_token),
            expires_at=now + timedelta(minutes=RECOVERY_TTL_MINUTES),
            requested_ip_hash=ip_hash,
            created_at=now,
        )
    )
    record_audit_event(
        db,
        event_type="ACCOUNT_RECOVERY_REQUESTED",
        actor_type=subject_type,
        actor_id=subject_id,
        actor_role="citizen" if subject_type == "citizen" else "officer",
        org_id=org_id,
        target_type=subject_type,
        target_id=str(subject_id),
        details={"email": clean_email},
    )
    if app_env in ("development", "test"):
        outbox.record(category="account_recovery", recipient_email=clean_email, token=raw_token)


def confirm_account_recovery(
    db: Session,
    *,
    raw_token: str,
    new_password: str,
) -> tuple[str, int]:
    """Validate single-use recovery token, enforce password policy, and revoke active sessions."""
    now = datetime.now(UTC)
    token_row = db.scalar(
        select(AccountRecoveryToken).where(
            AccountRecoveryToken.token_hash == hash_opaque_secret(raw_token)
        )
    )
    if token_row is None or token_row.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Recovery token is invalid or has already been used.",
        )

    expires_at = (
        token_row.expires_at.replace(tzinfo=UTC)
        if token_row.expires_at.tzinfo is None
        else token_row.expires_at
    )
    if expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Recovery token has expired. Please request a new reset.",
        )

    email: str | None = None
    org_id: int | None = None
    actor_role = "citizen"

    if token_row.subject_type == "citizen":
        cit = db.get(Citizen, token_row.subject_id)
        if cit is None or not cit.is_active or cit.is_erased:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Account is no longer active.",
            )
        email = cit.email
        validate_password_strength(new_password, email=email)
        cit.password_hash = hash_password(new_password)
        cit.password_changed_at = now
        clear_failed_logins(cit)
    else:
        off = db.get(Officer, token_row.subject_id)
        if off is None or not off.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Staff account is inactive.",
            )
        email = off.email
        org_id = off.org_id
        actor_role = off.role_code
        validate_password_strength(new_password, email=email)
        off.password_hash = hash_password(new_password)
        off.password_changed_at = now
        clear_failed_logins(off)

    token_row.used_at = now

    active_sessions = db.scalars(
        select(UserSession).where(
            UserSession.subject_type == token_row.subject_type,
            UserSession.subject_id == token_row.subject_id,
            UserSession.revoked_at.is_(None),
        )
    ).all()
    for sess in active_sessions:
        sess.revoked_at = now

    record_audit_event(
        db,
        event_type="ACCOUNT_RECOVERY_COMPLETED",
        actor_type=token_row.subject_type,
        actor_id=token_row.subject_id,
        actor_role=actor_role,
        org_id=org_id,
        target_type=token_row.subject_type,
        target_id=str(token_row.subject_id),
        details={"revoked_sessions": len(active_sessions)},
    )
    return token_row.subject_type, token_row.subject_id
