"""Compatibility facade delegating legacy imports to standards-based OIDC/RBAC modules."""

from app.auth.passwords import hash_password, verify_password
from app.auth.rbac import Principal, get_current_principal


def get_current_officer() -> Principal:
    raise RuntimeError(
        "Use app.auth.rbac.require_permission / get_current_principal FastAPI dependencies."
    )


__all__ = ["Principal", "get_current_officer", "get_current_principal", "hash_password", "verify_password"]
