"""Idempotent seeding for normalized RBAC permissions and role-permission mappings."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Permission, RolePermission

PERMISSIONS: list[tuple[str, str, str, str]] = [
    ("grievance:create", "grievance", "create", "Submit a civic grievance and initial evidence"),
    ("grievance:read", "grievance", "read", "View grievance details and status history"),
    ("grievance:triage", "grievance", "triage", "Validate or override AI category/priority"),
    ("grievance:assign", "grievance", "assign", "Assign grievance to officer or field worker"),
    ("grievance:work", "grievance", "work", "Update inspection/in-progress/verification state"),
    ("grievance:resolve", "grievance", "resolve", "Mark grievance as verified and resolved"),
    ("grievance:reject", "grievance", "reject", "Reject grievance with public justification"),
    ("grievance:reopen", "grievance", "reopen", "Reopen or appeal a resolved grievance"),
    ("work_order:manage", "work_order", "manage", "Create and complete field work orders"),
    ("analytics:read", "analytics", "read", "View operational and SLA intelligence metrics"),
    ("audit:read", "audit", "read", "Inspect and verify hash-chained audit logs"),
    ("privacy:manage", "privacy", "manage", "Export or erase own citizen personal data"),
    ("admin:staff", "admin", "staff", "Manage staff assignments and org SLA policies"),
]

ROLE_MATRIX: dict[str, list[tuple[str, str]]] = {
    "citizen": [
        ("grievance:create", "own"),
        ("grievance:read", "own"),
        ("grievance:reopen", "own"),
        ("privacy:manage", "own"),
    ],
    "field_worker": [
        ("grievance:read", "assigned"),
        ("grievance:work", "assigned"),
        ("work_order:manage", "assigned"),
        ("privacy:manage", "own"),
    ],
    "ward_officer": [
        ("grievance:read", "ward"),
        ("grievance:triage", "ward"),
        ("grievance:assign", "ward"),
        ("grievance:work", "ward"),
        ("grievance:resolve", "ward"),
        ("work_order:manage", "ward"),
        ("analytics:read", "ward"),
        ("privacy:manage", "own"),
    ],
    "dept_officer": [
        ("grievance:read", "org"),
        ("grievance:triage", "org"),
        ("grievance:assign", "org"),
        ("grievance:work", "org"),
        ("grievance:resolve", "org"),
        ("work_order:manage", "org"),
        ("analytics:read", "org"),
        ("privacy:manage", "own"),
    ],
    "supervisor": [
        ("grievance:read", "org"),
        ("grievance:triage", "org"),
        ("grievance:assign", "org"),
        ("grievance:work", "org"),
        ("grievance:resolve", "org"),
        ("grievance:reject", "org"),
        ("work_order:manage", "org"),
        ("analytics:read", "org"),
        ("privacy:manage", "own"),
    ],
    "corp_admin": [
        ("grievance:read", "org"),
        ("grievance:triage", "org"),
        ("grievance:assign", "org"),
        ("grievance:resolve", "org"),
        ("grievance:reject", "org"),
        ("analytics:read", "org"),
        ("audit:read", "org"),
        ("admin:staff", "org"),
        ("privacy:manage", "own"),
    ],
    "gba_admin": [
        ("grievance:read", "all"),
        ("grievance:triage", "all"),
        ("grievance:assign", "all"),
        ("grievance:work", "all"),
        ("grievance:resolve", "all"),
        ("grievance:reject", "all"),
        ("analytics:read", "all"),
        ("audit:read", "all"),
        ("admin:staff", "all"),
        ("privacy:manage", "own"),
    ],
    "auditor": [
        ("grievance:read", "all"),
        ("analytics:read", "all"),
        ("audit:read", "all"),
    ],
}


def ensure_rbac_permissions(session: Session) -> dict[str, int]:
    """Seed normalized RBAC permissions and role mappings idempotently."""
    perm_by_code: dict[str, Permission] = {}
    for code, resource, action, desc in PERMISSIONS:
        perm = session.scalar(select(Permission).where(Permission.code == code))
        if not perm:
            perm = Permission(code=code, resource=resource, action=action, description=desc)
            session.add(perm)
            session.flush()
        perm_by_code[code] = perm

    inserted_mappings = 0
    for role_code, entries in ROLE_MATRIX.items():
        for perm_code, scope in entries:
            perm_id = perm_by_code[perm_code].permission_id
            existing = session.scalar(
                select(RolePermission).where(
                    RolePermission.role_code == role_code,
                    RolePermission.permission_id == perm_id,
                )
            )
            if not existing:
                session.add(
                    RolePermission(role_code=role_code, permission_id=perm_id, scope=scope)
                )
                inserted_mappings += 1

    session.flush()
    return {"permissions": len(perm_by_code), "new_mappings": inserted_mappings}
