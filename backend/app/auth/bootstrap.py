"""Administrative CLI to bootstrap an initial GBA administrator without hardcoded passwords."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime

from sqlalchemy import select

from app.auth.mfa import build_otpauth_uri, encrypt_mfa_secret, generate_totp_secret
from app.auth.passwords import hash_password, validate_password_strength
from app.core.config import get_settings
from app.db.base import create_session_factory
from app.db.models import Jurisdiction, Officer, Organization
from app.db.seed_dev import ensure_governance_seed


def bootstrap_staff_account(
    *,
    name: str,
    email: str,
    password: str,
    employee_code: str,
    org_code: str = "GBA",
    role_code: str = "gba_admin",
    enroll_mfa: bool = True,
) -> dict[str, str]:
    settings = get_settings()
    clean_email = email.strip().lower()
    validate_password_strength(password, email=clean_email)

    session_factory = create_session_factory(settings.database_url)
    with session_factory() as session:
        ensure_governance_seed(
            session,
            seed_demo=settings.seed_demo_data and settings.app_env == "development",
            app_env=settings.app_env,
        )
        org = session.scalar(select(Organization).where(Organization.code == org_code.upper()))
        if org is None:
            raise ValueError(f"Unknown organization code '{org_code}'.")

        jur = session.scalar(select(Jurisdiction).where(Jurisdiction.org_id == org.org_id))
        if session.scalar(select(Officer).where(Officer.email == clean_email)) is not None:
            raise ValueError(f"Officer '{clean_email}' already exists.")

        mfa_uri = ""
        mfa_encrypted: str | None = None
        if enroll_mfa:
            secret = generate_totp_secret()
            mfa_uri = build_otpauth_uri(secret, account_email=clean_email)
            mfa_encrypted = encrypt_mfa_secret(secret, settings)

        now = datetime.now(UTC)
        officer = Officer(
            org_id=org.org_id,
            jurisdiction_id=jur.jurisdiction_id if jur else None,
            role_code=role_code,
            employee_code=employee_code.strip(),
            name=name.strip(),
            email=clean_email,
            password_hash=hash_password(password),
            is_active=True,
            mfa_enabled=enroll_mfa,
            mfa_secret_encrypted=mfa_encrypted,
            mfa_enrolled_at=now if enroll_mfa else None,
            approved_at=now,
            is_demo=False,
        )
        session.add(officer)
        session.commit()

    return {
        "email": clean_email,
        "org_code": org_code.upper(),
        "role_code": role_code,
        "otpauth_uri": mfa_uri,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap CivicPulse Bengaluru staff/admin account")
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--employee-code", default="GBA-BOOT-001")
    parser.add_argument("--org", default="GBA")
    parser.add_argument("--role", default="gba_admin")
    parser.add_argument("--no-mfa", action="store_true")
    args = parser.parse_args()

    result = bootstrap_staff_account(
        name=args.name,
        email=args.email,
        password=args.password,
        employee_code=args.employee_code,
        org_code=args.org,
        role_code=args.role,
        enroll_mfa=not args.no_mfa,
    )
    print(f"Bootstrapped {result['role_code']} {result['email']} in {result['org_code']}")
    if result["otpauth_uri"]:
        print("Configure authenticator app with otpauth URI (shown once).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
