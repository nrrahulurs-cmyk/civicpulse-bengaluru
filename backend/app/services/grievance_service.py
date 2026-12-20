"""Transport-agnostic grievance domain service shared by the web portals and Telegram."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ai.classification_agent import CATEGORY_NAMES
from ai.priority_agent import calculate_priority
from app.auth.audit import record_audit_event
from app.db.migrate_legacy import CATEGORY_NAME_TO_CODE, DEFAULT_SLA_HOURS
from app.db.models import (
    AiEvaluation,
    Appeal,
    Assignment,
    Attachment,
    Citizen,
    Grievance,
    Jurisdiction,
    Notification,
    Officer,
    Organization,
    SlaPolicy,
    Ward,
    WorkOrder,
)
from app.db.rls import apply_rls_context
from app.db.seed_dev import CATEGORY_TO_ORG_CODE
from app.jurisdiction.routing import TRIAGE, choose_route
from app.media.validator import infer_media_kind
from app.services.grievance_workflow import (
    TRANSITIONS,
    GrievanceServiceError,
    can_reopen,
    check_reopen,
    check_transition,
    clean_reopen_reason,
    record_status,
    reopen_until,
    status_label,
)
from app.services.incident_matching import related_incident

_LOWER_CATEGORY_NAME_TO_CODE = {k.lower(): v for k, v in CATEGORY_NAME_TO_CODE.items()}
_PARASTATAL_ORG_CODES = {"BWSSB", "BESCOM", "BDA", "BTP", "KSPCB"}


def resolve_category(clean_category: str) -> tuple[str, str]:
    if clean_category in CATEGORY_NAMES:
        return clean_category, CATEGORY_NAMES[clean_category]
    lowered = clean_category.lower()
    if lowered in CATEGORY_NAMES:
        return lowered, CATEGORY_NAMES[lowered]
    if clean_category in CATEGORY_NAME_TO_CODE:
        return CATEGORY_NAME_TO_CODE[clean_category], clean_category
    if lowered in _LOWER_CATEGORY_NAME_TO_CODE:
        code = _LOWER_CATEGORY_NAME_TO_CODE[lowered]
        return code, CATEGORY_NAMES.get(code, clean_category)
    fallback_code = lowered.replace(" ", "_")[:48]
    return fallback_code, clean_category.replace("_", " ").title()


def category_display(category_code: str) -> str:
    return CATEGORY_NAMES.get(category_code, category_code.replace("_", " ").title())


def _ring_contains_point(ring: list[tuple[float, float]], *, lon: float, lat: float) -> bool:
    inside = False
    n = len(ring)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        intersects = ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-18) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def _split_top_level(clause: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    start = -1
    for idx, ch in enumerate(clause):
        if ch == "(":
            if depth == 0:
                start = idx + 1
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0 and start >= 0:
                parts.append(clause[start:idx])
                start = -1
    return parts


def _ewkt_contains_point(ewkt: str, *, latitude: float, longitude: float) -> bool:
    body = ewkt.split(";", 1)[-1].strip()
    upper = body.upper()
    if upper.startswith("MULTIPOLYGON"):
        inner = body[body.find("(") + 1 : body.rfind(")")]
        poly_strs = _split_top_level(inner)
    elif upper.startswith("POLYGON"):
        poly_strs = [body[body.find("(") + 1 : body.rfind(")")]]
    else:
        return False

    for poly_str in poly_strs:
        ring_strs = _split_top_level(poly_str)
        if not ring_strs:
            continue
        rings: list[list[tuple[float, float]]] = []
        for ring_str in ring_strs:
            pts: list[tuple[float, float]] = []
            for pair in ring_str.split(","):
                coords = pair.strip().split()
                if len(coords) >= 2:
                    pts.append((float(coords[0]), float(coords[1])))
            rings.append(pts)
        if _ring_contains_point(rings[0], lon=longitude, lat=latitude):
            in_hole = any(
                _ring_contains_point(hole, lon=longitude, lat=latitude) for hole in rings[1:]
            )
            if not in_hole:
                return True
    return False


def resolve_ward_for_coordinates(
    db: Session,
    *,
    latitude: float,
    longitude: float,
    require_unique: bool = False,
) -> Ward | None:
    """Resolve a Bengaluru ward for a pin, rejecting ambiguity for strict intake."""
    if db.get_bind().dialect.name == "postgresql":
        matches = db.execute(
            text(
                "WITH input AS (SELECT ST_SetSRID(ST_MakePoint(:lon, :lat), 4326) AS pin), "
                "candidates AS MATERIALIZED ("
                " SELECT ward_id, pin, (CASE WHEN ST_IsValid(geom) THEN geom "
                " ELSE ST_CollectionExtract(ST_MakeValid(geom), 3) END) AS polygon "
                " FROM wards CROSS JOIN input WHERE geom && pin"
                ") SELECT ward_id, ST_Contains(polygon, pin) AS interior "
                "FROM candidates WHERE ST_Covers(polygon, pin) "
                "ORDER BY interior DESC, ward_id LIMIT 2"
            ),
            {"lat": latitude, "lon": longitude},
        ).all()
        if not matches or not matches[0].interior or (require_unique and len(matches) != 1):
            return None
        return db.get(Ward, matches[0].ward_id)

    candidates = db.scalars(
        select(Ward).where(
            Ward.bbox_min_lat <= latitude,
            Ward.bbox_max_lat >= latitude,
            Ward.bbox_min_lon <= longitude,
            Ward.bbox_max_lon >= longitude,
        )
    ).all()
    if require_unique:
        ward_matches = [
            ward for ward in candidates
            if ward.geom and _ewkt_contains_point(
                str(ward.geom), latitude=latitude, longitude=longitude
            )
        ]
        return ward_matches[0] if len(ward_matches) == 1 else None
    for ward in candidates:
        if ward.geom and _ewkt_contains_point(
            str(ward.geom), latitude=latitude, longitude=longitude
        ):
            return ward
    return candidates[0] if len(candidates) == 1 else None


def resolve_ward_by_text(db: Session, *, location_text: str) -> Ward | None:
    """Match a Bengaluru ward from EN/KN locality or ward name text without fabricating data."""
    clean = re.sub(r"\s+", " ", (location_text or "").strip())
    if len(clean) < 3:
        return None
    lowered = clean.lower()

    wards = db.scalars(select(Ward)).all()
    matches: dict[int, tuple[Ward, int]] = {}
    for ward in wards:
        for name in (ward.name_en, ward.name_kn):
            normalized = (name or "").strip().casefold()
            if len(normalized) >= 3 and re.search(rf"(?<!\w){re.escape(normalized)}(?!\w)", lowered.casefold()):
                previous = matches.get(ward.ward_id)
                if previous is None or len(normalized) > previous[1]:
                    matches[ward.ward_id] = (ward, len(normalized))
    if not matches:
        return None
    longest = max(length for _, length in matches.values())
    best = [ward for ward, length in matches.values() if length == longest]
    return best[0] if len(best) == 1 else None


def compute_intake_dedup_hash(
    *,
    citizen_id: int,
    category_code: str,
    location_text: str,
    ward_id: int | None,
    description: str,
) -> str:
    """Deterministic SHA-256 fingerprint preventing duplicate open grievance registrations."""
    norm_desc = " ".join(re.findall(r"[\w\u0c80-\u0cff]+", description.lower()))[:300]
    norm_loc = (
        f"ward:{ward_id}"
        if ward_id is not None
        else " ".join(re.findall(r"[\w\u0c80-\u0cff]+", location_text.lower()))
    )
    payload = f"{citizen_id}|{category_code.lower()}|{norm_loc}|{norm_desc}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def resolve_organization(
    db: Session,
    category_code: str,
    *,
    requested_org_code: str | None = None,
    ward_org_id: int | None = None,
) -> Organization:
    if requested_org_code:
        explicit = db.scalar(
            select(Organization).where(Organization.code == requested_org_code.strip().upper())
        )
        if explicit is None:
            raise GrievanceServiceError(
                400, f"Unknown organization code '{requested_org_code}'."
            )
        return explicit

    mapped_code = CATEGORY_TO_ORG_CODE.get(category_code, "GBA")
    if ward_org_id is not None and mapped_code not in _PARASTATAL_ORG_CODES:
        ward_org = db.get(Organization, ward_org_id)
        if ward_org is not None:
            return ward_org

    org = db.scalar(select(Organization).where(Organization.code == mapped_code))
    if org is None:
        org = db.scalar(select(Organization).where(Organization.code == "GBA"))
    if org is None:
        raise GrievanceServiceError(500, "Baseline organization records are not initialized.")
    return org


def resolve_sla_policy(
    db: Session,
    org_id: int,
    category_code: str,
    priority: str,
) -> tuple[int | None, int]:
    policy = db.scalar(
        select(SlaPolicy).where(
            SlaPolicy.org_id == org_id,
            SlaPolicy.category_code == category_code,
            SlaPolicy.priority == priority,
        )
    )
    if policy is None:
        gba_id = db.scalar(select(Organization.org_id).where(Organization.code == "GBA"))
        if gba_id is not None:
            policy = db.scalar(
                select(SlaPolicy).where(
                    SlaPolicy.org_id == gba_id,
                    SlaPolicy.category_code == category_code,
                    SlaPolicy.priority == priority,
                )
            )
    if policy is not None:
        return policy.sla_policy_id, policy.sla_hours
    return None, DEFAULT_SLA_HOURS.get(priority, 72)


def attachment_map(db: Session, grievance_ids: list[int]) -> dict[int, str]:
    if not grievance_ids:
        return {}
    rows = db.scalars(
        select(Attachment)
        .where(Attachment.grievance_id.in_(grievance_ids), Attachment.stage == "submission")
        .order_by(Attachment.attachment_id.asc())
    ).all()
    mapping: dict[int, str] = {}
    for row in rows:
        if row.media_kind == "image" and row.grievance_id not in mapping:
            mapping[row.grievance_id] = row.storage_path
    return mapping


def attachments_detail_map(
    db: Session, grievance_ids: list[int]
) -> dict[int, list[dict[str, Any]]]:
    if not grievance_ids:
        return {}
    rows = db.scalars(
        select(Attachment)
        .where(Attachment.grievance_id.in_(grievance_ids))
        .order_by(Attachment.attachment_id.asc())
    ).all()
    grouped: dict[int, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(row.grievance_id, []).append(
            {
                "attachment_id": row.attachment_id,
                "media_kind": row.media_kind or infer_media_kind(mime_type=row.mime_type),
                "original_filename": row.original_filename,
                "storage_path": row.storage_path,
                "media_url": f"/uploads/{row.storage_path}",
                "thumbnail_url": f"/uploads/{row.storage_path}?thumbnail=true" if row.media_kind == "image" else None,
                "mime_type": row.mime_type,
                "byte_size": row.byte_size,
                "sha256_checksum": row.sha256_checksum,
                "exif_stripped": row.exif_stripped,
                "transcript_text": row.transcript_text,
                "transcript_lang": row.transcript_lang,
                "transcript_engine": row.transcript_engine,
                "duration_seconds": row.duration_seconds,
                "stage": row.stage,
                "created_at": row.created_at.isoformat(),
            }
        )
    return grouped


def review_needed_ids(db: Session, grievance_ids: list[int]) -> set[int]:
    """Complaints whose AI type was unsure and no officer has confirmed or changed it yet."""
    if not grievance_ids:
        return set()
    return set(db.scalars(select(AiEvaluation.grievance_id).where(
        AiEvaluation.grievance_id.in_(grievance_ids),
        AiEvaluation.needs_review.is_(True),
        AiEvaluation.overridden_by_officer_id.is_(None),
    )))


def ward_detail_map(db: Session, ward_ids: list[int | None]) -> dict[int, Ward]:
    clean_ids = [int(wid) for wid in ward_ids if wid is not None]
    if not clean_ids:
        return {}
    rows = db.scalars(select(Ward).where(Ward.ward_id.in_(set(clean_ids)))).all()
    return {w.ward_id: w for w in rows}


def serialize_grievance(
    grv: Grievance,
    *,
    image_path: str | None,
    citizen_name: str | None = None,
    attachments: list[dict[str, Any]] | None = None,
    ward: Ward | None = None,
    needs_review: bool = False,
    related_incident_id: int | None = None,
) -> dict[str, Any]:
    human_category = category_display(grv.category_code)
    att_list = list(attachments or [])
    effective_image = image_path or next(
        (str(a["storage_path"]) for a in att_list if a.get("media_kind") == "image"),
        None,
    )
    counts = {"image": 0, "audio": 0, "video": 0, "document": 0}
    transcripts: list[dict[str, Any]] = []
    for a in att_list:
        k = str(a.get("media_kind") or "document")
        counts[k if k in counts else "document"] += 1
        if a.get("transcript_text"):
            transcripts.append(
                {
                    "attachment_id": a.get("attachment_id"),
                    "text": a.get("transcript_text"),
                    "language": a.get("transcript_lang") or "en",
                    "engine": a.get("transcript_engine") or "whisper",
                    "duration_seconds": a.get("duration_seconds"),
                }
            )
    payload: dict[str, Any] = {
        "grievance_id": grv.grievance_id,
        "tracking_code": grv.tracking_code,
        "citizen_id": grv.citizen_id,
        "department_id": grv.org_id,
        "jurisdiction_id": grv.jurisdiction_id,
        "ward_id": grv.ward_id,
        "ward_name_en": ward.name_en if ward else None,
        "ward_name_kn": ward.name_kn if ward else None,
        "ward_number": ward.ward_number if ward else None,
        "geographic_jurisdiction_id": ward.jurisdiction_id if ward else None,
        "city_corporation_id": ward.org_id if ward else None,
        "title": grv.title,
        "category": human_category,
        "category_code": grv.category_code,
        "ai_category": human_category,
        "location": grv.location_text,
        "latitude": grv.latitude,
        "longitude": grv.longitude,
        "description": grv.description,
        "priority": grv.priority,
        "priority_reason": grv.priority_reason,
        "status": grv.status,
        "source_channel": grv.source_channel,
        "routing_disposition": grv.routing_disposition,
        "can_reopen": can_reopen(grv),
        "help_requested": grv.help_requested_at is not None,
        "ai_needs_review": needs_review,
        "reopen_until": until.isoformat() if (until := reopen_until(grv)) else None,
        "sla_due_at": grv.sla_due_at.isoformat() if grv.sla_due_at else None,
        "escalation_level": int(grv.escalation_level or 0),
        "escalated_at": grv.escalated_at.isoformat() if grv.escalated_at else None,
        "satisfaction_rating": grv.satisfaction_rating,
        "satisfaction_comment": grv.satisfaction_comment,
        "satisfaction_submitted_at": (
            grv.satisfaction_submitted_at.isoformat() if grv.satisfaction_submitted_at else None
        ),
        "image_path": effective_image,
        "attachments": att_list,
        "voice_transcripts": transcripts,
        "evidence_summary": counts,
        "created_at": grv.created_at.isoformat(),
        "updated_at": grv.updated_at.isoformat(),
    }
    if citizen_name is not None:
        if grv.source_channel == "telegram":
            payload.pop("citizen_id")
            citizen_name = "Telegram citizen"
        payload["citizen_name"] = citizen_name
        payload["related_incident_id"] = related_incident_id
    return payload


def _save_submission_attachments(
    db: Session,
    grievance: Grievance,
    attachments_meta: Sequence[tuple[str, str, int, str] | dict[str, Any]] | None,
    *,
    created_at: datetime,
    deduplicate: bool = False,
) -> str | None:
    primary_image_path: str | None = None
    known_digests = set(db.scalars(
        select(Attachment.sha256_checksum).where(
            Attachment.grievance_id == grievance.grievance_id,
            Attachment.stage == "submission",
        )
    )) if deduplicate else set()
    for item in attachments_meta or []:
        if isinstance(item, dict):
            storage_path = str(item["storage_path"])
            mime_type = str(item["mime_type"])
            byte_size = int(item["byte_size"])
            sha256_hex = str(item["sha256_checksum"])
            media_kind = str(
                item.get("media_kind") or infer_media_kind(mime_type=mime_type, filename=storage_path)
            )
            exif_stripped = bool(item.get("exif_stripped", media_kind == "image"))
            orig_name = item.get("original_filename")
            transcript_text = item.get("transcript_text")
            transcript_lang = item.get("transcript_lang")
            transcript_engine = (str(item["transcript_engine"])[:64] if item.get("transcript_engine") else None)
            duration_sec = item.get("duration_seconds")
        else:
            storage_path, mime_type, byte_size, sha256_hex = item
            media_kind = infer_media_kind(mime_type=mime_type, filename=storage_path)
            exif_stripped = media_kind == "image"
            orig_name = None
            transcript_text = None
            transcript_lang = None
            transcript_engine = None
            duration_sec = None

        if deduplicate:
            if sha256_hex in known_digests:
                continue
            known_digests.add(sha256_hex)

        if primary_image_path is None and media_kind == "image":
            primary_image_path = storage_path

        db.add(
            Attachment(
                grievance_id=grievance.grievance_id,
                org_id=grievance.org_id,
                uploaded_by_type="citizen",
                uploaded_by_id=grievance.citizen_id,
                stage="submission",
                media_kind=media_kind,
                original_filename=orig_name,
                storage_path=storage_path,
                mime_type=mime_type,
                byte_size=byte_size,
                sha256_checksum=sha256_hex,
                exif_stripped=exif_stripped,
                transcript_text=transcript_text,
                transcript_lang=transcript_lang,
                transcript_engine=transcript_engine,
                duration_seconds=duration_sec,
                created_at=created_at,
            )
        )
    db.flush()
    return primary_image_path


def _existing_result(
    db: Session, existing: Grievance, org: Organization, resolved_ward: Ward | None
) -> dict[str, Any]:
    """The answer for a submission that matches a complaint already filed."""
    ex_org = db.get(Organization, existing.org_id) or org
    ex_ward = db.get(Ward, existing.ward_id) if existing.ward_id else resolved_ward
    ex_att = attachment_map(db, [existing.grievance_id])
    ex_att_list = attachments_detail_map(db, [existing.grievance_id]).get(
        existing.grievance_id, []
    )
    return {
        "duplicate_prevented": True,
        "message": "Duplicate open grievance already exists; returning existing reference.",
        "grievance_id": existing.grievance_id,
        "tracking_code": existing.tracking_code,
        "priority": existing.priority,
        "priority_reason": existing.priority_reason,
        "category": category_display(existing.category_code),
        "category_code": existing.category_code,
        "ai_category": category_display(existing.category_code),
        "status": existing.status,
        "source_channel": existing.source_channel,
        "routing_disposition": existing.routing_disposition,
        "organization_code": ex_org.code,
        "organization_name_en": ex_org.name_en,
        "organization_name_kn": ex_org.name_kn,
        "helpline": ex_org.helpline,
        "ward_id": existing.ward_id,
        "ward_name_en": ex_ward.name_en if ex_ward else None,
        "ward_name_kn": ex_ward.name_kn if ex_ward else None,
        "sla_due_at": existing.sla_due_at.isoformat() if existing.sla_due_at else None,
        "image_path": ex_att.get(existing.grievance_id),
        "attachments": ex_att_list,
    }


def create_grievance_record(
    db: Session,
    *,
    citizen: Citizen,
    title: str,
    category: str,
    location: str,
    description: str,
    org_code: str | None = None,
    ward_id: int | None = None,
    language: str = "en",
    latitude: float | None = None,
    longitude: float | None = None,
    attachments_meta: Sequence[tuple[str, str, int, str] | dict[str, Any]] | None = None,
    ai_metadata: dict[str, Any] | None = None,
    source_channel: str = "web",
    deduplicate_open: bool = False,
    intake_key: str | None = None,
    enforce_authorized_routing: bool = False,
    location_requires_review: bool = False,
    category_requires_review: bool = False,
) -> dict[str, Any]:
    """Create a real CivicPulse grievance with routing, SLA, attachments, AI eval, notification, and audit.

    `intake_key` names one confirmed submission. The same key always returns the first complaint.
    """
    clean_title = title.strip()
    clean_category = category.strip()
    clean_location = location.strip()
    clean_description = description.strip()

    if not clean_title or not clean_category or not clean_location or not clean_description:
        raise GrievanceServiceError(
            400, "Title, category, location, and description are required."
        )
    if not citizen.is_active or citizen.is_erased:
        raise GrievanceServiceError(404, "Citizen account not found.")

    resolved_ward: Ward | None = None
    if location_requires_review:
        ward_id = None
    elif enforce_authorized_routing and latitude is not None and longitude is not None:
        located = resolve_ward_for_coordinates(db, latitude=latitude, longitude=longitude, require_unique=True)
        resolved_ward = located if located and ward_id in (None, located.ward_id) else None
        ward_id = resolved_ward.ward_id if resolved_ward else None
    elif ward_id is not None:
        resolved_ward = db.get(Ward, ward_id)
        if resolved_ward is None:
            if not enforce_authorized_routing:
                raise GrievanceServiceError(400, "Specified ward does not exist.")
            ward_id = None
    elif latitude is not None and longitude is not None:
        resolved_ward = resolve_ward_for_coordinates(
            db, latitude=latitude, longitude=longitude, require_unique=enforce_authorized_routing,
        )
    else:
        resolved_ward = resolve_ward_by_text(db, location_text=clean_location)

    category_code, human_category = resolve_category(clean_category)
    org = resolve_organization(
        db,
        category_code,
        requested_org_code=None if enforce_authorized_routing or location_requires_review else org_code,
        ward_org_id=resolved_ward.org_id if resolved_ward is not None else None,
    )

    jur = db.scalar(select(Jurisdiction).where(Jurisdiction.org_id == org.org_id))
    resolved_jur_id = jur.jurisdiction_id if jur else None
    if ward_id is not None and resolved_ward is not None:
        if resolved_ward.org_id != org.org_id and org.org_type == "corporation":
            raise GrievanceServiceError(
                400, "Specified ward does not belong to target organization."
            )
        if resolved_ward.org_id == org.org_id:
            resolved_jur_id = resolved_ward.jurisdiction_id
    elif resolved_ward is not None:
        ward_id = resolved_ward.ward_id
        if resolved_ward.org_id == org.org_id:
            resolved_jur_id = resolved_ward.jurisdiction_id

    route = None
    if enforce_authorized_routing or location_requires_review or category_requires_review:
        route = choose_route(
            db, ward=resolved_ward, category=category_code, description=clean_description,
            category_requires_review=category_requires_review,
        )
        org, resolved_jur_id = route.organization, route.jurisdiction_id

    if intake_key:
        already = db.scalar(select(Grievance).where(Grievance.intake_key == intake_key))
        if already is not None:
            if already.citizen_id != citizen.citizen_id:
                raise GrievanceServiceError(409, "This submission key belongs to another citizen.")
            return _existing_result(db, already, org, resolved_ward)

    dedup_hash = compute_intake_dedup_hash(
        citizen_id=citizen.citizen_id,
        category_code=category_code,
        location_text=clean_location,
        ward_id=ward_id,
        description=clean_description,
    )
    if deduplicate_open:
        existing = db.scalar(
            select(Grievance)
            .where(
                Grievance.citizen_id == citizen.citizen_id,
                Grievance.intake_dedup_hash == dedup_hash,
                Grievance.status.notin_(("Resolved", "Rejected")),
            )
            .order_by(Grievance.grievance_id.desc())
        )
        if existing is not None:
            if (
                source_channel in ("whatsapp", "telegram")
                and existing.latitude is None and existing.longitude is None
                and latitude is not None and longitude is not None
            ):
                existing.latitude = latitude
                existing.longitude = longitude
            if attachments_meta:
                apply_rls_context(db, role="system_migration")
                _save_submission_attachments(
                    db, existing, attachments_meta, created_at=datetime.now(UTC), deduplicate=True
                )
            return _existing_result(db, existing, org, resolved_ward)

    ai_metadata = ai_metadata or {}
    if source_channel == "telegram" and ward_id is not None and db.get_bind().dialect.name == "postgresql":
        # Earlier confirmations in this incident scope commit before the new incident lookup.
        db.execute(text("SELECT pg_advisory_xact_lock(:namespace, hashtext(:scope))"), {
            "namespace": 447080005, "scope": f"{org.org_id}:{ward_id}:{category_code}",
        })
    priority_result = calculate_priority(clean_title, clean_description, human_category)
    priority_str = str(priority_result["priority"])
    priority_reason = str(priority_result["reason"])
    sla_policy_id, sla_hours = resolve_sla_policy(db, org.org_id, category_code, priority_str)

    if route is not None:
        verified_sla = db.get(SlaPolicy, sla_policy_id) if sla_policy_id is not None else None
        if route.unassigned or not verified_sla or verified_sla.is_demo_baseline or verified_sla.org_id != org.org_id:
            sla_policy_id, sla_hours = None, 0
    now = datetime.now(UTC)
    disposition = (
        "external_referral_advisory"
        if org.org_type == "parastatal_agency"
        else "municipal_action"
    )
    if route is not None:
        disposition = TRIAGE if route.unassigned else "municipal_action"
    location_geom = (
        f"SRID=4326;POINT({float(longitude)} {float(latitude)})"
        if latitude is not None and longitude is not None
        else None
    )

    apply_rls_context(db, role="citizen", user_id=citizen.citizen_id)
    grv = Grievance(
        tracking_code=f"CP-BLR-TMP-{uuid4().hex[:12].upper()}",
        citizen_id=citizen.citizen_id,
        org_id=org.org_id,
        jurisdiction_id=resolved_jur_id,
        ward_id=ward_id,
        sla_policy_id=sla_policy_id,
        category_code=category_code,
        title=clean_title,
        description=clean_description,
        language=language if language in ("en", "kn") else "en",
        location_text=clean_location,
        latitude=latitude,
        longitude=longitude,
        location_geom=location_geom,
        embedding=ai_metadata.get("embedding") if source_channel == "telegram" else None,
        priority=priority_str,
        priority_reason=priority_reason,
        status="Submitted",
        routing_disposition=disposition,
        source_channel=source_channel,
        intake_dedup_hash=dedup_hash,
        intake_key=intake_key,
        sla_due_at=now + timedelta(hours=sla_hours) if sla_hours else None,
        is_demo=citizen.is_demo,
        created_at=now,
        updated_at=now,
    )
    try:
        with db.begin_nested():
            db.add(grv)
            db.flush()
    except IntegrityError:
        # Another worker saved the same confirmation a moment ago.
        raced = db.scalar(select(Grievance).where(Grievance.intake_key == intake_key)) if intake_key else None
        if raced is None or raced.citizen_id != citizen.citizen_id:
            raise
        return _existing_result(db, raced, org, resolved_ward)

    candidate_code = f"CP-BLR-{now.year}-{grv.grievance_id:05d}"
    collision = db.scalar(
        select(Grievance.grievance_id).where(Grievance.tracking_code == candidate_code)
    )
    grv.tracking_code = (
        f"{candidate_code}-{uuid4().hex[:4].upper()}" if collision else candidate_code
    )

    apply_rls_context(db, role="system_migration")
    if route is not None and route.officer is not None:
        db.add(Assignment(grievance_id=grv.grievance_id, org_id=org.org_id,
                          assigned_officer_id=route.officer.officer_id, assignment_role=route.officer.role_code))
    primary_image_path = _save_submission_attachments(
        db, grv, attachments_meta, created_at=now
    )

    ai_conf = ai_metadata.get("confidence")
    ai_model_ver = str(ai_metadata.get("model_version") or "1.0")[:32]
    advisory = dict(ai_metadata.get("explanation_terms") or {})
    if source_channel == "telegram":
        embedding_model = str(ai_metadata.get("embedding_model") or "")
        if grv.embedding:
            advisory["embedding_model"] = embedding_model
        incident = related_incident(db, grv, embedding_model)
        if incident is not None:
            root, similarity, distance, method = incident
            grv.duplicate_of_grievance_id = root
            advisory["related_incident"] = {
                "id": root, "similarity": similarity, "distance_metres": distance, "method": method,
            }
    db.add(
        AiEvaluation(
            grievance_id=grv.grievance_id,
            org_id=org.org_id,
            model_version=ai_model_ver,
            predicted_category=category_code,
            confidence=float(ai_conf) if ai_conf is not None else None,
            needs_review=True if ai_conf is None or float(ai_conf) < 0.60 else False,
            advisory_only=True,
            explanation_terms_json=json.dumps(advisory if advisory else [], ensure_ascii=False),
            evaluated_at=now,
        )
    )

    record_status(
        db, grv, from_status=None, actor_type="citizen", actor_id=citizen.citizen_id, at=now
    )
    db.add(
        Notification(
            recipient_type="citizen",
            citizen_id=citizen.citizen_id,
            grievance_id=grv.grievance_id,
            channel=source_channel if source_channel in ("whatsapp", "telegram") else "in_app",
            title_en=f"Grievance {grv.tracking_code} Submitted",
            title_kn=f"ದೂರು {grv.tracking_code} ದಾಖಲಾಗಿದೆ",
            message_en=(
                f"Your grievance '{clean_title}' under {human_category} has been received "
                f"with {priority_str} priority."
            ),
            message_kn=(
                f"{human_category} ವಿಭಾಗದ '{clean_title}' ದೂರು {priority_str} ಆದ್ಯತೆಯೊಂದಿಗೆ ದಾಖಲಾಗಿದೆ."
            ),
            is_read=False,
            created_at=now,
        )
    )

    record_audit_event(
        db,
        event_type="GRIEVANCE_SUBMITTED",
        actor_type="citizen",
        actor_id=citizen.citizen_id,
        actor_role="citizen",
        org_id=org.org_id,
        target_type="grievance",
        target_id=str(grv.grievance_id),
        details={
            "tracking_code": grv.tracking_code,
            "category_code": category_code,
            "source_channel": source_channel,
            **({"routing": {"suggested_org": route.suggested_code, "reason": route.reason,
                            "department": route.department,
                            "ward_dataset": resolved_ward.dataset_version if resolved_ward else None}}
               if route is not None else {}),
        },
    )
    db.flush()

    att_details = attachments_detail_map(db, [grv.grievance_id]).get(grv.grievance_id, [])

    return {
        "duplicate_prevented": False,
        "message": "Grievance submitted successfully.",
        "grievance_id": grv.grievance_id,
        "tracking_code": grv.tracking_code,
        "priority": grv.priority,
        "priority_reason": grv.priority_reason,
        "category": human_category,
        "category_code": category_code,
        "ai_category": human_category,
        "status": grv.status,
        "source_channel": grv.source_channel,
        "routing_disposition": grv.routing_disposition,
        "organization_code": org.code,
        "organization_name_en": org.name_en,
        "organization_name_kn": org.name_kn,
        "helpline": org.helpline,
        "ward_id": grv.ward_id,
        "ward_name_en": resolved_ward.name_en if resolved_ward else None,
        "ward_name_kn": resolved_ward.name_kn if resolved_ward else None,
        "sla_due_at": grv.sla_due_at.isoformat() if grv.sla_due_at else None,
        "image_path": primary_image_path,
        "attachments": att_details,
    }


def list_citizen_grievances_records(db: Session, *, citizen_id: int) -> list[dict[str, Any]]:
    apply_rls_context(db, role="citizen", user_id=citizen_id)
    rows = list(
        db.scalars(
            select(Grievance)
            .where(Grievance.citizen_id == citizen_id)
            .order_by(Grievance.grievance_id.desc())
        ).all()
    )
    gids = [r.grievance_id for r in rows]
    attachments = attachment_map(db, gids)
    details = attachments_detail_map(db, gids)
    wards = ward_detail_map(db, [r.ward_id for r in rows])
    return [
        serialize_grievance(
            row,
            image_path=attachments.get(row.grievance_id),
            attachments=details.get(row.grievance_id),
            ward=wards.get(row.ward_id) if row.ward_id else None,
        )
        for row in rows
    ]


def reopen_grievance_by_citizen(
    db: Session,
    *,
    citizen: Citizen,
    grievance: Grievance,
    reason: str,
    channel: str = "web",
) -> dict[str, Any]:
    if grievance.citizen_id != citizen.citizen_id:
        raise GrievanceServiceError(403, "Citizens can reopen only their own grievances.")
    # Lock first, so that two taps or two channels cannot reopen the same complaint twice.
    db.refresh(grievance, with_for_update=True)
    check_reopen(grievance)
    clean_reason = clean_reopen_reason(reason)

    now = datetime.now(UTC)
    prev_status = grievance.status
    apply_rls_context(db, role="citizen", user_id=citizen.citizen_id)
    appeal = Appeal(
        grievance_id=grievance.grievance_id,
        org_id=grievance.org_id,
        citizen_id=citizen.citizen_id,
        appeal_type="reopen",
        reason=clean_reason,
        status="open",
        created_at=now,
    )
    db.add(appeal)
    grievance.status = "Reopened"
    grievance.resolution_summary_en = None
    grievance.resolution_summary_kn = None
    grievance.reopen_count = int(grievance.reopen_count or 0) + 1
    grievance.updated_at = now
    grievance.resolved_at = None

    apply_rls_context(db, role="system_migration")
    record_status(
        db, grievance, from_status=prev_status, actor_type="citizen", actor_id=citizen.citizen_id,
        at=now, remark=clean_reason,
    )
    db.add(
        Notification(
            recipient_type="citizen",
            citizen_id=citizen.citizen_id,
            grievance_id=grievance.grievance_id,
            channel=channel if channel in ("whatsapp", "telegram") else "in_app",
            title_en=f"Grievance {grievance.tracking_code} Reopened",
            title_kn=f"ದೂರು {grievance.tracking_code} ಪುನಃ ತೆರೆಯಲಾಗಿದೆ",
            message_en=f"Reopen request logged: {clean_reason}",
            message_kn=f"ಮರು-ಪರಿಶೀಲನೆ ವಿನಂತಿ ದಾಖಲಾಗಿದೆ: {clean_reason}",
            is_read=False,
            created_at=now,
        )
    )
    record_audit_event(
        db,
        event_type="GRIEVANCE_REOPENED",
        actor_type="citizen",
        actor_id=citizen.citizen_id,
        actor_role="citizen",
        org_id=grievance.org_id,
        target_type="grievance",
        target_id=str(grievance.grievance_id),
        details={
            "tracking_code": grievance.tracking_code,
            "from_status": prev_status,
            "reason": clean_reason,
            "channel": channel,
        },
    )
    db.flush()
    return {
        "grievance_id": grievance.grievance_id,
        "tracking_code": grievance.tracking_code,
        "status": grievance.status,
        "reopen_count": grievance.reopen_count,
        "appeal_id": appeal.appeal_id,
    }


def request_staff_help(db: Session, *, citizen: Citizen, grievance: Grievance, channel: str) -> None:
    """Mark a complaint as waiting for an answer. The message itself is in the conversation."""
    if grievance.citizen_id != citizen.citizen_id:
        raise GrievanceServiceError(403, "Citizens can ask only about their own grievances.")
    grievance.help_requested_at = datetime.now(UTC)
    db.flush()
    apply_rls_context(db, role="system_migration")
    record_audit_event(
        db, event_type="GRIEVANCE_HELP_REQUESTED", actor_type="citizen", actor_id=citizen.citizen_id,
        actor_role="citizen", org_id=grievance.org_id, target_type="grievance",
        target_id=str(grievance.grievance_id), details={"channel": channel},
    )
    db.flush()
    apply_rls_context(db, role="citizen", user_id=citizen.citizen_id)


def add_citizen_evidence(
    db: Session,
    *,
    citizen: Citizen,
    grievance: Grievance,
    attachments_meta: Sequence[dict[str, Any]],
    channel: str,
) -> int:
    """Add a citizen's photos, videos or voice notes to their own open complaint. Returns how many were new."""
    if grievance.citizen_id != citizen.citizen_id:
        raise GrievanceServiceError(404, "Grievance not found.")
    if grievance.status in ("Resolved", "Rejected", "Closed"):
        raise GrievanceServiceError(409, "This complaint is closed. Reopen it to add evidence.")
    apply_rls_context(db, role="system_migration")
    before = len(attachments_detail_map(db, [grievance.grievance_id]).get(grievance.grievance_id, []))
    _save_submission_attachments(
        db, grievance, attachments_meta, created_at=datetime.now(UTC), deduplicate=True
    )
    added = len(attachments_detail_map(db, [grievance.grievance_id]).get(grievance.grievance_id, [])) - before
    if added:
        grievance.updated_at = datetime.now(UTC)
        record_audit_event(
            db, event_type="GRIEVANCE_EVIDENCE_ADDED", actor_type="citizen", actor_id=citizen.citizen_id,
            actor_role="citizen", org_id=grievance.org_id, target_type="grievance",
            target_id=str(grievance.grievance_id), details={"channel": channel, "added": added},
        )
    db.flush()
    apply_rls_context(db, role="citizen", user_id=citizen.citizen_id)
    return added


def change_grievance_status(
    db: Session,
    *,
    grievance: Grievance,
    new_status: str,
    remark: str,
    officer_id: int,
    role_code: str,
) -> str:
    """Move a complaint to its next status, and return the previous one. The caller checks permissions."""
    remark = remark.strip()
    check_transition(db, grievance, new_status, remark)

    now = datetime.now(UTC)
    previous_status = grievance.status
    grievance.status = new_status
    grievance.updated_at = now
    grievance.resolved_at = now if new_status == "Resolved" else None
    if new_status not in ("Pending Verification", "Resolved"):
        grievance.resolution_summary_en = None
        grievance.resolution_summary_kn = None
    record_status(
        db, grievance, from_status=previous_status, actor_type="officer", actor_id=officer_id,
        at=now, remark=remark,
    )
    db.add(
        Notification(
            recipient_type="citizen",
            citizen_id=grievance.citizen_id,
            grievance_id=grievance.grievance_id,
            channel="in_app",
            title_en=f"Grievance {grievance.tracking_code} status updated",
            title_kn=f"ದೂರು {grievance.tracking_code} ಸ್ಥಿತಿ ನವೀಕರಣ",
            message_en=(
                f"Your grievance '{grievance.title}' status has been updated to {new_status}."
                + (f" Note: {remark}" if remark else "")
            ),
            message_kn=(
                f"ನಿಮ್ಮ ದೂರಿನ ಸ್ಥಿತಿ: {status_label(new_status, 'kn')}."
                + (f" ಟಿಪ್ಪಣಿ: {remark}" if remark else "")
            ),
            is_read=False,
            created_at=now,
        )
    )
    details = {"from_status": previous_status, "to_status": new_status}
    record_audit_event(
        db,
        event_type="GRIEVANCE_STATUS_UPDATED",
        actor_type="officer",
        actor_id=officer_id,
        actor_role=role_code,
        org_id=grievance.org_id,
        target_type="grievance",
        target_id=str(grievance.grievance_id),
        details={**details, "remark": remark} if remark else details,
    )
    return previous_status


def correct_grievance_route(
    db: Session, *, grievance: Grievance, actor_id: int, ward: Ward | None,
    organization_code: str, officer_id: int | None, reason: str,
) -> dict[str, Any]:
    """Apply an authorized routing correction while retaining the grievance and its audit history."""
    if grievance.status in ("Resolved", "Rejected"):
        raise GrievanceServiceError(409, "Reopen this grievance before changing its route.")
    if db.scalar(select(WorkOrder.work_order_id).where(
        WorkOrder.grievance_id == grievance.grievance_id,
        WorkOrder.status.in_(("pending", "dispatched", "in_progress")),
    ).limit(1)) is not None:
        raise GrievanceServiceError(409, "Resolve the active work order before transferring this grievance.")
    route = choose_route(
        db, ward=ward, category=grievance.category_code, description=grievance.description,
        requested_code=organization_code, requested_officer=officer_id,
    )
    if route.unassigned and organization_code != "GBA":
        raise GrievanceServiceError(409, "Choose an active destination and an authorized officer for this ward.")
    now = datetime.now(UTC)
    previous_org = grievance.org_id
    previous_ward = grievance.ward_id
    previous_status = grievance.status
    for model in (Attachment, AiEvaluation, Appeal):
        db.execute(update(model).where(model.grievance_id == grievance.grievance_id)
                   .values(org_id=route.organization.org_id))
    db.execute(update(Assignment).where(
        Assignment.grievance_id == grievance.grievance_id, Assignment.is_active.is_(True),
    ).values(is_active=False, unassigned_at=now))
    if route.officer is not None:
        db.add(Assignment(
            grievance_id=grievance.grievance_id, org_id=route.organization.org_id,
            assigned_officer_id=route.officer.officer_id, assigned_by_officer_id=actor_id,
            assignment_role=route.officer.role_code, notes=reason,
        ))
    grievance.org_id = route.organization.org_id
    grievance.ward_id = ward.ward_id if ward else None
    grievance.jurisdiction_id = route.jurisdiction_id
    grievance.routing_disposition = TRIAGE if route.unassigned else "municipal_action"
    policy = db.scalar(select(SlaPolicy).where(
        SlaPolicy.org_id == grievance.org_id, SlaPolicy.category_code == grievance.category_code,
        SlaPolicy.priority == grievance.priority, SlaPolicy.is_demo_baseline.is_(False),
    )) if not route.unassigned else None
    grievance.sla_policy_id = policy.sla_policy_id if policy else None
    grievance.sla_due_at = grievance.created_at + timedelta(hours=policy.sla_hours) if policy else None
    if route.unassigned and grievance.status == "Assigned":
        grievance.status = "Under Review"
        record_status(db, grievance, from_status=previous_status, actor_type="officer", actor_id=actor_id, at=now)
    record_audit_event(
        db, event_type="GRIEVANCE_ROUTE_CORRECTED", actor_type="officer", actor_id=actor_id,
        actor_role="gba_admin", org_id=grievance.org_id, target_type="grievance",
        target_id=str(grievance.grievance_id),
        details={
            "reason": reason, "previous_org_id": previous_org, "previous_ward_id": previous_ward,
            "ward_id": grievance.ward_id, "department": route.department,
            "assigned_officer_id": route.officer.officer_id if route.officer else None,
            "ward_dataset": ward.dataset_version if ward else None,
        },
    )
    db.flush()
    return {
        "grievance_id": grievance.grievance_id, "routing_disposition": grievance.routing_disposition,
        "organization_code": route.organization.code, "ward_id": grievance.ward_id,
        "assigned_officer_id": route.officer.officer_id if route.officer else None,
    }


def _clean_lifecycle_reason(reason: str, *, field_label: str = "reason") -> str:
    cleaned = re.sub(r"\s+", " ", (reason or "").strip())
    if len(cleaned) < 10:
        raise GrievanceServiceError(
            400,
            f"Please provide a short {field_label} (at least 10 characters).",
            "ದಯವಿಟ್ಟು ಕನಿಷ್ಠ 10 ಅಕ್ಷರಗಳ ಕಾರಣವನ್ನು ತಿಳಿಸಿ.",
        )
    if len(cleaned) > 500:
        raise GrievanceServiceError(
            400,
            f"Keep the {field_label} under 500 characters.",
            "ಕಾರಣವನ್ನು 500 ಅಕ್ಷರಗಳ ಒಳಗೆ ಬರೆಯಿರಿ.",
        )
    return cleaned


def request_citizen_escalation(
    db: Session,
    *,
    citizen: Citizen,
    grievance: Grievance,
    reason: str,
    channel: str = "telegram",
) -> dict[str, Any]:
    """Log an authorized citizen escalation request and escalate the grievance if eligible."""
    if grievance.citizen_id != citizen.citizen_id:
        raise GrievanceServiceError(403, "Citizens can escalate only their own grievances.")
    db.refresh(grievance, with_for_update=True)
    if grievance.status == "Resolved":
        raise GrievanceServiceError(
            409,
            "This complaint is already marked resolved. You can reopen it if the issue remains.",
            "ಈ ದೂರು ಈಗಾಗಲೇ ಪರಿಹರಿಸಲಾಗಿದೆ. ಸಮಸ್ಯೆ ಇನ್ನೂ ಇದ್ದರೆ ದೂರನ್ನು ಮತ್ತೆ ತೆರೆಯಿರಿ.",
        )
    if grievance.status == "Rejected":
        raise GrievanceServiceError(
            409,
            "This complaint was rejected. Submit an appeal to request a rejection review.",
            "ಈ ದೂರು ತಿರಸ್ಕರಿಸಲಾಗಿದೆ. ಮರುಪರಿಶೀಲನೆಗಾಗಿ ಮೇಲ್ಮನವಿ ಸಲ್ಲಿಸಿ.",
        )
    clean_reason = _clean_lifecycle_reason(reason, field_label="escalation reason")
    apply_rls_context(db, role="citizen", user_id=citizen.citizen_id)
    existing = db.scalar(
        select(Appeal.appeal_id).where(
            Appeal.grievance_id == grievance.grievance_id,
            Appeal.appeal_type == "escalation",
            Appeal.status.in_(("open", "under_review")),
        ).limit(1)
    )
    if existing is not None:
        raise GrievanceServiceError(
            409,
            "An escalation request is already open for this complaint.",
            "ಈ ದೂರಿಗೆ ಈಗಾಗಲೇ ಮೇಲಧಿಕಾರಿ ಪರಿಶೀಲನೆ ವಿನಂತಿ ತೆರೆದಿದೆ.",
        )

    now = datetime.now(UTC)
    prev_status = grievance.status
    appeal = Appeal(
        grievance_id=grievance.grievance_id,
        org_id=grievance.org_id,
        citizen_id=citizen.citizen_id,
        appeal_type="escalation",
        reason=clean_reason,
        status="open",
        created_at=now,
    )
    db.add(appeal)
    grievance.escalation_level = max(int(grievance.escalation_level or 0) + 1, 1)
    grievance.escalated_at = now
    grievance.updated_at = now
    status_changed = False
    if "Escalated" in TRANSITIONS.get(prev_status, ()):
        grievance.status = "Escalated"
        status_changed = True

    apply_rls_context(db, role="system_migration")
    if status_changed:
        record_status(
            db,
            grievance,
            from_status=prev_status,
            actor_type="citizen",
            actor_id=citizen.citizen_id,
            at=now,
            remark=clean_reason,
        )
    db.add(
        Notification(
            recipient_type="citizen",
            citizen_id=citizen.citizen_id,
            grievance_id=grievance.grievance_id,
            channel=channel if channel in ("whatsapp", "telegram") else "in_app",
            title_en=f"Escalation requested for {grievance.tracking_code}",
            title_kn=f"ದೂರು {grievance.tracking_code} ಮೇಲಧಿಕಾರಿಗೆ ಕಳುಹಿಸಲಾಗಿದೆ",
            message_en=f"Escalation request logged: {clean_reason}",
            message_kn=f"ಮೇಲಧಿಕಾರಿ ಪರಿಶೀಲನೆ ವಿನಂತಿ ದಾಖಲಾಗಿದೆ: {clean_reason}",
            is_read=False,
            created_at=now,
        )
    )
    record_audit_event(
        db,
        event_type="GRIEVANCE_ESCALATION_REQUESTED",
        actor_type="citizen",
        actor_id=citizen.citizen_id,
        actor_role="citizen",
        org_id=grievance.org_id,
        target_type="grievance",
        target_id=str(grievance.grievance_id),
        details={
            "tracking_code": grievance.tracking_code,
            "from_status": prev_status,
            "to_status": grievance.status,
            "escalation_level": grievance.escalation_level,
            "reason": clean_reason,
            "channel": channel,
        },
    )
    db.flush()
    apply_rls_context(db, role="citizen", user_id=citizen.citizen_id)
    return {
        "grievance_id": grievance.grievance_id,
        "tracking_code": grievance.tracking_code,
        "status": grievance.status,
        "escalation_level": grievance.escalation_level,
        "appeal_id": appeal.appeal_id,
    }


def submit_citizen_appeal(
    db: Session,
    *,
    citizen: Citizen,
    grievance: Grievance,
    appeal_type: str,
    reason: str,
    channel: str = "telegram",
) -> dict[str, Any]:
    """Submit a formal citizen appeal (reopen, escalation, or rejection_review)."""
    if grievance.citizen_id != citizen.citizen_id:
        raise GrievanceServiceError(403, "Citizens can appeal only their own grievances.")
    if appeal_type == "reopen":
        return reopen_grievance_by_citizen(
            db, citizen=citizen, grievance=grievance, reason=reason, channel=channel
        )
    if appeal_type == "escalation":
        return request_citizen_escalation(
            db, citizen=citizen, grievance=grievance, reason=reason, channel=channel
        )
    if appeal_type != "rejection_review":
        raise GrievanceServiceError(400, f"Unsupported appeal type '{appeal_type}'.")

    db.refresh(grievance, with_for_update=True)
    if grievance.status != "Rejected":
        raise GrievanceServiceError(
            409,
            "A rejection appeal applies only to rejected complaints.",
            "ತಿರಸ್ಕಾರ ಮೇಲ್ಮನವಿಯನ್ನು ತಿರಸ್ಕರಿಸಿದ ದೂರುಗಳಿಗೆ ಮಾತ್ರ ಸಲ್ಲಿಸಬಹುದು.",
        )
    clean_reason = _clean_lifecycle_reason(reason, field_label="appeal reason")
    apply_rls_context(db, role="citizen", user_id=citizen.citizen_id)
    existing = db.scalar(
        select(Appeal.appeal_id).where(
            Appeal.grievance_id == grievance.grievance_id,
            Appeal.appeal_type == "rejection_review",
            Appeal.status.in_(("open", "under_review")),
        ).limit(1)
    )
    if existing is not None:
        raise GrievanceServiceError(
            409,
            "An appeal is already open for this complaint.",
            "ಈ ದೂರಿಗೆ ಈಗಾಗಲೇ ಮೇಲ್ಮನವಿ ತೆರೆದಿದೆ.",
        )
    now = datetime.now(UTC)
    appeal = Appeal(
        grievance_id=grievance.grievance_id,
        org_id=grievance.org_id,
        citizen_id=citizen.citizen_id,
        appeal_type="rejection_review",
        reason=clean_reason,
        status="open",
        created_at=now,
    )
    db.add(appeal)
    apply_rls_context(db, role="system_migration")
    db.add(
        Notification(
            recipient_type="citizen",
            citizen_id=citizen.citizen_id,
            grievance_id=grievance.grievance_id,
            channel=channel if channel in ("whatsapp", "telegram") else "in_app",
            title_en=f"Appeal submitted for {grievance.tracking_code}",
            title_kn=f"ದೂರು {grievance.tracking_code} ಮೇಲ್ಮನವಿ ದಾಖಲಾಗಿದೆ",
            message_en=f"Rejection review appeal logged: {clean_reason}",
            message_kn=f"ತಿರಸ್ಕಾರ ಮರುಪರಿಶೀಲನೆ ಮೇಲ್ಮನವಿ ದಾಖಲಾಗಿದೆ: {clean_reason}",
            is_read=False,
            created_at=now,
        )
    )
    record_audit_event(
        db,
        event_type="GRIEVANCE_APPEAL_SUBMITTED",
        actor_type="citizen",
        actor_id=citizen.citizen_id,
        actor_role="citizen",
        org_id=grievance.org_id,
        target_type="grievance",
        target_id=str(grievance.grievance_id),
        details={
            "tracking_code": grievance.tracking_code,
            "appeal_type": "rejection_review",
            "reason": clean_reason,
            "channel": channel,
        },
    )
    db.flush()
    apply_rls_context(db, role="citizen", user_id=citizen.citizen_id)
    return {
        "grievance_id": grievance.grievance_id,
        "tracking_code": grievance.tracking_code,
        "appeal_id": appeal.appeal_id,
        "appeal_type": appeal.appeal_type,
        "status": appeal.status,
    }


def review_appeal(
    db: Session,
    *,
    appeal: Appeal,
    grievance: Grievance,
    decision: str,
    resolution_notes: str,
    officer_id: int,
    role_code: str,
) -> dict[str, Any]:
    """Review an open citizen appeal within the officer's authorized scope."""
    if decision not in ("under_review", "upheld", "dismissed"):
        raise GrievanceServiceError(400, f"Invalid appeal status '{decision}'.")
    if appeal.status in ("upheld", "dismissed"):
        raise GrievanceServiceError(409, "This appeal has already been decided.")
    notes = (resolution_notes or "").strip()
    if decision in ("upheld", "dismissed") and len(notes) < 10:
        raise GrievanceServiceError(400, "Enter appeal outcome notes of at least 10 characters.")
    if len(notes) > 500:
        raise GrievanceServiceError(400, "Keep appeal outcome notes under 500 characters.")

    now = datetime.now(UTC)
    appeal.status = decision
    appeal.reviewed_by_officer_id = officer_id
    appeal.resolution_notes = notes or appeal.resolution_notes
    if decision in ("upheld", "dismissed"):
        appeal.resolved_at = now

    if decision == "upheld" and appeal.appeal_type == "rejection_review" and grievance.status == "Rejected":
        prev = grievance.status
        grievance.status = "Reopened"
        grievance.updated_at = now
        record_status(
            db,
            grievance,
            from_status=prev,
            actor_type="officer",
            actor_id=officer_id,
            at=now,
            remark=notes,
        )

    db.add(
        Notification(
            recipient_type="citizen",
            citizen_id=grievance.citizen_id,
            grievance_id=grievance.grievance_id,
            channel="in_app",
            title_en=f"Appeal {decision.replace('_', ' ')} for {grievance.tracking_code}",
            title_kn=f"ದೂರು {grievance.tracking_code} ಮೇಲ್ಮನವಿ ನಿರ್ಧಾರ",
            message_en=f"Appeal #{appeal.appeal_id} ({appeal.appeal_type}) is now {decision}."
            + (f" Note: {notes}" if notes else ""),
            message_kn=f"ಮೇಲ್ಮನವಿ #{appeal.appeal_id} ಸ್ಥಿತಿ: {decision}."
            + (f" ಟಿಪ್ಪಣಿ: {notes}" if notes else ""),
            is_read=False,
            created_at=now,
        )
    )
    record_audit_event(
        db,
        event_type="GRIEVANCE_APPEAL_REVIEWED",
        actor_type="officer",
        actor_id=officer_id,
        actor_role=role_code,
        org_id=grievance.org_id,
        target_type="appeal",
        target_id=str(appeal.appeal_id),
        details={
            "grievance_id": grievance.grievance_id,
            "appeal_type": appeal.appeal_type,
            "decision": decision,
            "resolution_notes": notes,
        },
    )
    db.flush()
    return {
        "appeal_id": appeal.appeal_id,
        "grievance_id": grievance.grievance_id,
        "appeal_type": appeal.appeal_type,
        "status": appeal.status,
        "resolution_notes": appeal.resolution_notes,
        "grievance_status": grievance.status,
    }


def record_citizen_satisfaction(
    db: Session,
    *,
    citizen: Citizen,
    grievance: Grievance,
    rating: int,
    comment: str = "",
    channel: str = "telegram",
) -> dict[str, Any]:
    """Persist an explicit citizen satisfaction rating (1..5). Non-response is never rated."""
    if grievance.citizen_id != citizen.citizen_id:
        raise GrievanceServiceError(403, "Citizens can rate only their own grievances.")
    if type(rating) is not int or not (1 <= rating <= 5):
        raise GrievanceServiceError(422, "Rating must be an integer from 1 to 5.")
    db.refresh(grievance, with_for_update=True)
    if grievance.status != "Resolved":
        raise GrievanceServiceError(
            409,
            "Satisfaction ratings are available once a complaint is resolved.",
            "ದೂರು ಪರಿಹರಿಸಿದ ನಂತರ ಮಾತ್ರ ರೇಟಿಂಗ್ ನೀಡಬಹುದು.",
        )
    clean_comment = re.sub(r"\s+", " ", (comment or "").strip())[:500]
    now = datetime.now(UTC)
    grievance.satisfaction_rating = rating
    if clean_comment:
        grievance.satisfaction_comment = clean_comment
    grievance.satisfaction_channel = channel if channel in ("web", "telegram", "whatsapp") else "web"
    grievance.satisfaction_submitted_at = now
    grievance.updated_at = now
    apply_rls_context(db, role="system_migration")
    record_audit_event(
        db,
        event_type="GRIEVANCE_SATISFACTION_RECORDED",
        actor_type="citizen",
        actor_id=citizen.citizen_id,
        actor_role="citizen",
        org_id=grievance.org_id,
        target_type="grievance",
        target_id=str(grievance.grievance_id),
        details={
            "tracking_code": grievance.tracking_code,
            "rating": rating,
            "has_comment": bool(clean_comment),
            "channel": grievance.satisfaction_channel,
        },
    )
    db.flush()
    apply_rls_context(db, role="citizen", user_id=citizen.citizen_id)
    return {
        "grievance_id": grievance.grievance_id,
        "tracking_code": grievance.tracking_code,
        "satisfaction_rating": grievance.satisfaction_rating,
        "satisfaction_comment": grievance.satisfaction_comment,
        "satisfaction_submitted_at": now.isoformat(),
    }


def create_work_order(
    db: Session,
    *,
    grievance: Grievance,
    assigned_field_officer_id: int,
    title: str,
    instructions: str,
    actor_id: int,
    role_code: str,
    scheduled_at: datetime | None = None,
) -> tuple[WorkOrder, str]:
    """Create a scoped work order for a grievance and align grievance status if eligible."""
    if grievance.status in ("Resolved", "Rejected"):
        raise GrievanceServiceError(409, "Cannot dispatch a work order for a closed grievance.")
    clean_title = (title or "").strip()[:200]
    clean_instructions = (instructions or "").strip()[:1000]
    if len(clean_title) < 3 or len(clean_instructions) < 5:
        raise GrievanceServiceError(422, "Provide both work order title and instructions.")

    assignee = db.get(Officer, assigned_field_officer_id)
    if assignee is None or not assignee.is_active:
        raise GrievanceServiceError(404, "Assigned field officer not found or inactive.")
    if assignee.org_id != grievance.org_id and role_code != "gba_admin":
        raise GrievanceServiceError(403, "Cannot assign a work order outside your organization.")

    now = datetime.now(UTC)
    previous_status = grievance.status
    work_order = WorkOrder(
        grievance_id=grievance.grievance_id,
        org_id=grievance.org_id,
        assigned_field_officer_id=assignee.officer_id,
        title=clean_title,
        instructions=clean_instructions,
        status="dispatched",
        scheduled_at=scheduled_at,
        created_at=now,
    )
    db.add(work_order)
    if grievance.status in ("Under Review", "Triaged", "Assigned"):
        grievance.status = "Field Inspection"
        grievance.updated_at = now
        record_status(
            db,
            grievance,
            from_status=previous_status,
            actor_type="officer",
            actor_id=actor_id,
            at=now,
            remark=f"Work order dispatched: {clean_title}",
        )
    db.flush()
    record_audit_event(
        db,
        event_type="WORK_ORDER_CREATED",
        actor_type="officer",
        actor_id=actor_id,
        actor_role=role_code,
        org_id=grievance.org_id,
        target_type="work_order",
        target_id=str(work_order.work_order_id),
        details={
            "grievance_id": grievance.grievance_id,
            "assigned_field_officer_id": assignee.officer_id,
            "status": work_order.status,
            "title": clean_title,
        },
    )
    return work_order, previous_status


def update_work_order_status(
    db: Session,
    *,
    work_order: WorkOrder,
    grievance: Grievance,
    new_status: str,
    completion_notes: str,
    actor_id: int,
    role_code: str,
) -> tuple[WorkOrder, str]:
    """Advance work order status and align parent grievance milestones safely."""
    valid_wo = ("pending", "dispatched", "in_progress", "completed", "cancelled")
    if new_status not in valid_wo:
        raise GrievanceServiceError(400, f"Invalid work order status '{new_status}'.")
    if work_order.status in ("completed", "cancelled"):
        raise GrievanceServiceError(409, f"Work order is already {work_order.status}.")

    now = datetime.now(UTC)
    notes = (completion_notes or "").strip()[:500]
    previous_wo_status = work_order.status
    previous_grievance_status = grievance.status
    work_order.status = new_status
    if notes:
        work_order.completion_notes = notes
    if new_status == "completed":
        work_order.completed_at = now

    target_grievance_status: str | None = None
    if new_status == "in_progress" and "In Progress" in TRANSITIONS.get(grievance.status, ()):
        target_grievance_status = "In Progress"
    elif new_status == "completed" and "Pending Verification" in TRANSITIONS.get(grievance.status, ()):
        target_grievance_status = "Pending Verification"

    if target_grievance_status and target_grievance_status != grievance.status:
        grievance.status = target_grievance_status
        grievance.updated_at = now
        record_status(
            db,
            grievance,
            from_status=previous_grievance_status,
            actor_type="officer",
            actor_id=actor_id,
            at=now,
            remark=notes or f"Work order #{work_order.work_order_id} {new_status.replace('_', ' ')}.",
        )

    record_audit_event(
        db,
        event_type="WORK_ORDER_UPDATED",
        actor_type="officer",
        actor_id=actor_id,
        actor_role=role_code,
        org_id=grievance.org_id,
        target_type="work_order",
        target_id=str(work_order.work_order_id),
        details={
            "grievance_id": grievance.grievance_id,
            "from_status": previous_wo_status,
            "to_status": new_status,
            "completion_notes": notes,
        },
    )
    db.flush()
    return work_order, previous_grievance_status
