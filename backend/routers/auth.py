"""Standards-based OIDC identity, citizen/staff auth, TOTP MFA, sessions, recovery & onboarding."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_event
from app.auth.mfa import (
    build_otpauth_uri,
    consume_recovery_code,
    decrypt_mfa_secret,
    encrypt_mfa_secret,
    generate_recovery_codes,
    generate_totp_secret,
    verify_totp,
)
from app.auth.oidc import (
    build_oidc_authorization_url,
    build_oidc_discovery_document,
    generate_pkce_pair,
    get_embedded_jwks,
    mint_mfa_challenge_token,
    verify_oidc_jwt,
    verify_pkce_s256,
)
from app.auth.passwords import hash_password, validate_password_strength, verify_password
from app.auth.rate_limit import (
    check_account_lockout,
    clear_failed_logins,
    enforce_rate_limit,
    hash_client_ip,
    record_failed_login,
)
from app.auth.rbac import (
    ADMIN_MFA_REQUIRED_ROLES,
    Principal,
    get_current_principal,
    get_enrollment_principal,
)
from app.auth.recovery import (
    confirm_account_recovery,
    create_recovery_request,
    generate_opaque_secret,
    get_security_outbox,
    hash_opaque_secret,
)
from app.auth.sessions import (
    REFRESH_COOKIE_NAME,
    clear_auth_cookies,
    create_user_session,
    revoke_all_subject_sessions,
    revoke_session_by_id,
    rotate_user_session,
    set_auth_cookies,
)
from app.core.config import Settings, get_settings
from app.db.base import get_db_session
from app.db.models import (
    Citizen,
    Jurisdiction,
    Officer,
    OfficerOnboardingRequest,
    OidcAuthRequest,
    Organization,
    StaffScope,
    UserSession,
    Ward,
)

router = APIRouter(tags=["Authentication & OIDC"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VALID_STAFF_ROLES = {
    "field_worker",
    "ward_officer",
    "dept_officer",
    "supervisor",
    "corp_admin",
    "gba_admin",
    "auditor",
}


class CitizenRegisterRequest(BaseModel):
    name: str
    email: str
    phone: str
    password: str
    preferred_lang: str = "en"


class LoginRequest(BaseModel):
    email: str
    password: str
    mfa_code: str | None = None


class OidcAuthorizeRequest(BaseModel):
    email: str
    password: str
    portal_type: str = "citizen"
    client_id: str = "civicpulse-citizen"
    redirect_uri: str = "http://127.0.0.1:8001/api/v1/auth/oidc/callback"
    state: str
    nonce: str
    code_challenge: str
    code_challenge_method: str = "S256"
    mfa_code: str | None = None


class OidcTokenRequest(BaseModel):
    grant_type: str
    code: str | None = None
    code_verifier: str | None = None
    redirect_uri: str | None = None
    refresh_token: str | None = None
    client_id: str | None = None


class MfaVerifyCodeRequest(BaseModel):
    totp_code: str


class MfaChallengeRequest(BaseModel):
    challenge_token: str
    totp_code: str


class RefreshTokenPayload(BaseModel):
    refresh_token: str | None = None


class RecoveryRequestPayload(BaseModel):
    email: str
    subject_type: str = "citizen"


class RecoveryConfirmPayload(BaseModel):
    token: str
    new_password: str


class OnboardingRequestPayload(BaseModel):
    name: str
    email: str
    employee_code: str
    org_code: str
    role_code: str
    justification: str = Field(min_length=10)
    jurisdiction_code: str | None = None
    ward_id: int | None = None


class OnboardingActivatePayload(BaseModel):
    activation_token: str
    password: str


def _resolve_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    return app_settings if isinstance(app_settings, Settings) else get_settings()


def _fail_401(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


@router.get("/.well-known/openid-configuration")
@router.get("/oidc/.well-known/openid-configuration")
@router.get("/api/v1/auth/oidc/.well-known/openid-configuration")
def openid_configuration(request: Request) -> dict[str, Any]:
    """Expose standard OpenID Connect Discovery metadata."""
    return build_oidc_discovery_document(_resolve_settings(request))


@router.get("/oidc/jwks.json")
@router.get("/api/v1/auth/oidc/jwks")
def openid_jwks(request: Request) -> dict[str, Any]:
    """Expose RFC 7517 public RS256 JWKS for embedded development/test OIDC validation."""
    return get_embedded_jwks(_resolve_settings(request))


@router.get("/api/v1/auth/oidc/login")
def initiate_oidc_login(
    request: Request,
    portal: str = Query(default="citizen"),
    redirect_uri: str = Query(default="http://127.0.0.1:8001/api/v1/auth/oidc/callback"),
    db: Session = Depends(get_db_session),
) -> dict[str, str]:
    """Start standards-compliant OIDC Authorization Code + PKCE (S256) flow."""
    enforce_rate_limit(request, "oidc_login")
    settings = _resolve_settings(request)
    clean_portal = "staff" if portal == "staff" else "citizen"
    client_id = (
        settings.oidc_client_id_gov if clean_portal == "staff" else settings.oidc_client_id_citizen
    )
    verifier, challenge = generate_pkce_pair()
    state = uuid4().hex
    nonce = uuid4().hex

    db.add(
        OidcAuthRequest(
            state=state,
            nonce=nonce,
            code_challenge=challenge,
            code_challenge_method="S256",
            code_verifier=verifier,
            client_id=client_id,
            redirect_uri=redirect_uri,
            portal_type=clean_portal,
            code_expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
    )
    db.flush()

    auth_url = build_oidc_authorization_url(
        settings,
        client_id=client_id,
        redirect_uri=redirect_uri,
        state=state,
        nonce=nonce,
        code_challenge=challenge,
        portal_type=clean_portal,
    )
    return {
        "authorization_url": auth_url,
        "state": state,
        "code_challenge_method": "S256",
        "client_id": client_id,
    }


def _authenticate_subject_credentials(
    db: Session,
    *,
    portal_type: str,
    email: str,
    password: str,
    mfa_code: str | None,
    settings: Settings,
) -> tuple[str, int, str, str, str, int | None, list[str], bool]:
    """Verify credentials & account lockout cleanly for OIDC or BFF auth."""
    clean_email = email.strip().lower()
    if portal_type == "citizen":
        cit = db.scalar(select(Citizen).where(Citizen.email == clean_email))
        if cit is None:
            raise _fail_401("Invalid email or password.")
        check_account_lockout(cit)
        if not cit.is_active or cit.is_erased or not verify_password(password, cit.password_hash):
            locked = record_failed_login(cit)
            record_audit_event(
                db,
                event_type="CITIZEN_LOGIN_FAILED",
                actor_type="citizen",
                actor_id=cit.citizen_id,
                actor_role="citizen",
                org_id=None,
                target_type="citizen",
                target_id=str(cit.citizen_id),
                details={"locked_triggered": locked},
            )
            db.commit()
            if locked:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Account temporarily locked due to repeated failed attempts.",
                    headers={"Retry-After": "900"},
                )
            raise _fail_401("Invalid email or password.")

        clear_failed_logins(cit)
        return ("citizen", cit.citizen_id, "citizen", cit.email or clean_email, cit.name, None, ["pwd"], False)

    row = db.execute(
        select(Officer, Organization)
        .join(Organization, Organization.org_id == Officer.org_id)
        .where(Officer.email == clean_email)
    ).first()
    if row is None:
        raise _fail_401("Invalid officer email or password.")

    off, _org = row
    check_account_lockout(off)
    if not verify_password(password, off.password_hash):
        locked = record_failed_login(off)
        record_audit_event(
            db,
            event_type="STAFF_LOGIN_FAILED",
            actor_type="officer",
            actor_id=off.officer_id,
            actor_role=off.role_code,
            org_id=off.org_id,
            target_type="officer",
            target_id=str(off.officer_id),
            details={"locked_triggered": locked},
        )
        db.commit()
        if locked:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Account temporarily locked due to repeated failed attempts.",
                headers={"Retry-After": "900"},
            )
        raise _fail_401("Invalid officer email or password.")

    if not off.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff account is inactive or pending administrative approval.",
        )

    amr = ["pwd"]
    mfa_verified = False
    if off.mfa_enabled:
        if not mfa_code:
            clear_failed_logins(off)
            db.commit()
            challenge_token = mint_mfa_challenge_token(
                settings, officer_id=off.officer_id, email=off.email
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "detail": "MFA verification required.",
                    "code": "ERR_MFA_REQUIRED",
                    "mfa_required": True,
                    "challenge_token": challenge_token,
                },
            )
        secret = decrypt_mfa_secret(off.mfa_secret_encrypted or "", settings)
        ok_totp = verify_totp(secret, mfa_code)
        ok_backup = False
        if not ok_totp:
            ok_backup, updated_json = consume_recovery_code(
                off.mfa_recovery_codes_hash_json, mfa_code
            )
            if ok_backup:
                off.mfa_recovery_codes_hash_json = updated_json
        if not ok_totp and not ok_backup:
            locked = record_failed_login(off)
            db.commit()
            if locked:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Account locked due to failed MFA attempts.",
                    headers={"Retry-After": "900"},
                )
            raise _fail_401("Invalid MFA verification code.")
        amr = ["pwd", "otp"]
        mfa_verified = True

    clear_failed_logins(off)
    return ("officer", off.officer_id, off.role_code, off.email, off.name, off.org_id, amr, mfa_verified)


@router.post("/oidc/authorize")
@router.post("/api/v1/auth/oidc/authorize")
def oidc_authorize_embedded(
    request: Request,
    payload: OidcAuthorizeRequest,
    db: Session = Depends(get_db_session),
) -> dict[str, str]:
    """Embedded OIDC Authorization endpoint enforcing PKCE S256 (disabled in external/prod mode)."""
    enforce_rate_limit(request, "oidc_authorize")
    settings = _resolve_settings(request)
    if settings.oidc_mode != "embedded_dev" or settings.app_env == "production":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Embedded authorization endpoint is disabled when external OIDC is configured.",
        )
    if payload.code_challenge_method != "S256" or not payload.code_challenge:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="PKCE S256 code_challenge is mandatory.",
        )

    portal = "staff" if payload.portal_type == "staff" else "citizen"
    subject_type, subject_id, _role, _email, _name, _org_id, amr, _mfa = (
        _authenticate_subject_credentials(
            db,
            portal_type=portal,
            email=payload.email,
            password=payload.password,
            mfa_code=payload.mfa_code,
            settings=settings,
        )
    )

    auth_req = db.get(OidcAuthRequest, payload.state)
    raw_code = generate_opaque_secret(24)
    now = datetime.now(UTC)

    if auth_req is None:
        auth_req = OidcAuthRequest(
            state=payload.state,
            nonce=payload.nonce,
            code_challenge=payload.code_challenge,
            code_challenge_method="S256",
            code_verifier=None,
            client_id=payload.client_id,
            redirect_uri=payload.redirect_uri,
            portal_type=portal,
            authorization_code_hash=hash_opaque_secret(raw_code),
            subject_type=subject_type,
            subject_id=subject_id,
            amr_json=json.dumps(amr),
            code_expires_at=now + timedelta(minutes=5),
            created_at=now,
        )
        db.add(auth_req)
    else:
        auth_req.authorization_code_hash = hash_opaque_secret(raw_code)
        auth_req.subject_type = subject_type
        auth_req.subject_id = subject_id
        auth_req.amr_json = json.dumps(amr)
        auth_req.code_expires_at = now + timedelta(minutes=5)

    db.flush()
    callback_query = urlencode({"code": raw_code, "state": payload.state})
    return {
        "code": raw_code,
        "state": payload.state,
        "redirect_url": f"{auth_req.redirect_uri}?{callback_query}",
    }


def _exchange_embedded_code(
    db: Session,
    *,
    request: Request,
    settings: Settings,
    code: str,
    code_verifier: str,
) -> tuple[dict[str, Any], Any]:
    now = datetime.now(UTC)
    auth_req = db.scalar(
        select(OidcAuthRequest).where(
            OidcAuthRequest.authorization_code_hash == hash_opaque_secret(code)
        )
    )
    if auth_req is None or auth_req.consumed_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authorization code is invalid or already consumed.",
        )

    expires_at = (
        auth_req.code_expires_at.replace(tzinfo=UTC)
        if auth_req.code_expires_at.tzinfo is None
        else auth_req.code_expires_at
    )
    if expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authorization code has expired.",
        )

    if not verify_pkce_s256(code_verifier, auth_req.code_challenge):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="PKCE code_verifier verification failed.",
        )

    auth_req.consumed_at = now
    amr_list = json.loads(auth_req.amr_json or '["pwd"]')

    if auth_req.subject_type == "citizen" and auth_req.subject_id is not None:
        cit = db.get(Citizen, auth_req.subject_id)
        if cit is None or not cit.is_active:
            raise _fail_401("Citizen account is inactive.")
        role_code = "citizen"
        email = cit.email or ""
        name = cit.name
        org_id = None
        mfa_verified = "otp" in amr_list
        cit.oidc_issuer = settings.oidc_issuer_url.rstrip("/")
        cit.oidc_subject = f"citizen:{cit.citizen_id}"
    elif auth_req.subject_type == "officer" and auth_req.subject_id is not None:
        off = db.get(Officer, auth_req.subject_id)
        if off is None or not off.is_active:
            raise _fail_401("Staff account is inactive.")
        role_code = off.role_code
        email = off.email
        name = off.name
        org_id = off.org_id
        mfa_verified = "otp" in amr_list
        off.oidc_issuer = settings.oidc_issuer_url.rstrip("/")
        off.oidc_subject = f"officer:{off.officer_id}"
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authorization code is not bound to an identity.",
        )

    bundle = create_user_session(
        db,
        request=request,
        settings=settings,
        subject_type=auth_req.subject_type,
        subject_id=auth_req.subject_id,
        role_code=role_code,
        email=email,
        name=name,
        org_id=org_id,
        auth_method="oidc_pkce",
        amr=amr_list,
        mfa_verified=mfa_verified,
        nonce=auth_req.nonce,
        client_id=auth_req.client_id,
    )
    record_audit_event(
        db,
        event_type="OIDC_TOKEN_ISSUED",
        actor_type=auth_req.subject_type,
        actor_id=auth_req.subject_id,
        actor_role=role_code,
        org_id=org_id,
        target_type="user_session",
        target_id=bundle.session_id,
        details={"grant_type": "authorization_code", "amr": amr_list},
    )
    token_payload = {
        "access_token": bundle.access_token,
        "id_token": bundle.id_token,
        "refresh_token": bundle.refresh_token,
        "token_type": "Bearer",
        "expires_in": bundle.expires_in,
        "nonce": auth_req.nonce,
        "client_id": auth_req.client_id,
    }
    return token_payload, bundle


@router.post("/oidc/token")
@router.post("/api/v1/auth/oidc/token")
def oidc_token_endpoint(
    request: Request,
    payload: OidcTokenRequest,
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """OIDC Token Endpoint supporting authorization_code (with PKCE) and refresh_token."""
    enforce_rate_limit(request, "oidc_token")
    settings = _resolve_settings(request)

    if payload.grant_type == "refresh_token":
        bundle, _ = rotate_user_session(
            db,
            raw_refresh_token=payload.refresh_token or "",
            settings=settings,
        )
        return {
            "access_token": bundle.access_token,
            "id_token": bundle.id_token,
            "refresh_token": bundle.refresh_token,
            "token_type": "Bearer",
            "expires_in": bundle.expires_in,
        }

    if payload.grant_type != "authorization_code":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported OAuth grant_type '{payload.grant_type}'.",
        )

    if settings.oidc_mode != "embedded_dev" or settings.app_env == "production":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Embedded token endpoint is disabled when external OIDC is configured.",
        )

    token_payload, _ = _exchange_embedded_code(
        db,
        request=request,
        settings=settings,
        code=payload.code or "",
        code_verifier=payload.code_verifier or "",
    )
    return {
        "access_token": token_payload["access_token"],
        "id_token": token_payload["id_token"],
        "refresh_token": token_payload["refresh_token"],
        "token_type": "Bearer",
        "expires_in": token_payload["expires_in"],
    }


@router.get("/api/v1/auth/oidc/callback")
def oidc_callback(
    request: Request,
    response: Response,
    code: str = Query(...),
    state: str = Query(...),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """OIDC Relying Party callback validating RS256 ID token + nonce and binding BFF session."""
    enforce_rate_limit(request, "oidc_callback")
    settings = _resolve_settings(request)
    auth_req = db.get(OidcAuthRequest, state)
    if auth_req is None or auth_req.consumed_at is not None or not auth_req.code_verifier:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OIDC state is invalid, expired, or does not belong to an initiated BFF login.",
        )

    if settings.oidc_mode == "external":
        token_url = f"{settings.oidc_issuer_url.rstrip('/')}/protocol/openid-connect/token"
        resp = httpx.post(
            token_url,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": auth_req.redirect_uri,
                "client_id": auth_req.client_id,
                "code_verifier": auth_req.code_verifier,
            },
            timeout=10.0,
        )
        if resp.status_code >= 400:
            raise _fail_401("External OIDC token exchange failed.")
        ext_tokens = resp.json()
        id_claims = verify_oidc_jwt(
            ext_tokens["id_token"],
            settings=settings,
            expected_audience=auth_req.client_id,
            expected_typ="",
        )
        if id_claims.get("nonce") != auth_req.nonce:
            raise _fail_401("OIDC nonce validation failed.")
        auth_req.consumed_at = datetime.now(UTC)

        email = str(id_claims.get("email") or "").strip().lower()
        sub = str(id_claims["sub"])
        issuer = str(id_claims["iss"])
        amr = list(id_claims.get("amr") or ["pwd"])
        if auth_req.portal_type == "staff":
            off = db.scalar(
                select(Officer).where(
                    ((Officer.oidc_issuer == issuer) & (Officer.oidc_subject == sub))
                    | (Officer.email == email)
                )
            )
            if off is None or not off.is_active:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Staff account is not approved or provisioned in CivicPulse.",
                )
            off.oidc_issuer = issuer
            off.oidc_subject = sub
            if off.role_code in ADMIN_MFA_REQUIRED_ROLES and "otp" not in amr:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Administrator OIDC login requires OTP MFA (amr=['otp']).",
                )
            subject_type, subject_id, role_code, org_id, name = (
                "officer",
                off.officer_id,
                off.role_code,
                off.org_id,
                off.name,
            )
        else:
            cit = db.scalar(
                select(Citizen).where(
                    ((Citizen.oidc_issuer == issuer) & (Citizen.oidc_subject == sub))
                    | (Citizen.email == email)
                )
            )
            if cit is None:
                cit = Citizen(
                    name=str(id_claims.get("name") or email or "Citizen"),
                    email=email or None,
                    password_hash=hash_password(generate_opaque_secret(24)),
                    oidc_issuer=issuer,
                    oidc_subject=sub,
                    is_active=True,
                )
                db.add(cit)
                db.flush()
            subject_type, subject_id, role_code, org_id, name = (
                "citizen",
                cit.citizen_id,
                "citizen",
                None,
                cit.name,
            )

        bundle = create_user_session(
            db,
            request=request,
            settings=settings,
            subject_type=subject_type,
            subject_id=subject_id,
            role_code=role_code,
            email=email,
            name=name,
            org_id=org_id,
            auth_method="oidc_external",
            amr=amr,
            mfa_verified="otp" in amr,
        )
    else:
        token_payload, bundle = _exchange_embedded_code(
            db,
            request=request,
            settings=settings,
            code=code,
            code_verifier=auth_req.code_verifier,
        )
        id_claims = verify_oidc_jwt(
            token_payload["id_token"],
            settings=settings,
            expected_audience=auth_req.client_id,
            expected_typ="ID",
        )
        if id_claims.get("nonce") != auth_req.nonce:
            raise _fail_401("OIDC nonce verification failed.")

    set_auth_cookies(response, bundle=bundle, settings=settings)
    return {
        "message": "OIDC authentication complete.",
        "subject": id_claims["sub"],
        "role_code": id_claims.get("role_code", "citizen"),
        "email": id_claims.get("email"),
        "amr": id_claims.get("amr", ["pwd"]),
        "csrf_token": bundle.csrf_token,
        "access_token": bundle.access_token,
        "token_type": "Bearer",
    }


@router.get("/api/v1/auth/oidc/userinfo")
def oidc_userinfo(principal: Principal = Depends(get_current_principal)) -> dict[str, Any]:
    """Return standard OIDC UserInfo claims for the active principal."""
    return {
        "sub": f"{principal.subject_type}:{principal.user_id}",
        "email": principal.email,
        "name": principal.name,
        "subject_type": principal.subject_type,
        "user_id": principal.user_id,
        "role_code": principal.role_code,
        "org_id": principal.org_id,
        "org_ids": sorted(principal.org_ids),
        "jurisdiction_ids": sorted(principal.jurisdiction_ids),
        "ward_ids": sorted(principal.ward_ids),
        "amr": list(principal.amr),
        "mfa_verified": principal.mfa_verified,
        "sid": principal.session_id,
    }


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
@router.post("/api/v1/auth/register", status_code=status.HTTP_201_CREATED)
def register_citizen(
    request: Request,
    response: Response,
    payload: CitizenRegisterRequest,
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Register a citizen account enforcing >=10-char password complexity and cookie session."""
    enforce_rate_limit(request, "auth_register")
    settings = _resolve_settings(request)

    name = payload.name.strip()
    email = payload.email.strip().lower()
    phone = payload.phone.strip()
    password = payload.password
    lang = "kn" if payload.preferred_lang == "kn" else "en"

    if not name or not email or not phone or not password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Name, email, phone, and password are required.",
        )
    if not EMAIL_RE.match(email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a valid email address.",
        )

    validate_password_strength(password, email=email)

    existing = db.scalar(select(Citizen.citizen_id).where(Citizen.email == email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    citizen = Citizen(
        name=name,
        email=email,
        phone=phone,
        password_hash=hash_password(password),
        preferred_lang=lang,
        password_changed_at=datetime.now(UTC),
    )
    db.add(citizen)
    db.flush()
    citizen.oidc_issuer = settings.oidc_issuer_url.rstrip("/")
    citizen.oidc_subject = f"citizen:{citizen.citizen_id}"

    bundle = create_user_session(
        db,
        request=request,
        settings=settings,
        subject_type="citizen",
        subject_id=citizen.citizen_id,
        role_code="citizen",
        email=email,
        name=citizen.name,
        auth_method="oidc_password",
        amr=["pwd"],
        mfa_verified=False,
    )
    record_audit_event(
        db,
        event_type="CITIZEN_REGISTERED",
        actor_type="citizen",
        actor_id=citizen.citizen_id,
        actor_role="citizen",
        org_id=None,
        target_type="citizen",
        target_id=str(citizen.citizen_id),
        details={"email": email},
    )
    set_auth_cookies(response, bundle=bundle, settings=settings)

    return {
        "message": "Citizen registered successfully.",
        "citizen_id": citizen.citizen_id,
        "user_id": citizen.citizen_id,
        "name": citizen.name,
        "email": email,
        "role_code": "citizen",
        "csrf_token": bundle.csrf_token,
        "access_token": bundle.access_token,
        "token_type": "Bearer",
    }


@router.post("/auth/login")
@router.post("/api/v1/auth/login")
def login_citizen(
    request: Request,
    response: Response,
    payload: LoginRequest,
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Authenticate a citizen via standards-backed OIDC session + HttpOnly cookies."""
    enforce_rate_limit(request, "auth_login")
    settings = _resolve_settings(request)

    subject_type, subject_id, role_code, email, name, org_id, amr, mfa_verified = (
        _authenticate_subject_credentials(
            db,
            portal_type="citizen",
            email=payload.email,
            password=payload.password,
            mfa_code=None,
            settings=settings,
        )
    )
    cit = db.get(Citizen, subject_id)
    assert cit is not None
    bundle = create_user_session(
        db,
        request=request,
        settings=settings,
        subject_type=subject_type,
        subject_id=subject_id,
        role_code=role_code,
        email=email,
        name=name,
        org_id=org_id,
        auth_method="oidc_password",
        amr=amr,
        mfa_verified=mfa_verified,
    )
    record_audit_event(
        db,
        event_type="CITIZEN_LOGIN_SUCCESS",
        actor_type="citizen",
        actor_id=subject_id,
        actor_role="citizen",
        org_id=None,
        target_type="user_session",
        target_id=bundle.session_id,
        details={"auth_method": "oidc_password"},
    )
    set_auth_cookies(response, bundle=bundle, settings=settings)

    return {
        "message": "Login successful.",
        "citizen_id": cit.citizen_id,
        "user_id": cit.citizen_id,
        "name": cit.name,
        "email": cit.email,
        "phone": cit.phone,
        "role_code": "citizen",
        "csrf_token": bundle.csrf_token,
        "access_token": bundle.access_token,
        "token_type": "Bearer",
    }


@router.post("/auth/officer-login")
@router.post("/api/v1/auth/staff-login")
def login_staff(
    request: Request,
    response: Response,
    payload: LoginRequest,
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Authenticate municipal/agency staff enforcing lockout, activation & admin MFA."""
    enforce_rate_limit(request, "staff_login")
    settings = _resolve_settings(request)

    try:
        subject_type, subject_id, role_code, email, name, org_id, amr, mfa_verified = (
            _authenticate_subject_credentials(
                db,
                portal_type="staff",
                email=payload.email,
                password=payload.password,
                mfa_code=payload.mfa_code,
                settings=settings,
            )
        )
    except HTTPException as exc:
        if exc.status_code == status.HTTP_403_FORBIDDEN and isinstance(exc.detail, dict):
            response.status_code = status.HTTP_403_FORBIDDEN
            return exc.detail
        raise

    off = db.get(Officer, subject_id)
    org = db.get(Organization, org_id) if org_id is not None else None
    assert off is not None and org is not None

    bundle = create_user_session(
        db,
        request=request,
        settings=settings,
        subject_type=subject_type,
        subject_id=subject_id,
        role_code=role_code,
        email=email,
        name=name,
        org_id=org_id,
        auth_method="oidc_password",
        amr=amr,
        mfa_verified=mfa_verified,
    )
    record_audit_event(
        db,
        event_type="STAFF_LOGIN_SUCCESS",
        actor_type="officer",
        actor_id=off.officer_id,
        actor_role=off.role_code,
        org_id=off.org_id,
        target_type="user_session",
        target_id=bundle.session_id,
        details={"mfa_verified": mfa_verified},
    )
    set_auth_cookies(response, bundle=bundle, settings=settings)

    mfa_enrollment_required = off.role_code in ADMIN_MFA_REQUIRED_ROLES and not off.mfa_enabled
    return {
        "message": "Officer login successful.",
        "officer_id": off.officer_id,
        "user_id": off.officer_id,
        "name": off.name,
        "email": off.email,
        "role_code": off.role_code,
        "department_id": off.org_id,
        "department_name": org.name_en,
        "jurisdiction_id": off.jurisdiction_id,
        "ward_id": off.ward_id,
        "is_admin": off.role_code == "gba_admin",
        "mfa_enabled": off.mfa_enabled,
        "mfa_verified": mfa_verified,
        "mfa_enrollment_required": mfa_enrollment_required,
        "csrf_token": bundle.csrf_token,
        "access_token": bundle.access_token,
        "token_type": "Bearer",
    }


@router.post("/api/v1/auth/mfa/enroll")
def enroll_totp_mfa(
    request: Request,
    principal: Principal = Depends(get_enrollment_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Generate encrypted RFC 6238 TOTP secret and single-use backup codes for staff/admins."""
    if not principal.is_staff:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only municipal and agency staff enroll TOTP MFA here.",
        )

    settings = _resolve_settings(request)
    off = db.get(Officer, principal.user_id)
    if off is None:
        raise _fail_401("Staff account not found.")

    secret = generate_totp_secret()
    recovery_codes, hashed_json = generate_recovery_codes()
    off.mfa_secret_encrypted = encrypt_mfa_secret(secret, settings)
    off.mfa_recovery_codes_hash_json = hashed_json

    record_audit_event(
        db,
        event_type="MFA_ENROLLMENT_INITIATED",
        actor_type="officer",
        actor_id=off.officer_id,
        actor_role=off.role_code,
        org_id=off.org_id,
        target_type="officer",
        target_id=str(off.officer_id),
        details={},
    )
    return {
        "otpauth_uri": build_otpauth_uri(secret, account_email=off.email),
        "secret_base32": secret,
        "recovery_codes": recovery_codes,
        "mfa_enabled": off.mfa_enabled,
    }


@router.post("/api/v1/auth/mfa/verify-enrollment")
def verify_totp_enrollment(
    request: Request,
    response: Response,
    payload: MfaVerifyCodeRequest,
    principal: Principal = Depends(get_enrollment_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Verify initial TOTP code, activate MFA, and upgrade current session to LOA-2."""
    enforce_rate_limit(request, "mfa_challenge")
    if not principal.is_staff:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff role required.")

    settings = _resolve_settings(request)
    off = db.get(Officer, principal.user_id)
    if off is None or not off.mfa_secret_encrypted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA enrollment has not been initiated.",
        )

    secret = decrypt_mfa_secret(off.mfa_secret_encrypted, settings)
    if not verify_totp(secret, payload.totp_code):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid TOTP verification code.",
        )

    now = datetime.now(UTC)
    off.mfa_enabled = True
    off.mfa_enrolled_at = now
    revoke_session_by_id(db, principal.session_id)

    bundle = create_user_session(
        db,
        request=request,
        settings=settings,
        subject_type="officer",
        subject_id=off.officer_id,
        role_code=off.role_code,
        email=off.email,
        name=off.name,
        org_id=off.org_id,
        auth_method="oidc_mfa",
        amr=["pwd", "otp"],
        mfa_verified=True,
    )
    record_audit_event(
        db,
        event_type="MFA_ENROLLED",
        actor_type="officer",
        actor_id=off.officer_id,
        actor_role=off.role_code,
        org_id=off.org_id,
        target_type="officer",
        target_id=str(off.officer_id),
        details={"session_upgraded": bundle.session_id},
    )
    set_auth_cookies(response, bundle=bundle, settings=settings)

    return {
        "message": "MFA enabled and session verified.",
        "mfa_enabled": True,
        "mfa_verified": True,
        "csrf_token": bundle.csrf_token,
        "access_token": bundle.access_token,
        "token_type": "Bearer",
    }


@router.post("/api/v1/auth/mfa/challenge")
def complete_mfa_challenge(
    request: Request,
    response: Response,
    payload: MfaChallengeRequest,
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Exchange short-lived MFA challenge token + TOTP/backup code for full session cookies."""
    enforce_rate_limit(request, "mfa_challenge")
    settings = _resolve_settings(request)
    claims = verify_oidc_jwt(
        payload.challenge_token,
        settings=settings,
        expected_typ="mfa_challenge",
    )
    officer_id = int(claims["uid"])
    off = db.get(Officer, officer_id)
    if off is None or not off.is_active or not off.mfa_enabled or not off.mfa_secret_encrypted:
        raise _fail_401("Invalid MFA challenge target.")

    check_account_lockout(off)
    secret = decrypt_mfa_secret(off.mfa_secret_encrypted, settings)
    ok_totp = verify_totp(secret, payload.totp_code)
    ok_backup = False
    if not ok_totp:
        ok_backup, updated_json = consume_recovery_code(
            off.mfa_recovery_codes_hash_json, payload.totp_code
        )
        if ok_backup:
            off.mfa_recovery_codes_hash_json = updated_json

    if not ok_totp and not ok_backup:
        locked = record_failed_login(off)
        record_audit_event(
            db,
            event_type="MFA_CHALLENGE_FAILED",
            actor_type="officer",
            actor_id=off.officer_id,
            actor_role=off.role_code,
            org_id=off.org_id,
            target_type="officer",
            target_id=str(off.officer_id),
            details={"locked_triggered": locked},
        )
        db.commit()
        if locked:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Account locked due to failed MFA verification attempts.",
                headers={"Retry-After": "900"},
            )
        raise _fail_401("Invalid MFA code.")

    clear_failed_logins(off)
    org = db.get(Organization, off.org_id)
    bundle = create_user_session(
        db,
        request=request,
        settings=settings,
        subject_type="officer",
        subject_id=off.officer_id,
        role_code=off.role_code,
        email=off.email,
        name=off.name,
        org_id=off.org_id,
        auth_method="oidc_mfa",
        amr=["pwd", "otp"],
        mfa_verified=True,
    )
    record_audit_event(
        db,
        event_type="MFA_CHALLENGE_VERIFIED",
        actor_type="officer",
        actor_id=off.officer_id,
        actor_role=off.role_code,
        org_id=off.org_id,
        target_type="user_session",
        target_id=bundle.session_id,
        details={"used_backup_code": ok_backup},
    )
    set_auth_cookies(response, bundle=bundle, settings=settings)

    return {
        "message": "MFA challenge verified.",
        "officer_id": off.officer_id,
        "user_id": off.officer_id,
        "name": off.name,
        "email": off.email,
        "role_code": off.role_code,
        "department_id": off.org_id,
        "department_name": org.name_en if org else "",
        "is_admin": off.role_code == "gba_admin",
        "mfa_verified": True,
        "csrf_token": bundle.csrf_token,
        "access_token": bundle.access_token,
        "token_type": "Bearer",
    }


@router.post("/api/v1/auth/refresh")
def refresh_session(
    request: Request,
    response: Response,
    payload: RefreshTokenPayload | None = None,
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Rotate refresh token with automatic reuse-detection family revocation."""
    enforce_rate_limit(request, "session_refresh")
    settings = _resolve_settings(request)
    cookie_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    raw_refresh = (payload.refresh_token if payload else None) or cookie_refresh or ""

    try:
        bundle, _ = rotate_user_session(db, raw_refresh_token=raw_refresh, settings=settings)
    except HTTPException:
        clear_auth_cookies(response, settings=settings)
        raise

    set_auth_cookies(response, bundle=bundle, settings=settings)
    return {
        "message": "Session refreshed.",
        "expires_in": bundle.expires_in,
        "csrf_token": bundle.csrf_token,
        "access_token": bundle.access_token,
        "token_type": "Bearer",
    }


@router.get("/api/v1/auth/me")
def get_me(principal: Principal = Depends(get_enrollment_principal)) -> dict[str, Any]:
    """Return the authenticated caller's server-verified identity and jurisdiction scopes."""
    return {
        "user_id": principal.user_id,
        "subject_type": principal.subject_type,
        "role_code": principal.role_code,
        "name": principal.name,
        "email": principal.email,
        "org_id": principal.org_id,
        "org_ids": sorted(principal.org_ids),
        "jurisdiction_ids": sorted(principal.jurisdiction_ids),
        "ward_ids": sorted(principal.ward_ids),
        "mfa_enrolled": principal.mfa_enrolled,
        "mfa_verified": principal.mfa_verified,
        "mfa_enrollment_required": (
            principal.role_code in ADMIN_MFA_REQUIRED_ROLES and not principal.mfa_enrolled
        ),
        "amr": list(principal.amr),
        "session_id": principal.session_id,
    }


@router.get("/api/v1/auth/sessions")
def list_my_sessions(
    principal: Principal = Depends(get_enrollment_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, list[dict[str, Any]]]:
    """List tracked sessions belonging to the authenticated caller."""
    rows = db.scalars(
        select(UserSession)
        .where(
            UserSession.subject_type == principal.subject_type,
            UserSession.subject_id == principal.user_id,
        )
        .order_by(UserSession.created_at.desc())
    ).all()
    return {
        "sessions": [
            {
                "session_id": s.session_id,
                "auth_method": s.auth_method,
                "mfa_verified": s.mfa_verified,
                "is_current": s.session_id == principal.session_id,
                "revoked_at": s.revoked_at.isoformat() if s.revoked_at else None,
                "expires_at": s.expires_at.isoformat(),
                "created_at": s.created_at.isoformat(),
            }
            for s in rows
        ]
    }


@router.post("/auth/logout")
@router.post("/api/v1/auth/logout")
def logout_current_session(
    request: Request,
    response: Response,
    principal: Principal = Depends(get_enrollment_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, str]:
    """Revoke the current tracked session and clear auth cookies."""
    settings = _resolve_settings(request)
    revoke_session_by_id(db, principal.session_id)
    record_audit_event(
        db,
        event_type="SESSION_REVOKED",
        actor_type=principal.subject_type,
        actor_id=principal.user_id,
        actor_role=principal.role_code,
        org_id=principal.org_id,
        target_type="user_session",
        target_id=principal.session_id,
        details={"mode": "logout"},
    )
    clear_auth_cookies(response, settings=settings)
    return {"message": "Logged out successfully."}


@router.post("/api/v1/auth/logout-all")
def logout_all_sessions(
    request: Request,
    response: Response,
    principal: Principal = Depends(get_enrollment_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Revoke all active sessions for the current user across all devices."""
    settings = _resolve_settings(request)
    revoked_count = revoke_all_subject_sessions(
        db, subject_type=principal.subject_type, subject_id=principal.user_id
    )
    record_audit_event(
        db,
        event_type="ALL_SESSIONS_REVOKED",
        actor_type=principal.subject_type,
        actor_id=principal.user_id,
        actor_role=principal.role_code,
        org_id=principal.org_id,
        target_type=principal.subject_type,
        target_id=str(principal.user_id),
        details={"revoked_count": revoked_count},
    )
    clear_auth_cookies(response, settings=settings)
    return {"message": "All sessions revoked.", "revoked_count": revoked_count}


@router.delete("/api/v1/auth/sessions/{session_id}")
def revoke_specific_session(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, str]:
    """Revoke one specific session belonging to the authenticated caller."""
    row = db.get(UserSession, session_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
    if row.subject_type != principal.subject_type or row.subject_id != principal.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot revoke a session belonging to another user.",
        )
    revoke_session_by_id(db, session_id)
    return {"message": "Session revoked.", "session_id": session_id}


@router.post("/api/v1/auth/recovery/request", status_code=status.HTTP_202_ACCEPTED)
def request_account_recovery(
    request: Request,
    payload: RecoveryRequestPayload,
    db: Session = Depends(get_db_session),
) -> dict[str, str]:
    """Initiate password recovery using anti-enumeration response & single-use hashed token."""
    enforce_rate_limit(request, "account_recovery")
    if payload.subject_type not in ("citizen", "officer"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="subject_type must be 'citizen' or 'officer'.",
        )
    settings = _resolve_settings(request)
    create_recovery_request(
        db,
        email=payload.email,
        subject_type=payload.subject_type,
        ip_hash=hash_client_ip(request),
        app_env=settings.app_env,
        outbox=get_security_outbox(request.app),
    )
    return {
        "message": "If an active account matches that email, recovery instructions have been queued.",
        "status": "accepted",
    }


@router.post("/api/v1/auth/recovery/confirm")
def confirm_recovery(
    request: Request,
    payload: RecoveryConfirmPayload,
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Complete account recovery with single-use token, strong password & full session revocation."""
    enforce_rate_limit(request, "account_recovery_confirm")
    subject_type, subject_id = confirm_account_recovery(
        db,
        raw_token=payload.token,
        new_password=payload.new_password,
    )
    return {
        "message": "Password updated and all prior sessions revoked.",
        "subject_type": subject_type,
        "user_id": subject_id,
    }


@router.post("/api/v1/auth/officer-onboarding/request", status_code=status.HTTP_201_CREATED)
def submit_officer_onboarding_request(
    request: Request,
    payload: OnboardingRequestPayload,
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Submit a staff onboarding request; remains non-loginable until admin approval."""
    enforce_rate_limit(request, "officer_onboarding")
    clean_email = payload.email.strip().lower()
    if not EMAIL_RE.match(clean_email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Valid official email required."
        )
    if payload.role_code not in VALID_STAFF_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid requested role '{payload.role_code}'.",
        )

    org = db.scalar(select(Organization).where(Organization.code == payload.org_code.strip().upper()))
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown organization code '{payload.org_code}'.",
        )

    jur_id: int | None = None
    if payload.jurisdiction_code:
        jur = db.scalar(
            select(Jurisdiction).where(
                Jurisdiction.code == payload.jurisdiction_code.strip().upper(),
                Jurisdiction.org_id == org.org_id,
            )
        )
        if jur is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Jurisdiction does not belong to the requested organization.",
            )
        jur_id = jur.jurisdiction_id

    if payload.ward_id is not None:
        ward = db.get(Ward, payload.ward_id)
        if ward is None or ward.org_id != org.org_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Ward does not belong to the requested organization.",
            )

    if db.scalar(select(Officer.officer_id).where(Officer.email == clean_email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An officer account with this email already exists.",
        )

    existing_req = db.scalar(
        select(OfficerOnboardingRequest).where(
            OfficerOnboardingRequest.email == clean_email,
            OfficerOnboardingRequest.status.in_(("pending", "approved")),
        )
    )
    if existing_req is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active onboarding request for this email is already under review.",
        )

    req_row = OfficerOnboardingRequest(
        email=clean_email,
        name=payload.name.strip(),
        employee_code=payload.employee_code.strip(),
        requested_org_id=org.org_id,
        requested_jurisdiction_id=jur_id,
        requested_ward_id=payload.ward_id,
        requested_role_code=payload.role_code,
        justification=payload.justification.strip(),
        status="pending",
    )
    db.add(req_row)
    db.flush()

    record_audit_event(
        db,
        event_type="OFFICER_ONBOARDING_REQUESTED",
        actor_type="applicant",
        actor_id=None,
        actor_role="applicant",
        org_id=org.org_id,
        target_type="officer_onboarding_request",
        target_id=str(req_row.request_id),
        details={"email": clean_email, "requested_role": payload.role_code, "org_code": org.code},
    )
    return {
        "message": "Onboarding request submitted for administrative approval.",
        "request_id": req_row.request_id,
        "status": req_row.status,
    }


@router.post("/api/v1/auth/officer-onboarding/activate")
def activate_approved_officer(
    request: Request,
    payload: OnboardingActivatePayload,
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Activate an admin-approved officer using a one-time token and strong password."""
    enforce_rate_limit(request, "officer_onboarding_activate")
    now = datetime.now(UTC)
    req_row = db.scalar(
        select(OfficerOnboardingRequest).where(
            OfficerOnboardingRequest.activation_token_hash
            == hash_opaque_secret(payload.activation_token),
            OfficerOnboardingRequest.status == "approved",
        )
    )
    if req_row is None or req_row.activation_expires_at is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Onboarding activation token is invalid or already used.",
        )

    exp = (
        req_row.activation_expires_at.replace(tzinfo=UTC)
        if req_row.activation_expires_at.tzinfo is None
        else req_row.activation_expires_at
    )
    if exp <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Onboarding activation token has expired.",
        )

    validate_password_strength(payload.password, email=req_row.email)

    settings = _resolve_settings(request)
    officer = Officer(
        org_id=req_row.requested_org_id,
        jurisdiction_id=req_row.requested_jurisdiction_id,
        ward_id=req_row.requested_ward_id,
        role_code=req_row.requested_role_code,
        employee_code=req_row.employee_code,
        name=req_row.name,
        email=req_row.email,
        password_hash=hash_password(payload.password),
        is_active=True,
        mfa_enabled=False,
        approved_by_officer_id=req_row.reviewed_by_officer_id,
        approved_at=req_row.reviewed_at or now,
        password_changed_at=now,
        is_demo=False,
    )
    db.add(officer)
    db.flush()
    officer.oidc_issuer = settings.oidc_issuer_url.rstrip("/")
    officer.oidc_subject = f"officer:{officer.officer_id}"

    db.add(
        StaffScope(
            officer_id=officer.officer_id,
            org_id=req_row.requested_org_id,
            jurisdiction_id=req_row.requested_jurisdiction_id,
            ward_id=req_row.requested_ward_id,
            role_code=req_row.requested_role_code,
            is_active=True,
            granted_by_officer_id=req_row.reviewed_by_officer_id,
        )
    )

    req_row.status = "activated"
    req_row.activated_at = now
    req_row.activation_token_hash = None

    record_audit_event(
        db,
        event_type="OFFICER_ONBOARDING_ACTIVATED",
        actor_type="officer",
        actor_id=officer.officer_id,
        actor_role=officer.role_code,
        org_id=officer.org_id,
        target_type="officer",
        target_id=str(officer.officer_id),
        details={"request_id": req_row.request_id},
    )

    return {
        "message": "Officer account activated. Sign in to continue.",
        "officer_id": officer.officer_id,
        "role_code": officer.role_code,
        "mfa_enrollment_required": officer.role_code in ADMIN_MFA_REQUIRED_ROLES,
    }
