"""Keep citizen messaging identities out of the database in readable form."""

from __future__ import annotations

import base64
import hashlib
import hmac
import re

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.auth.mfa import _dev_mfa_key_material
from app.core.config import Settings


def valid_user_id(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"TG\.[0-9]{1,20}", value) is not None


def telegram_identity_digest(user_id: str, settings: Settings) -> str:
    key = settings.effective_identity_key().encode("utf-8")
    return hmac.new(key, f"telegram:user:{user_id}".encode(), hashlib.sha256).hexdigest()


def _fernet(settings: Settings) -> Fernet:
    # The derivation constants are old names. Changing them makes stored identities unreadable.
    raw_secret = (
        settings.messaging_identity_key.strip()
        or settings.mfa_encryption_key.strip()
        or settings.auth_secret.strip()
    )
    ikm = raw_secret.encode("utf-8") if raw_secret else _dev_mfa_key_material(settings)
    derived = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"civicpulse-wa-msisdn-v1",
        info=b"whatsapp-recipient-msisdn",
    ).derive(ikm)
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_text(value: str, settings: Settings) -> str:
    return _fernet(settings).encrypt(value.encode()).decode("ascii")


def decrypt_text(token: str, settings: Settings) -> str:
    try:
        return _fernet(settings).decrypt(token.encode("ascii")).decode()
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt the stored value.") from exc


def encrypt_user_id(value: str, settings: Settings) -> str:
    return encrypt_text(value, settings)


def decrypt_user_id(token: str, settings: Settings) -> str:
    value = decrypt_text(token, settings)
    if not valid_user_id(value):
        raise ValueError("Invalid stored recipient.")
    return value
