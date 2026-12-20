"""Standards-compliant RFC 6238 TOTP MFA, encrypted secrets, and single-use backup codes."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import struct
import time
from pathlib import Path
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import BACKEND_DIR, Settings

TOTP_PERIOD_SECONDS = 30
TOTP_DIGITS = 6
TOTP_WINDOW_STEPS = 1
_EPHEMERAL_DEV_MFA_MATERIAL = secrets.token_bytes(32)


def _dev_mfa_key_material(settings: Settings) -> bytes:
    if settings.app_env != "development":
        return _EPHEMERAL_DEV_MFA_MATERIAL
    key_path = Path(BACKEND_DIR) / "secrets" / "mfa_dev.key"
    if key_path.exists():
        return key_path.read_bytes().strip()
    key_path.parent.mkdir(parents=True, exist_ok=True)
    raw = secrets.token_hex(32).encode("ascii")
    key_path.write_bytes(raw)
    try:
        os.chmod(key_path, 0o600)
    except OSError:
        pass
    return raw


def _fernet_for_settings(settings: Settings) -> Fernet:
    raw_secret = (
        settings.mfa_encryption_key.strip()
        or settings.auth_secret.strip()
    )
    ikm = raw_secret.encode("utf-8") if raw_secret else _dev_mfa_key_material(settings)
    derived = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"civicpulse-mfa-secret-v1",
        info=b"totp-secret-encryption",
    ).derive(ikm)
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_mfa_secret(secret: str, settings: Settings) -> str:
    """Encrypt a base32 TOTP secret at rest."""
    return _fernet_for_settings(settings).encrypt(secret.encode("utf-8")).decode("ascii")


def decrypt_mfa_secret(token: str, settings: Settings) -> str:
    """Decrypt a stored TOTP secret."""
    try:
        return _fernet_for_settings(settings).decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt MFA secret with configured key.") from exc


def generate_totp_secret() -> str:
    """Generate a 160-bit Base32 RFC 6238 TOTP secret without padding."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def build_otpauth_uri(
    secret: str,
    *,
    account_email: str,
    issuer: str = "CivicPulse Bengaluru",
) -> str:
    """Build standard otpauth:// provisioning URI compatible with Keycloak & Authenticator apps."""
    label = quote(f"{issuer}:{account_email}")
    issuer_param = quote(issuer)
    return (
        f"otpauth://totp/{label}"
        f"?secret={secret}&issuer={issuer_param}&algorithm=SHA1&digits={TOTP_DIGITS}&period={TOTP_PERIOD_SECONDS}"
    )


def compute_totp(secret: str, *, for_time: int | None = None) -> str:
    """Compute a 6-digit RFC 6238 TOTP code for the given Unix timestamp."""
    padded = secret.upper() + "=" * (-len(secret) % 8)
    key = base64.b32decode(padded, casefold=True)
    ts = int(time.time()) if for_time is None else int(for_time)
    counter = ts // TOTP_PERIOD_SECONDS
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    otp = binary % (10**TOTP_DIGITS)
    return f"{otp:0{TOTP_DIGITS}d}"


def verify_totp(secret: str, code: str, *, now_ts: int | None = None) -> bool:
    """Verify a 6-digit TOTP code with +-1 time step clock drift tolerance."""
    cleaned = code.strip().replace(" ", "")
    if not cleaned.isdigit() or len(cleaned) != TOTP_DIGITS:
        return False
    ts = int(time.time()) if now_ts is None else int(now_ts)
    for step_delta in range(-TOTP_WINDOW_STEPS, TOTP_WINDOW_STEPS + 1):
        candidate = compute_totp(secret, for_time=ts + (step_delta * TOTP_PERIOD_SECONDS))
        if hmac.compare_digest(candidate, cleaned):
            return True
    return False


def generate_recovery_codes(count: int = 8) -> tuple[list[str], str]:
    """Generate single-use MFA backup recovery codes and their SHA-256 JSON digest list."""
    raw_codes: list[str] = []
    hashed_codes: list[str] = []
    for _ in range(count):
        token = f"{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}"
        raw_codes.append(token)
        hashed_codes.append(hashlib.sha256(token.encode("utf-8")).hexdigest())
    return raw_codes, json.dumps(hashed_codes)


def consume_recovery_code(stored_hashes_json: str | None, code: str) -> tuple[bool, str]:
    """Verify and consume a single-use backup code, returning (matched, updated_json)."""
    if not stored_hashes_json:
        return False, "[]"
    try:
        hashes_list = list(json.loads(stored_hashes_json))
    except json.JSONDecodeError:
        return False, "[]"

    normalized = code.strip().upper()
    candidate_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    remaining: list[str] = []
    matched = False
    for h in hashes_list:
        if not matched and hmac.compare_digest(str(h), candidate_hash):
            matched = True
            continue
        remaining.append(str(h))
    return matched, json.dumps(remaining)
