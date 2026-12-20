"""Password complexity enforcement and bcrypt cost >= 12 hashing."""

from __future__ import annotations

import re

import bcrypt
from fastapi import HTTPException, status

BCRYPT_WORK_FACTOR = 12
MIN_PASSWORD_LENGTH = 10

_DISALLOWED_COMMON_PASSWORDS = {
    "password",
    "password123",
    "password@123",
    "citizen@123",
    "officer@123",
    "admin@1234",
    "welcome@123",
    "qwerty@123",
    "1234567890",
    "bengaluru@1",
}


def validate_password_strength(password: str, *, email: str | None = None) -> None:
    """Enforce >= 10 char mixed-class password policy and reject common secrets."""
    if not password or len(password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.",
        )

    lowered = password.strip().lower()
    if lowered in _DISALLOWED_COMMON_PASSWORDS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password is too common or insecure. Please choose a stronger password.",
        )

    if email:
        local_part = email.split("@", 1)[0].strip().lower()
        if local_part and len(local_part) >= 4 and local_part in lowered:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must not contain your email address.",
            )

    checks = [
        (r"[A-Z]", "one uppercase letter"),
        (r"[a-z]", "one lowercase letter"),
        (r"[0-9]", "one numeric digit"),
        (r"[^A-Za-z0-9]", "one special character"),
    ]
    missing = [label for pattern, label in checks if not re.search(pattern, password)]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Password must contain at least {', '.join(missing)}.",
        )


def hash_password(password: str) -> str:
    """Hash a password with bcrypt using cost factor >= 12."""
    return bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt(rounds=BCRYPT_WORK_FACTOR),
    ).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify plaintext password against stored bcrypt hash safely."""
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False
