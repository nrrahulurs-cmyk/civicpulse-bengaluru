"""Idempotent governance reference seeding and strict non-prod demo-credential hygiene."""

from __future__ import annotations

import os
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password, validate_password_strength
from app.db.migrate_legacy import _ensure_baseline_orgs_and_slas
from app.db.models import Citizen, Jurisdiction, Officer, Organization, UserSession
from app.db.rbac_seed import ensure_rbac_permissions
from app.db.retention import ensure_retention_policies
from app.db.rls import apply_rls_context
from app.jurisdiction.loader import sync_bengaluru_registry

CATEGORY_TO_ORG_CODE = {
    "water": "BWSSB",
    "sanitation_drainage": "BWSSB",
    "roads": "CENTRAL",
    "waste_management": "CENTRAL",
    "electricity": "BESCOM",
    "street_lights": "BESCOM",
    "public_safety": "CENTRAL",
    "public_health": "CENTRAL",
    "other": "GBA",
}

BASELINE_JURISDICTIONS: list[tuple[str, str, str, str, str]] = [
    ("GBA", "GBA_APEX", "authority", "Greater Bengaluru Authority", "ಗ್ರೇಟರ್ ಬೆಂಗಳೂರು ಪ್ರಾಧಿಕಾರ"),
    ("WEST", "CORP_WEST", "corporation", "Bengaluru West City Corporation", "ಬೆಂಗಳೂರು ಪಶ್ಚಿಮ ನಗರ ಪಾಲಿಕೆ"),
    ("NORTH", "CORP_NORTH", "corporation", "Bengaluru North City Corporation", "ಬೆಂಗಳೂರು ಉತ್ತರ ನಗರ ಪಾಲಿಕೆ"),
    ("SOUTH", "CORP_SOUTH", "corporation", "Bengaluru South City Corporation", "ಬೆಂಗಳೂರು ದಕ್ಷಿಣ ನಗರ ಪಾಲಿಕೆ"),
    ("CENTRAL", "CORP_CENTRAL", "corporation", "Bengaluru Central City Corporation", "ಬೆಂಗಳೂರು ಕೇಂದ್ರ ನಗರ ಪಾಲಿಕೆ"),
    ("EAST", "CORP_EAST", "corporation", "Bengaluru East City Corporation", "ಬೆಂಗಳೂರು ಪೂರ್ವ ನಗರ ಪಾಲಿಕೆ"),
]


def ensure_baseline_jurisdictions(
    session: Session,
    orgs: dict[str, Organization],
) -> dict[str, Jurisdiction]:
    """Ensure GBA apex & 5 City Corporation jurisdiction rows exist without fabricating ward counts."""
    jurisdictions: dict[str, Jurisdiction] = {}
    for org_code, jur_code, jur_type, name_en, name_kn in BASELINE_JURISDICTIONS:
        org = orgs.get(org_code)
        if org is None:
            continue
        jur = session.scalar(select(Jurisdiction).where(Jurisdiction.code == jur_code))
        if jur is None:
            jur = Jurisdiction(
                org_id=org.org_id,
                code=jur_code,
                jurisdiction_type=jur_type,
                name_en=name_en,
                name_kn=name_kn,
                official_ward_count=0,
                dataset_version="org-baseline",
            )
            session.add(jur)
            session.flush()
        jurisdictions[jur_code] = jur
    return jurisdictions


def purge_demo_credentials(session: Session) -> dict[str, int]:
    """Deactivate any demo accounts and revoke their sessions in non-dev environments."""
    now = datetime.now(UTC)
    deactivated_officers = 0
    deactivated_citizens = 0

    for off in session.scalars(select(Officer).where(Officer.is_demo.is_(True))).all():
        if off.is_active:
            off.is_active = False
            deactivated_officers += 1
        for sess in session.scalars(
            select(UserSession).where(
                UserSession.subject_type == "officer",
                UserSession.subject_id == off.officer_id,
                UserSession.revoked_at.is_(None),
            )
        ).all():
            sess.revoked_at = now

    for cit in session.scalars(select(Citizen).where(Citizen.is_demo.is_(True))).all():
        if cit.is_active:
            cit.is_active = False
            deactivated_citizens += 1
        for sess in session.scalars(
            select(UserSession).where(
                UserSession.subject_type == "citizen",
                UserSession.subject_id == cit.citizen_id,
                UserSession.revoked_at.is_(None),
            )
        ).all():
            sess.revoked_at = now

    session.flush()
    return {
        "deactivated_officers": deactivated_officers,
        "deactivated_citizens": deactivated_citizens,
    }


def _maybe_seed_dev_bootstrap_from_env(
    session: Session,
    orgs: dict[str, Organization],
    jurisdictions: dict[str, Jurisdiction],
) -> None:
    """Create initial dev operator ONLY when explicitly provided via DEV_BOOTSTRAP_PASSWORD env."""
    admin_email = (os.getenv("DEV_BOOTSTRAP_ADMIN_EMAIL") or "").strip().lower()
    admin_password = os.getenv("DEV_BOOTSTRAP_ADMIN_PASSWORD") or ""
    if not admin_email or not admin_password:
        return

    validate_password_strength(admin_password, email=admin_email)
    existing = session.scalar(select(Officer).where(Officer.email == admin_email))
    if existing is not None:
        return

    gba_org = orgs["GBA"]
    gba_jur = jurisdictions.get("GBA_APEX")
    session.add(
        Officer(
            org_id=gba_org.org_id,
            jurisdiction_id=gba_jur.jurisdiction_id if gba_jur else None,
            role_code="gba_admin",
            employee_code="DEV-BOOT-0001",
            name="Dev GBA Administrator",
            email=admin_email,
            password_hash=hash_password(admin_password),
            is_active=True,
            is_demo=True,
        )
    )
    session.flush()


def ensure_governance_seed(
    session: Session,
    *,
    seed_demo: bool = False,
    app_env: str = "development",
) -> None:
    """Seed reference organizations, jurisdictions, RBAC permissions, and retention schedules."""
    if seed_demo and app_env in ("production", "staging"):
        raise RuntimeError(
            "Demo credential seeding is strictly forbidden when APP_ENV is staging or production."
        )

    apply_rls_context(session, role="system_migration")
    orgs = _ensure_baseline_orgs_and_slas(session)
    jurisdictions = ensure_baseline_jurisdictions(session, orgs)
    sync_bengaluru_registry(session)
    ensure_retention_policies(session)
    ensure_rbac_permissions(session)

    if app_env in ("production", "staging") or not seed_demo:
        purge_demo_credentials(session)
        session.flush()
        return

    _maybe_seed_dev_bootstrap_from_env(session, orgs, jurisdictions)
    session.flush()
