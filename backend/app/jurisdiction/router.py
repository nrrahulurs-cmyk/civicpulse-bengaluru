"""Public verified Bengaluru jurisdiction, ward directory, and agency endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session

from app.db.base import get_db_session
from app.db.models import Jurisdiction, Organization, Ward
from app.jurisdiction.loader import DEFAULT_DATA_DIR, load_verified_bundle, verify_manifest

router = APIRouter(prefix="/api/v1/jurisdictions", tags=["Jurisdictions & Boundaries"])

CORPORATION_ORDER = ("WEST", "NORTH", "SOUTH", "CENTRAL", "EAST")


@router.get("/corporations")
def list_corporations(session: Session = Depends(get_db_session)) -> dict[str, object]:
    """Return Greater Bengaluru Authority apex and all 5 City Corporations with ward counts."""
    jurs = session.execute(
        select(Jurisdiction, Organization)
        .join(Organization, Jurisdiction.org_id == Organization.org_id)
        .order_by(Jurisdiction.jurisdiction_id.asc())
    ).all()

    ward_counts = {
        int(org_id): int(cnt)
        for org_id, cnt in session.execute(
            select(Ward.org_id, func.count(Ward.ward_id)).group_by(Ward.org_id)
        ).all()
    }

    gba_payload: dict[str, object] | None = None
    corps_by_code: dict[str, dict[str, object]] = {}
    total_official = 0
    total_ingested = 0

    for jur, org in jurs:
        ingested = ward_counts.get(org.org_id, 0)
        item: dict[str, object] = {
            "corporation_id": jur.jurisdiction_id,
            "org_id": org.org_id,
            "code": org.code,
            "jurisdiction_code": jur.code,
            "name_en": jur.name_en,
            "name_kn": jur.name_kn,
            "official_ward_count": jur.official_ward_count,
            "ingested_ward_count": ingested,
            "polygon_loaded": jur.geom is not None,
            "dataset_version": jur.dataset_version,
            "helpline": org.helpline,
            "portal_url": org.portal_url,
        }
        if org.code == "GBA":
            gba_payload = item
        elif org.code in CORPORATION_ORDER:
            corps_by_code[org.code] = item
            total_official += jur.official_ward_count
            total_ingested += ingested

    corporations = [corps_by_code[c] for c in CORPORATION_ORDER if c in corps_by_code]
    dataset_version = (
        str(gba_payload["dataset_version"])
        if gba_payload is not None
        else (str(corporations[0]["dataset_version"]) if corporations else "unknown")
    )

    return {
        "dataset_version": dataset_version,
        "total_official_wards": total_official,
        "total_ingested_wards": total_ingested,
        "gba": gba_payload,
        "corporations": corporations,
    }


@router.get("/wards")
def list_wards(
    corporation_code: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    """Return paginated verified GBA wards filterable by City Corporation and EN/KN search query."""
    filters: list[ColumnElement[bool]] = []
    if corporation_code:
        normalized_corp = corporation_code.strip().upper()
        if normalized_corp not in CORPORATION_ORDER:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid corporation_code '{corporation_code}'. Expected one of {', '.join(CORPORATION_ORDER)}.",
            )
        filters.append(Organization.code == normalized_corp)

    if q and q.strip():
        needle = q.strip()
        like_pat = f"%{needle}%"
        search_clauses: list[ColumnElement[bool]] = [
            Ward.name_en.ilike(like_pat),
            Ward.name_kn.ilike(like_pat),
        ]
        if needle.isdecimal() and len(needle) <= 3:
            search_clauses.append(Ward.ward_number == int(needle))
        filters.append(or_(*search_clauses))

    total = int(
        session.scalar(
            select(func.count(Ward.ward_id))
            .select_from(Ward)
            .join(Organization, Ward.org_id == Organization.org_id)
            .where(*filters)
        )
        or 0
    )

    polygons_loaded = int(
        session.scalar(
            select(func.count(Ward.ward_id))
            .select_from(Ward)
            .join(Organization, Ward.org_id == Organization.org_id)
            .where(*filters, Ward.geom.is_not(None))
        )
        or 0
    )

    rows = session.execute(
        select(Ward, Organization)
        .join(Organization, Ward.org_id == Organization.org_id)
        .where(*filters)
        .order_by(Organization.code.asc(), Ward.ward_number.asc())
        .limit(limit)
        .offset(offset)
    ).all()

    items: list[dict[str, object]] = []
    dataset_version = "unknown"
    for ward, org in rows:
        dataset_version = ward.dataset_version
        items.append(
            {
                "ward_id": ward.ward_id,
                "ward_number": ward.ward_number,
                "name_en": ward.name_en,
                "name_kn": ward.name_kn,
                "corporation_code": org.code,
                "corporation_name_en": org.name_en,
                "corporation_name_kn": org.name_kn,
                "bbox": {
                    "min_lat": ward.bbox_min_lat,
                    "min_lon": ward.bbox_min_lon,
                    "max_lat": ward.bbox_max_lat,
                    "max_lon": ward.bbox_max_lon,
                },
                "polygon_loaded": ward.geom is not None,
                "source_dataset": ward.source_dataset,
                "dataset_version": ward.dataset_version,
            }
        )

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "polygons_loaded": polygons_loaded,
        "dataset_version": dataset_version,
        "items": items,
    }


@router.get("/agencies")
def list_agencies(session: Session = Depends(get_db_session)) -> dict[str, object]:
    """Return verified municipal and parastatal civic agencies with official helplines & portals."""
    bundle = load_verified_bundle()
    orgs_by_code = {
        org.code: org for org in session.scalars(select(Organization)).all()
    }

    items: list[dict[str, object]] = []
    for agency in bundle["agencies"]:
        org_code = str(agency["org_code"])
        org = orgs_by_code.get(org_code)
        items.append(
            {
                "agency_code": str(agency["agency_code"]),
                "org_code": org_code,
                "org_id": org.org_id if org else None,
                "org_type": org.org_type if org else str(agency["org_type"]),
                "name_en": org.name_en if org else str(agency["name_en"]),
                "name_kn": org.name_kn if org else str(agency["name_kn"]),
                "domain_en": str(agency["domain_en"]),
                "domain_kn": str(agency["domain_kn"]),
                "helpline": org.helpline if org and org.helpline else agency.get("helpline"),
                "portal_url": org.portal_url if org and org.portal_url else agency.get("portal_url"),
                "reference_url": agency.get("source_url"),
                "reference_date": agency.get("source_date"),
                "is_active": org.is_active if org else True,
            }
        )

    return {
        "dataset_version": str(bundle["dataset_version"]),
        "agencies": items,
    }


@router.get("/boundaries")
def ward_boundaries() -> FileResponse:
    """Serve only the checked-in, checksum-verified public reference polygons."""
    load_verified_bundle()
    return FileResponse(
        DEFAULT_DATA_DIR / "wards_bengaluru_gba.geojson", media_type="application/geo+json",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get("/provenance")
def provenance() -> dict[str, object]:
    manifest = verify_manifest()
    return {
        "dataset_version": manifest["dataset_version"], "files": manifest["files"],
        "routing_provenance": manifest.get("routing_provenance", {}),
    }
