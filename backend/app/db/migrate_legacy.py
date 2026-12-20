"""Idempotent zero-loss migration from legacy SQLite `grievance.db` into normalized schema."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import create_session_factory
from app.db.models import (
    AiEvaluation,
    Attachment,
    AuditEvent,
    Citizen,
    Grievance,
    Notification,
    Officer,
    Organization,
    SlaPolicy,
)
from app.db.rbac_seed import ensure_rbac_permissions
from app.db.retention import ensure_retention_policies
from app.db.rls import apply_rls_context

CATEGORY_NAME_TO_CODE = {
    "Water Supply": "water",
    "Roads & Potholes": "roads",
    "Garbage & Waste": "waste_management",
    "Electricity": "electricity",
    "Street Lights": "street_lights",
    "Public Safety": "public_safety",
    "Public Health": "public_health",
    "Sanitation & Drainage": "sanitation_drainage",
    "Other": "other",
}

BASELINE_ORGS: list[dict[str, object]] = [
    {
        "code": "GBA",
        "org_type": "authority",
        "name_en": "Greater Bengaluru Authority",
        "name_kn": "ಗ್ರೇಟರ್ ಬೆಂಗಳೂರು ಪ್ರಾಧಿಕಾರ",
        "helpline": "1533",
        "portal_url": "https://nammabengaluru.org.in",
    },
    {
        "code": "WEST",
        "org_type": "corporation",
        "name_en": "Bengaluru West City Corporation",
        "name_kn": "ಬೆಂಗಳೂರು ಪಶ್ಚಿಮ ನಗರ ಪಾಲಿಕೆ",
        "helpline": "1533",
        "portal_url": None,
    },
    {
        "code": "NORTH",
        "org_type": "corporation",
        "name_en": "Bengaluru North City Corporation",
        "name_kn": "ಬೆಂಗಳೂರು ಉತ್ತರ ನಗರ ಪಾಲಿಕೆ",
        "helpline": "1533",
        "portal_url": None,
    },
    {
        "code": "SOUTH",
        "org_type": "corporation",
        "name_en": "Bengaluru South City Corporation",
        "name_kn": "ಬೆಂಗಳೂರು ದಕ್ಷಿಣ ನಗರ ಪಾಲಿಕೆ",
        "helpline": "1533",
        "portal_url": None,
    },
    {
        "code": "CENTRAL",
        "org_type": "corporation",
        "name_en": "Bengaluru Central City Corporation",
        "name_kn": "ಬೆಂಗಳೂರು ಕೇಂದ್ರ ನಗರ ಪಾಲಿಕೆ",
        "helpline": "1533",
        "portal_url": None,
    },
    {
        "code": "EAST",
        "org_type": "corporation",
        "name_en": "Bengaluru East City Corporation",
        "name_kn": "ಬೆಂಗಳೂರು ಪೂರ್ವ ನಗರ ಪಾಲಿಕೆ",
        "helpline": "1533",
        "portal_url": None,
    },
    {
        "code": "BWSSB",
        "org_type": "parastatal_agency",
        "name_en": "Bangalore Water Supply and Sewerage Board",
        "name_kn": "ಬೆಂಗಳೂರು ನೀರು ಸರಬರಾಜು ಮತ್ತು ಒಳಚರಂಡಿ ಮಂಡಳಿ",
        "helpline": "1916",
        "portal_url": "https://cms.bwssb.gov.in",
    },
    {
        "code": "BESCOM",
        "org_type": "parastatal_agency",
        "name_en": "Bangalore Electricity Supply Company",
        "name_kn": "ಬೆಂಗಳೂರು ವಿದ್ಯುತ್ ಸರಬರಾಜು ಕಂಪನಿ",
        "helpline": "1912",
        "portal_url": "https://www.bescom.co.in",
    },
    {
        "code": "BDA",
        "org_type": "parastatal_agency",
        "name_en": "Bangalore Development Authority",
        "name_kn": "ಬೆಂಗಳೂರು ಅಭಿವೃದ್ಧಿ ಪ್ರಾಧಿಕಾರ",
        "helpline": None,
        "portal_url": None,
    },
]

LEGACY_DEPT_TO_ORG_CODE = {
    1: "GBA",
    2: "BWSSB",
    3: "CENTRAL",
    4: "CENTRAL",
    5: "BESCOM",
    6: "CENTRAL",
    7: "GBA",
}

DEFAULT_SLA_HOURS = {"Critical": 4, "High": 24, "Medium": 72, "Low": 168}


def _parse_iso(value: str | None) -> datetime:
    if not value:
        return datetime.now(UTC)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def _ensure_baseline_orgs_and_slas(session: Session) -> dict[str, Organization]:
    orgs: dict[str, Organization] = {}
    for item in BASELINE_ORGS:
        code = str(item["code"])
        org = session.scalar(select(Organization).where(Organization.code == code))
        if not org:
            org = Organization(
                code=code,
                org_type=str(item["org_type"]),
                name_en=str(item["name_en"]),
                name_kn=str(item["name_kn"]),
                helpline=str(item["helpline"]) if item["helpline"] else None,
                portal_url=str(item["portal_url"]) if item["portal_url"] else None,
            )
            session.add(org)
            session.flush()
        orgs[code] = org

    gba = orgs["GBA"]
    for corp_code in ("WEST", "NORTH", "SOUTH", "CENTRAL", "EAST"):
        if orgs[corp_code].parent_org_id is None:
            orgs[corp_code].parent_org_id = gba.org_id

    for cat in CATEGORY_NAME_TO_CODE.values():
        for priority, hours in DEFAULT_SLA_HOURS.items():
            existing = session.scalar(
                select(SlaPolicy).where(
                    SlaPolicy.org_id == gba.org_id,
                    SlaPolicy.category_code == cat,
                    SlaPolicy.priority == priority,
                )
            )
            if not existing:
                session.add(
                    SlaPolicy(
                        org_id=gba.org_id,
                        category_code=cat,
                        priority=priority,
                        sla_hours=hours,
                        escalation_l1_hours=max(1, hours // 2),
                        escalation_l2_hours=hours,
                        is_demo_baseline=True,
                    )
                )
    session.flush()
    return orgs


def migrate_legacy_sqlite(legacy_db_path: Path, target_database_url: str) -> dict[str, int]:
    """Copy all legacy SQLite records into target database idempotently."""
    src_conn = sqlite3.connect(legacy_db_path)
    src_conn.row_factory = sqlite3.Row
    session_factory = create_session_factory(target_database_url)

    counts = {
        "citizens": 0,
        "officers": 0,
        "grievances": 0,
        "attachments": 0,
        "notifications": 0,
    }

    try:
        with session_factory() as session:
            apply_rls_context(session, role="system_migration")
            orgs = _ensure_baseline_orgs_and_slas(session)
            ensure_retention_policies(session)
            ensure_rbac_permissions(session)

            citizen_map: dict[int, int] = {}
            for row in src_conn.execute("SELECT * FROM citizens ORDER BY citizen_id"):
                old_id = int(row["citizen_id"])
                existing_citizen = session.scalar(
                    select(Citizen).where(Citizen.legacy_citizen_id == old_id)
                )
                if not existing_citizen:
                    existing_citizen = Citizen(
                        name=row["name"],
                        email=row["email"],
                        phone=row["phone"],
                        password_hash=row["password_hash"],
                        is_demo=str(row["email"]).endswith("@smartgrievance.gov"),
                        legacy_citizen_id=old_id,
                        created_at=_parse_iso(row["created_at"]),
                        updated_at=_parse_iso(row["created_at"]),
                    )
                    session.add(existing_citizen)
                    session.flush()
                    counts["citizens"] += 1
                citizen_map[old_id] = existing_citizen.citizen_id

            officer_map: dict[int, int] = {}
            for row in src_conn.execute("SELECT * FROM officers ORDER BY officer_id"):
                old_oid = int(row["officer_id"])
                existing_officer = session.scalar(
                    select(Officer).where(Officer.legacy_officer_id == old_oid)
                )
                if not existing_officer:
                    org_code = LEGACY_DEPT_TO_ORG_CODE.get(int(row["department_id"]), "GBA")
                    role_code = "gba_admin" if int(row["is_admin"]) == 1 else "dept_officer"
                    existing_officer = Officer(
                        org_id=orgs[org_code].org_id,
                        role_code=role_code,
                        employee_code=f"LEGACY-OFF-{old_oid:04d}",
                        name=row["name"],
                        email=row["email"],
                        password_hash=row["password_hash"],
                        is_demo=str(row["email"]).endswith("@smartgrievance.gov"),
                        legacy_officer_id=old_oid,
                        created_at=_parse_iso(row["created_at"]),
                        updated_at=_parse_iso(row["created_at"]),
                    )
                    session.add(existing_officer)
                    session.flush()
                    counts["officers"] += 1
                officer_map[old_oid] = existing_officer.officer_id

            grievance_map: dict[int, int] = {}
            for row in src_conn.execute("SELECT * FROM grievances ORDER BY grievance_id"):
                old_gid = int(row["grievance_id"])
                existing_grv = session.scalar(
                    select(Grievance).where(Grievance.legacy_grievance_id == old_gid)
                )
                if not existing_grv:
                    org_code = LEGACY_DEPT_TO_ORG_CODE.get(int(row["department_id"]), "GBA")
                    org_obj = orgs[org_code]
                    cat_code = CATEGORY_NAME_TO_CODE.get(
                        row["category"], str(row["category"]).lower().replace(" ", "_")
                    )
                    created_at = _parse_iso(row["created_at"])
                    priority = row["priority"] or "Medium"
                    sla_hours = DEFAULT_SLA_HOURS.get(priority, 72)
                    disposition = (
                        "external_referral_advisory"
                        if org_obj.org_type == "parastatal_agency"
                        else "municipal_action"
                    )
                    existing_grv = Grievance(
                        tracking_code=f"CP-BLR-2026-{old_gid:05d}",
                        citizen_id=citizen_map[int(row["citizen_id"])],
                        org_id=org_obj.org_id,
                        category_code=cat_code,
                        title=row["title"],
                        description=row["description"],
                        location_text=row["location"],
                        priority=priority,
                        priority_reason=row["priority_reason"] or "",
                        status=row["status"] or "Submitted",
                        routing_disposition=disposition,
                        sla_due_at=created_at + timedelta(hours=sla_hours),
                        is_demo=True,
                        legacy_grievance_id=old_gid,
                        created_at=created_at,
                        updated_at=_parse_iso(row["updated_at"]),
                        resolved_at=(
                            _parse_iso(row["updated_at"]) if row["status"] == "Resolved" else None
                        ),
                    )
                    session.add(existing_grv)
                    session.flush()
                    counts["grievances"] += 1

                    session.add(
                        AiEvaluation(
                            grievance_id=existing_grv.grievance_id,
                            org_id=org_obj.org_id,
                            model_version="1.0-legacy",
                            predicted_category=cat_code,
                            confidence=None,
                            needs_review=True,
                            advisory_only=True,
                            evaluated_at=created_at,
                        )
                    )

                    if row["image_path"]:
                        session.add(
                            Attachment(
                                grievance_id=existing_grv.grievance_id,
                                org_id=org_obj.org_id,
                                uploaded_by_type="citizen",
                                uploaded_by_id=citizen_map[int(row["citizen_id"])],
                                stage="submission",
                                storage_path=row["image_path"],
                                mime_type="image/jpeg",
                                byte_size=0,
                                sha256_checksum=hashlib.sha256(
                                    str(row["image_path"]).encode("utf-8")
                                ).hexdigest(),
                                exif_stripped=False,
                            )
                        )
                        counts["attachments"] += 1

                grievance_map[old_gid] = existing_grv.grievance_id

            existing_notifs = len(list(session.scalars(select(Notification))))
            if existing_notifs == 0:
                for row in src_conn.execute("SELECT * FROM notifications ORDER BY notification_id"):
                    old_cid = int(row["citizen_id"])
                    old_gid_val = row["grievance_id"]
                    session.add(
                        Notification(
                            recipient_type="citizen",
                            citizen_id=citizen_map.get(old_cid),
                            grievance_id=(
                                grievance_map.get(int(old_gid_val)) if old_gid_val else None
                            ),
                            channel="in_app",
                            title_en=row["title"],
                            title_kn="",
                            message_en=row["message"],
                            message_kn="",
                            is_read=bool(row["is_read"]),
                            created_at=_parse_iso(row["created_at"]),
                        )
                    )
                    counts["notifications"] += 1

            prev_row = session.scalar(
                select(AuditEvent).order_by(AuditEvent.audit_id.desc()).limit(1)
            )
            prev_hash = prev_row.entry_hash if prev_row else ("0" * 64)
            details = json.dumps(counts, sort_keys=True)
            now = datetime.now(UTC)
            canonical = json.dumps(
                {
                    "event_type": "LEGACY_SQLITE_MIGRATION",
                    "actor_role": "system_migration",
                    "details_json": details,
                    "prev_hash": prev_hash,
                    "created_at": now.isoformat(),
                },
                sort_keys=True,
                separators=(",", ":"),
            )
            session.add(
                AuditEvent(
                    event_type="LEGACY_SQLITE_MIGRATION",
                    actor_type="system",
                    actor_id=None,
                    actor_role="system_migration",
                    org_id=orgs["GBA"].org_id,
                    target_type="database",
                    target_id="grievance.db",
                    details_json=details,
                    prev_hash=prev_hash,
                    entry_hash=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
                    request_id="migration-cli",
                    created_at=now,
                )
            )
            session.commit()
    finally:
        src_conn.close()

    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate legacy SQLite grievance.db to target DB")
    parser.add_argument("--source", type=Path, required=True, help="Path to legacy SQLite DB")
    parser.add_argument("--target", type=str, required=True, help="Target SQLAlchemy DB URL")
    args = parser.parse_args()

    result = migrate_legacy_sqlite(args.source, args.target)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
