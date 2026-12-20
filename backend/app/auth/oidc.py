"""Standards-based OIDC 1.0 / OAuth 2.1 (RS256 JWKS, Discovery, PKCE S256) provider & RP."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from fastapi import HTTPException, status

from app.core.config import BACKEND_DIR, Settings

OIDC_ACCESS_TTL_SECONDS = 15 * 60
_KEY_LOCK = threading.Lock()
_PROCESS_RSA_KEY: tuple[str, RSAPrivateKey, dict[str, Any]] | None = None
_EXTERNAL_JWKS_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _b64u_uint(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64u_bytes(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _jwk_from_private_key(private_key: RSAPrivateKey) -> tuple[str, dict[str, Any]]:
    public_numbers = private_key.public_key().public_numbers()
    jwk_core = {
        "e": _b64u_uint(public_numbers.e),
        "kty": "RSA",
        "n": _b64u_uint(public_numbers.n),
    }
    thumbprint_input = json.dumps(jwk_core, separators=(",", ":"), sort_keys=True).encode("utf-8")
    kid = _b64u_bytes(hashlib.sha256(thumbprint_input).digest())[:24]
    public_jwk = {
        **jwk_core,
        "kid": kid,
        "use": "sig",
        "alg": "RS256",
    }
    return kid, public_jwk


def _load_or_create_dev_rsa_key(settings: Settings) -> tuple[str, RSAPrivateKey, dict[str, Any]]:
    global _PROCESS_RSA_KEY
    with _KEY_LOCK:
        if _PROCESS_RSA_KEY is not None:
            return _PROCESS_RSA_KEY

        key_file = Path(BACKEND_DIR) / "secrets" / "oidc_dev_rsa.pem"
        private_key: RSAPrivateKey | None = None

        if settings.app_env == "development" and key_file.exists():
            loaded = serialization.load_pem_private_key(key_file.read_bytes(), password=None)
            if isinstance(loaded, RSAPrivateKey):
                private_key = loaded

        if private_key is None:
            private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            if settings.app_env == "development":
                key_file.parent.mkdir(parents=True, exist_ok=True)
                pem = private_key.private_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PrivateFormat.PKCS8,
                    encryption_algorithm=serialization.NoEncryption(),
                )
                key_file.write_bytes(pem)
                try:
                    os.chmod(key_file, 0o600)
                except OSError:
                    pass

        kid, public_jwk = _jwk_from_private_key(private_key)
        _PROCESS_RSA_KEY = (kid, private_key, public_jwk)
        return _PROCESS_RSA_KEY


def get_embedded_jwks(settings: Settings) -> dict[str, Any]:
    """Return RFC 7517 public JWKS dictionary for embedded_dev OIDC mode."""
    if settings.oidc_mode != "embedded_dev" or settings.app_env == "production":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Embedded OIDC JWKS is disabled when external OIDC provider is active.",
        )
    _, _, public_jwk = _load_or_create_dev_rsa_key(settings)
    return {"keys": [public_jwk]}


def build_oidc_discovery_document(settings: Settings) -> dict[str, Any]:
    """Return OpenID Connect Discovery 1.0 metadata for the active OIDC issuer."""
    issuer = settings.oidc_issuer_url.rstrip("/")
    return {
        "issuer": issuer,
        "authorization_endpoint": f"{issuer}/authorize",
        "token_endpoint": f"{issuer}/token",
        "userinfo_endpoint": f"{issuer}/userinfo",
        "jwks_uri": settings.oidc_jwks_uri or f"{issuer}/jwks.json",
        "end_session_endpoint": f"{issuer}/logout",
        "revocation_endpoint": f"{issuer}/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "subject_types_supported": ["public"],
        "id_token_signing_alg_values_supported": ["RS256"],
        "code_challenge_methods_supported": ["S256"],
        "scopes_supported": ["openid", "profile", "email", "roles"],
        "claims_supported": [
            "sub",
            "iss",
            "aud",
            "exp",
            "iat",
            "nbf",
            "jti",
            "sid",
            "nonce",
            "email",
            "name",
            "role_code",
            "subject_type",
            "org_id",
            "amr",
        ],
    }


def generate_pkce_pair() -> tuple[str, str]:
    """Generate RFC 7636 PKCE verifier and S256 challenge."""
    verifier = _b64u_bytes(secrets.token_bytes(32))
    challenge = _b64u_bytes(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


def verify_pkce_s256(code_verifier: str, expected_challenge: str) -> bool:
    """Verify RFC 7636 S256 PKCE code_verifier against stored code_challenge."""
    if not code_verifier or len(code_verifier) < 43 or len(code_verifier) > 128:
        return False
    computed = _b64u_bytes(hashlib.sha256(code_verifier.encode("ascii")).digest())
    return hmac.compare_digest(computed, expected_challenge)


def build_oidc_authorization_url(
    settings: Settings,
    *,
    client_id: str,
    redirect_uri: str,
    state: str,
    nonce: str,
    code_challenge: str,
    portal_type: str,
) -> str:
    """Build standards-compliant OAuth 2.1 / OIDC Authorization Code + PKCE URL."""
    base_authorize = (
        f"{settings.oidc_issuer_url.rstrip('/')}/protocol/openid-connect/auth"
        if settings.oidc_mode == "external"
        else f"{settings.oidc_issuer_url.rstrip('/')}/authorize"
    )
    query = urlencode(
        {
            "client_id": client_id,
            "response_type": "code",
            "scope": "openid profile email roles",
            "redirect_uri": redirect_uri,
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "portal_type": portal_type,
        }
    )
    return f"{base_authorize}?{query}"


@dataclass(frozen=True)
class MintedOidcTokens:
    access_token: str
    id_token: str
    expires_in: int
    token_type: str = "Bearer"  # noqa: S105


def mint_oidc_tokens(
    settings: Settings,
    *,
    subject_type: str,
    subject_id: int,
    role_code: str,
    email: str,
    name: str,
    session_id: str,
    org_id: int | None = None,
    amr: list[str] | None = None,
    nonce: str | None = None,
    client_id: str | None = None,
    ttl_seconds: int = OIDC_ACCESS_TTL_SECONDS,
    is_bff_external_session: bool = False,
) -> MintedOidcTokens:
    """Mint signed RS256 OIDC tokens (embedded_dev) or BFF session JWT (external OIDC)."""
    if not is_bff_external_session and (
        settings.oidc_mode != "embedded_dev" or settings.app_env == "production"
    ):
        raise RuntimeError(
            "Local OIDC IdP minting is disallowed when OIDC_MODE=external or APP_ENV=production."
        )

    kid, private_key, _ = _load_or_create_dev_rsa_key(settings)
    now = datetime.now(UTC)
    exp = now + timedelta(seconds=ttl_seconds)
    issuer = (
        "civicpulse-bff"
        if is_bff_external_session
        else settings.oidc_issuer_url.rstrip("/")
    )
    subject = f"{subject_type}:{subject_id}"
    amr_list = amr or ["pwd"]

    common = {
        "iss": issuer,
        "sub": subject,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "sid": session_id,
        "subject_type": subject_type,
        "uid": subject_id,
        "role_code": role_code,
        "org_id": org_id,
        "email": email,
        "name": name,
        "amr": amr_list,
    }
    access_claims = {
        **common,
        "aud": settings.oidc_audience,
        "jti": uuid4().hex,
        "typ": "BFFSession" if is_bff_external_session else "Bearer",
    }
    id_claims: dict[str, Any] = {
        **common,
        "aud": client_id or settings.oidc_audience,
        "jti": uuid4().hex,
        "typ": "ID",
        "acr": "urn:civicpulse:loa:2" if "otp" in amr_list else "urn:civicpulse:loa:1",
    }
    if nonce:
        id_claims["nonce"] = nonce

    headers = {"kid": kid, "typ": "JWT"}
    access_jwt = jwt.encode(access_claims, private_key, algorithm="RS256", headers=headers)
    id_jwt = jwt.encode(id_claims, private_key, algorithm="RS256", headers=headers)
    return MintedOidcTokens(
        access_token=access_jwt,
        id_token=id_jwt,
        expires_in=ttl_seconds,
    )


def mint_mfa_challenge_token(
    settings: Settings,
    *,
    officer_id: int,
    email: str,
) -> str:
    """Mint a short-lived (5 min) RS256 MFA second-factor challenge token."""
    kid, private_key, _ = _load_or_create_dev_rsa_key(settings)
    now = datetime.now(UTC)
    claims = {
        "iss": settings.oidc_issuer_url.rstrip("/"),
        "aud": settings.oidc_audience,
        "sub": f"mfa_challenge:{officer_id}",
        "uid": officer_id,
        "email": email,
        "typ": "mfa_challenge",
        "jti": uuid4().hex,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=5)).timestamp()),
    }
    return jwt.encode(
        claims,
        private_key,
        algorithm="RS256",
        headers={"kid": kid, "typ": "JWT"},
    )


def _fetch_external_jwks(settings: Settings, *, force_refresh: bool = False) -> dict[str, Any]:
    issuer = settings.oidc_issuer_url.rstrip("/")
    cache_key = settings.oidc_jwks_uri or issuer
    now = time.monotonic()

    if not force_refresh and cache_key in _EXTERNAL_JWKS_CACHE:
        cached_at, cached_jwks = _EXTERNAL_JWKS_CACHE[cache_key]
        if now - cached_at < 300:
            return cached_jwks

    jwks_uri = settings.oidc_jwks_uri.strip()
    if not jwks_uri:
        discovery_resp = httpx.get(f"{issuer}/.well-known/openid-configuration", timeout=5.0)
        discovery_resp.raise_for_status()
        jwks_uri = str(discovery_resp.json()["jwks_uri"])

    jwks_resp = httpx.get(jwks_uri, timeout=5.0)
    jwks_resp.raise_for_status()
    jwks_dict = jwks_resp.json()
    _EXTERNAL_JWKS_CACHE[cache_key] = (now, jwks_dict)
    return jwks_dict


@lru_cache(maxsize=8)
def clear_external_jwks_cache() -> None:
    _EXTERNAL_JWKS_CACHE.clear()


def verify_oidc_jwt(
    token: str,
    *,
    settings: Settings,
    expected_audience: str | None = None,
    expected_typ: str = "Bearer",
    allow_bff_session: bool = False,
) -> dict[str, Any]:
    """Cryptographically verify an OIDC RS256 JWT via local or external JWKS."""
    if not token or token.count(".") != 2:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or malformed authentication token.",
        )

    try:
        header = jwt.get_unverified_header(token)
        unverified_claims = jwt.decode(
            token,
            options={"verify_signature": False, "verify_exp": False, "verify_aud": False},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed JWT header.",
        ) from exc

    if header.get("alg") != "RS256":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unsupported JWT signing algorithm; RS256 required.",
        )

    kid = header.get("kid")
    is_bff = (
        allow_bff_session
        and settings.oidc_mode == "external"
        and unverified_claims.get("iss") == "civicpulse-bff"
        and unverified_claims.get("typ") == "BFFSession"
    )
    if is_bff:
        _, _, bff_jwk = _load_or_create_dev_rsa_key(settings)
        jwks_dict = {"keys": [bff_jwk]}
        expected_issuer = "civicpulse-bff"
        target_typ = "BFFSession"
    elif settings.oidc_mode == "embedded_dev":
        jwks_dict = get_embedded_jwks(settings)
        expected_issuer = settings.oidc_issuer_url.rstrip("/")
        target_typ = expected_typ
    else:
        jwks_dict = _fetch_external_jwks(settings)
        expected_issuer = settings.oidc_issuer_url.rstrip("/")
        target_typ = expected_typ

    try:
        jwk_set = jwt.PyJWKSet.from_dict(jwks_dict)
        signing_key = (
            next((k for k in jwk_set.keys if k.key_id == kid), None)
            if kid
            else (jwk_set.keys[0] if jwk_set.keys else None)
        )
        if signing_key is None and settings.oidc_mode == "external" and not is_bff:
            jwks_dict = _fetch_external_jwks(settings, force_refresh=True)
            jwk_set = jwt.PyJWKSet.from_dict(jwks_dict)
            signing_key = next((k for k in jwk_set.keys if k.key_id == kid), None)

        if signing_key is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="No matching signing JWK found for token.",
            )

        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=expected_audience or settings.oidc_audience,
            issuer=expected_issuer,
            options={"require": ["sub", "iss", "aud", "exp", "iat"]},
        )
    except HTTPException:
        raise
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired.",
        ) from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc

    if target_typ and claims.get("typ") != target_typ:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unexpected token type.",
        )

    return dict(claims)
