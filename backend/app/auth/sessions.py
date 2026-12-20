"""Server-tracked HttpOnly cookie sessions, refresh token rotation, and instant revocation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_event
from app.auth.oidc import OIDC_ACCESS_TTL_SECONDS, mint_oidc_tokens
from app.auth.rate_limit import hash_client_ip
from app.auth.recovery import generate_opaque_secret, hash_opaque_secret
from app.core.config import Settings
from app.db.models import Citizen, Officer, UserSession

ACCESS_COOKIE_NAME = "cp_access"
REFRESH_COOKIE_NAME = "cp_refresh"
CSRF_COOKIE_NAME = "cp_csrf"
REFRESH_TTL_DAYS = 7


@dataclass(frozen=True)
class SessionBundle:
    session_id: str
    access_token: str
    id_token: str
    refresh_token: str
    csrf_token: str
    expires_in: int


def set_auth_cookies(
    response: Response,
    *,
    bundle: SessionBundle,
    settings: Settings,
) -> None:
    """Attach HttpOnly session cookies plus readable double-submit CSRF cookie."""
    secure_cookie = settings.app_env == "production"
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=bundle.access_token,
        max_age=bundle.expires_in,
        httponly=True,
        samesite="lax",
        secure=secure_cookie,
        path="/",
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=bundle.refresh_token,
        max_age=REFRESH_TTL_DAYS * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=secure_cookie,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=bundle.csrf_token,
        max_age=REFRESH_TTL_DAYS * 24 * 3600,
        httponly=False,
        samesite="lax",
        secure=secure_cookie,
        path="/",
    )


def clear_auth_cookies(response: Response, *, settings: Settings) -> None:
    """Expire all auth and CSRF cookies cleanly."""
    secure_cookie = settings.app_env == "production"
    for cookie_name, is_httponly in (
        (ACCESS_COOKIE_NAME, True),
        (REFRESH_COOKIE_NAME, True),
        (CSRF_COOKIE_NAME, False),
    ):
        response.delete_cookie(
            key=cookie_name,
            path="/",
            httponly=is_httponly,
            samesite="lax",
            secure=secure_cookie,
        )


def create_user_session(
    db: Session,
    *,
    request: Request,
    settings: Settings,
    subject_type: str,
    subject_id: int,
    role_code: str,
    email: str,
    name: str,
    org_id: int | None = None,
    auth_method: str = "oidc_pkce",
    amr: list[str] | None = None,
    mfa_verified: bool = False,
    nonce: str | None = None,
    client_id: str | None = None,
) -> SessionBundle:
    """Create a persistent UserSession and mint OIDC RS256 tokens + CSRF secret."""
    now = datetime.now(UTC)
    session_id = uuid4().hex
    family_id = uuid4().hex
    raw_refresh = generate_opaque_secret(32)
    raw_csrf = generate_opaque_secret(24)
    amr_list = amr or ["pwd"]

    db.add(
        UserSession(
            session_id=session_id,
            subject_type=subject_type,
            subject_id=subject_id,
            token_family_id=family_id,
            refresh_token_hash=hash_opaque_secret(raw_refresh),
            previous_refresh_token_hash=None,
            csrf_token_hash=hash_opaque_secret(raw_csrf),
            auth_method=auth_method,
            amr_json=json.dumps(amr_list),
            mfa_verified=mfa_verified,
            ip_hash=hash_client_ip(request),
            user_agent=(request.headers.get("User-Agent") or "")[:255],
            expires_at=now + timedelta(days=REFRESH_TTL_DAYS),
            last_seen_at=now,
            created_at=now,
        )
    )
    db.flush()

    tokens = mint_oidc_tokens(
        settings,
        subject_type=subject_type,
        subject_id=subject_id,
        role_code=role_code,
        email=email,
        name=name,
        session_id=session_id,
        org_id=org_id,
        amr=amr_list,
        nonce=nonce,
        client_id=client_id,
        ttl_seconds=OIDC_ACCESS_TTL_SECONDS,
        is_bff_external_session=settings.oidc_mode == "external",
    )
    return SessionBundle(
        session_id=session_id,
        access_token=tokens.access_token,
        id_token=tokens.id_token,
        refresh_token=raw_refresh,
        csrf_token=raw_csrf,
        expires_in=tokens.expires_in,
    )


def rotate_user_session(
    db: Session,
    *,
    raw_refresh_token: str,
    settings: Settings,
) -> tuple[SessionBundle, UserSession]:
    """Rotate refresh token cleanly and revoke the whole token family on reuse detection."""
    if not raw_refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token.",
        )

    presented_hash = hash_opaque_secret(raw_refresh_token)
    now = datetime.now(UTC)

    replayed = db.scalar(
        select(UserSession).where(UserSession.previous_refresh_token_hash == presented_hash)
    )
    if replayed is not None:
        family_rows = db.scalars(
            select(UserSession).where(UserSession.token_family_id == replayed.token_family_id)
        ).all()
        for row in family_rows:
            row.revoked_at = row.revoked_at or now
        record_audit_event(
            db,
            event_type="REFRESH_TOKEN_REUSE_DETECTED",
            actor_type=replayed.subject_type,
            actor_id=replayed.subject_id,
            actor_role="citizen" if replayed.subject_type == "citizen" else "officer",
            org_id=None,
            target_type="user_session",
            target_id=replayed.session_id,
            details={"token_family_id": replayed.token_family_id},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token replay detected; session family revoked.",
        )

    session_row = db.scalar(
        select(UserSession).where(UserSession.refresh_token_hash == presented_hash)
    )
    if session_row is None or session_row.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid or has been revoked.",
        )

    expires_at = (
        session_row.expires_at.replace(tzinfo=UTC)
        if session_row.expires_at.tzinfo is None
        else session_row.expires_at
    )
    if expires_at <= now:
        session_row.revoked_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session has expired.",
        )

    if session_row.subject_type == "citizen":
        cit = db.get(Citizen, session_row.subject_id)
        if cit is None or not cit.is_active or cit.is_erased:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account is no longer active.",
            )
        role_code = "citizen"
        org_id = None
        email = cit.email or ""
        name = cit.name
    else:
        off = db.get(Officer, session_row.subject_id)
        if off is None or not off.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Staff account is no longer active.",
            )
        role_code = off.role_code
        org_id = off.org_id
        email = off.email
        name = off.name

    new_refresh = generate_opaque_secret(32)
    new_csrf = generate_opaque_secret(24)
    session_row.previous_refresh_token_hash = session_row.refresh_token_hash
    session_row.refresh_token_hash = hash_opaque_secret(new_refresh)
    session_row.csrf_token_hash = hash_opaque_secret(new_csrf)
    session_row.last_seen_at = now
    db.flush()

    amr_list = json.loads(session_row.amr_json or '["pwd"]')
    tokens = mint_oidc_tokens(
        settings,
        subject_type=session_row.subject_type,
        subject_id=session_row.subject_id,
        role_code=role_code,
        email=email,
        name=name,
        session_id=session_row.session_id,
        org_id=org_id,
        amr=amr_list,
        ttl_seconds=OIDC_ACCESS_TTL_SECONDS,
        is_bff_external_session=settings.oidc_mode == "external",
    )
    bundle = SessionBundle(
        session_id=session_row.session_id,
        access_token=tokens.access_token,
        id_token=tokens.id_token,
        refresh_token=new_refresh,
        csrf_token=new_csrf,
        expires_in=tokens.expires_in,
    )
    return bundle, session_row


def revoke_session_by_id(db: Session, session_id: str) -> bool:
    row = db.get(UserSession, session_id)
    if row is None:
        return False
    if row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
    return True


def revoke_all_subject_sessions(
    db: Session,
    *,
    subject_type: str,
    subject_id: int,
) -> int:
    now = datetime.now(UTC)
    rows = db.scalars(
        select(UserSession).where(
            UserSession.subject_type == subject_type,
            UserSession.subject_id == subject_id,
            UserSession.revoked_at.is_(None),
        )
    ).all()
    for row in rows:
        row.revoked_at = now
    return len(rows)
