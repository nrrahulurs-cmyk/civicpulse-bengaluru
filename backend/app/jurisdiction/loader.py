"""SHA-256 manifest verification and idempotent Bengaluru GBA/corporation/ward ingestion."""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Jurisdiction, Organization, Ward
from app.db.rls import apply_rls_context

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "bengaluru"
CORPORATION_SOURCE_DATASET = "opencity-bharatlas-gba-corporations-cc0"
WARD_SOURCE_DATASET = "opencity-bharatlas-gba-wards-cc0"


class ManifestVerificationError(RuntimeError):
    """Raised when Bengaluru reference data fails SHA-256 or structural integrity checks."""


def _format_ring_wkt(ring: list[list[float]]) -> str:
    if len(ring) < 3:
        raise ManifestVerificationError("Invalid polygon ring with fewer than 3 coordinates.")
    pts = [(float(pt[0]), float(pt[1])) for pt in ring]
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    return "(" + ", ".join(f"{lon} {lat}" for lon, lat in pts) + ")"


def _geometry_to_ewkt_and_bbox(
    geometry: dict[str, Any],
) -> tuple[str, float, float, float, float]:
    geom_type = geometry.get("type")
    coords = geometry.get("coordinates")
    polygons: list[Any]
    if geom_type == "Polygon":
        polygons = [coords]
    elif geom_type == "MultiPolygon":
        if not isinstance(coords, list):
            raise ManifestVerificationError("Invalid MultiPolygon coordinates.")
        polygons = coords
    else:
        raise ManifestVerificationError(f"Unsupported GeoJSON geometry type: {geom_type!r}")

    if not isinstance(polygons, list) or not polygons:
        raise ManifestVerificationError("GeoJSON geometry contains no polygon rings.")

    min_lon = float("inf")
    max_lon = float("-inf")
    min_lat = float("inf")
    max_lat = float("-inf")
    poly_clauses: list[str] = []

    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon:
            raise ManifestVerificationError("Invalid empty polygon inside GeoJSON feature.")
        ring_clauses: list[str] = []
        for ring in polygon:
            ring_clauses.append(_format_ring_wkt(ring))
            for pt in ring:
                lon = float(pt[0])
                lat = float(pt[1])
                min_lon = min(min_lon, lon)
                max_lon = max(max_lon, lon)
                min_lat = min(min_lat, lat)
                max_lat = max(max_lat, lat)
        poly_clauses.append("(" + ", ".join(ring_clauses) + ")")

    ewkt = f"SRID=4326;MULTIPOLYGON({', '.join(poly_clauses)})"
    return ewkt, min_lat, min_lon, max_lat, max_lon


def verify_manifest(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """Verify SHA-256 digests and exact byte sizes of all Bengaluru dataset files."""
    manifest_path = data_dir / "manifest.json"
    if not manifest_path.is_file():
        raise ManifestVerificationError(f"Missing dataset manifest: {manifest_path}")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ManifestVerificationError(f"Corrupt dataset manifest JSON: {exc}") from exc

    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise ManifestVerificationError("Dataset manifest must contain a non-empty 'files' list.")

    expected_total = manifest.get("total_official_wards")
    expected_counts = manifest.get("expected_corporation_ward_counts")
    if (
        not isinstance(expected_total, int)
        or not isinstance(expected_counts, dict)
        or sum(int(v) for v in expected_counts.values()) != expected_total
    ):
        raise ManifestVerificationError(
            "Dataset manifest has inconsistent corporation ward count totals."
        )

    verified_entries: dict[str, dict[str, Any]] = {}
    for entry in files:
        filename = entry.get("filename")
        expected_sha = entry.get("sha256")
        expected_bytes = entry.get("bytes")
        if (
            not isinstance(filename, str)
            or not isinstance(expected_sha, str)
            or not isinstance(expected_bytes, int)
        ):
            raise ManifestVerificationError(f"Malformed manifest file entry: {entry!r}")

        target_path = data_dir / filename
        if not target_path.is_file():
            raise ManifestVerificationError(f"Missing dataset file listed in manifest: {filename}")

        raw = target_path.read_bytes()
        actual_bytes = len(raw)
        if actual_bytes != expected_bytes:
            raise ManifestVerificationError(
                f"Byte length mismatch for {filename}: expected {expected_bytes}, got {actual_bytes}"
            )
        actual_sha = hashlib.sha256(raw).hexdigest()
        if actual_sha != expected_sha:
            raise ManifestVerificationError(
                f"SHA-256 mismatch for {filename}: expected {expected_sha}, got {actual_sha}"
            )
        verified_entries[filename] = entry

    required_files = {
        "corporations_and_agencies.json",
        "corporation_bengaluru.geojson",
        "wards_bengaluru_gba.geojson",
    }
    missing = required_files - set(verified_entries.keys())
    if missing:
        raise ManifestVerificationError(
            f"Manifest missing required Bengaluru files: {sorted(missing)}"
        )

    return manifest


@lru_cache(maxsize=2)
def _parse_verified_bundle_cached(
    data_dir_str: str,
    _file_fingerprints: tuple[tuple[str, int, str], ...],
) -> dict[str, Any]:
    data_dir = Path(data_dir_str)
    ref_data = json.loads(
        (data_dir / "corporations_and_agencies.json").read_text(encoding="utf-8")
    )
    corp_geojson = json.loads(
        (data_dir / "corporation_bengaluru.geojson").read_text(encoding="utf-8")
    )
    wards_geojson = json.loads(
        (data_dir / "wards_bengaluru_gba.geojson").read_text(encoding="utf-8")
    )

    dataset_version = str(ref_data["dataset_version"])
    corporations: list[dict[str, Any]] = list(ref_data["corporations"])

    corp_geom_by_namecol: dict[str, tuple[str, float, float, float, float]] = {}
    for feat in corp_geojson.get("features", []):
        props = feat.get("properties") or {}
        namecol = str(props.get("namecol") or "").strip()
        if namecol:
            corp_geom_by_namecol[namecol] = _geometry_to_ewkt_and_bbox(feat["geometry"])

    corp_by_geojson_key: dict[str, dict[str, Any]] = {}
    enriched_corporations: list[dict[str, Any]] = []
    for corp in corporations:
        namecol = str(corp["geojson_namecol"])
        if namecol not in corp_geom_by_namecol:
            raise ManifestVerificationError(
                f"Corporation boundary missing from GeoJSON for {namecol!r}"
            )
        ewkt, min_lat, min_lon, max_lat, max_lon = corp_geom_by_namecol[namecol]
        enriched = {
            **corp,
            "ewkt": ewkt,
            "bbox": (min_lat, min_lon, max_lat, max_lon),
        }
        enriched_corporations.append(enriched)
        corp_by_geojson_key[str(corp["geojson_corporation_key"])] = enriched

    parsed_wards: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, int]] = set()
    ward_counts: dict[str, int] = {}

    for feat in wards_geojson.get("features", []):
        props = feat.get("properties") or {}
        corp_key = str(props.get("Corporation") or "").strip()
        corp_meta = corp_by_geojson_key.get(corp_key)
        if corp_meta is None:
            raise ManifestVerificationError(f"Unknown Corporation key in ward feature: {corp_key!r}")

        raw_ward_id = props.get("ward_id")
        try:
            ward_number = int(str(raw_ward_id).strip())
        except (TypeError, ValueError) as exc:
            raise ManifestVerificationError(
                f"Invalid numeric ward_id in ward feature: {raw_ward_id!r}"
            ) from exc

        org_code = str(corp_meta["org_code"])
        pair = (org_code, ward_number)
        if pair in seen_pairs:
            raise ManifestVerificationError(f"Duplicate ward key detected: {pair}")
        seen_pairs.add(pair)

        ward_name_en = str(props.get("ward_name") or "").strip()
        ward_name_kn = str(props.get("ward_name_kn") or "").strip()
        if not ward_name_en or not ward_name_kn:
            raise ManifestVerificationError(
                f"Missing bilingual ward name for {org_code} ward {ward_number}"
            )

        ewkt, min_lat, min_lon, max_lat, max_lon = _geometry_to_ewkt_and_bbox(feat["geometry"])
        ward_counts[org_code] = ward_counts.get(org_code, 0) + 1
        parsed_wards.append(
            {
                "org_code": org_code,
                "jurisdiction_code": corp_meta["jurisdiction_code"],
                "ward_number": ward_number,
                "name_en": ward_name_en,
                "name_kn": ward_name_kn,
                "bbox_min_lat": min_lat,
                "bbox_min_lon": min_lon,
                "bbox_max_lat": max_lat,
                "bbox_max_lon": max_lon,
                "ewkt": ewkt,
                "source_dataset": WARD_SOURCE_DATASET,
                "dataset_version": dataset_version,
            }
        )

    for corp in corporations:
        code = str(corp["org_code"])
        expected_n = int(corp["official_ward_count"])
        actual_n = ward_counts.get(code, 0)
        if actual_n != expected_n:
            raise ManifestVerificationError(
                f"Ward count mismatch for {code}: expected {expected_n}, found {actual_n}"
            )

    return {
        "dataset_version": dataset_version,
        "legal_basis": str(ref_data["legal_basis"]),
        "total_official_wards": int(ref_data["total_official_wards"]),
        "authority": dict(ref_data["authority"]),
        "corporations": enriched_corporations,
        "agencies": list(ref_data["agencies"]),
        "wards": parsed_wards,
    }


def load_verified_bundle(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """Verify manifest checksums on disk and return the parsed verified Bengaluru bundle."""
    manifest = verify_manifest(data_dir)
    fingerprints = tuple(
        sorted(
            (str(f["filename"]), int(f["bytes"]), str(f["sha256"]))
            for f in manifest["files"]
        )
    )
    return _parse_verified_bundle_cached(str(data_dir.resolve()), fingerprints)


def get_manifest_status(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """Return non-throwing verification status suitable for readiness probes."""
    try:
        manifest = verify_manifest(data_dir)
        return {
            "status": "ok",
            "dataset_version": str(manifest.get("dataset_version", "unknown")),
            "total_official_wards": int(manifest.get("total_official_wards", 0)),
        }
    except ManifestVerificationError as exc:
        return {
            "status": "error",
            "detail": str(exc),
        }


def _upsert_organization(
    session: Session,
    *,
    code: str,
    org_type: str,
    name_en: str,
    name_kn: str,
    parent_org_id: int | None,
    helpline: str | None,
    portal_url: str | None,
) -> Organization:
    org = session.scalar(select(Organization).where(Organization.code == code))
    if org is None:
        org = Organization(
            code=code,
            org_type=org_type,
            name_en=name_en,
            name_kn=name_kn,
            parent_org_id=parent_org_id,
            helpline=helpline,
            portal_url=portal_url,
            is_active=True,
        )
        session.add(org)
        session.flush()
        return org

    org.org_type = org_type
    org.name_en = name_en
    org.name_kn = name_kn
    org.parent_org_id = parent_org_id
    if helpline is not None:
        org.helpline = helpline
    if portal_url is not None:
        org.portal_url = portal_url
    org.is_active = True
    session.flush()
    return org


def sync_bengaluru_registry(
    session: Session,
    data_dir: Path = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Verify checksums and idempotently ingest GBA, 5 corporations, agencies, and 369 wards."""
    apply_rls_context(session, role="system_migration")
    bundle = load_verified_bundle(data_dir)
    dataset_version = str(bundle["dataset_version"])

    authority = bundle["authority"]
    gba_org = _upsert_organization(
        session,
        code=str(authority["org_code"]),
        org_type=str(authority["org_type"]),
        name_en=str(authority["name_en"]),
        name_kn=str(authority["name_kn"]),
        parent_org_id=None,
        helpline=authority.get("helpline"),
        portal_url=authority.get("portal_url"),
    )

    orgs_by_code: dict[str, Organization] = {gba_org.code: gba_org}
    jurs_by_code: dict[str, Jurisdiction] = {}

    gba_jur = session.scalar(
        select(Jurisdiction).where(Jurisdiction.code == str(authority["jurisdiction_code"]))
    )
    if gba_jur is None:
        gba_jur = Jurisdiction(
            org_id=gba_org.org_id,
            code=str(authority["jurisdiction_code"]),
            jurisdiction_type="authority",
            name_en=str(authority["name_en"]),
            name_kn=str(authority["name_kn"]),
            official_ward_count=int(bundle["total_official_wards"]),
            dataset_version=dataset_version,
        )
        session.add(gba_jur)
        session.flush()
    else:
        gba_jur.org_id = gba_org.org_id
        gba_jur.name_en = str(authority["name_en"])
        gba_jur.name_kn = str(authority["name_kn"])
        gba_jur.official_ward_count = int(bundle["total_official_wards"])
        gba_jur.dataset_version = dataset_version
    jurs_by_code[gba_jur.code] = gba_jur

    for corp in bundle["corporations"]:
        corp_org = _upsert_organization(
            session,
            code=str(corp["org_code"]),
            org_type="corporation",
            name_en=str(corp["name_en"]),
            name_kn=str(corp["name_kn"]),
            parent_org_id=gba_org.org_id,
            helpline=corp.get("helpline"),
            portal_url=corp.get("portal_url"),
        )
        orgs_by_code[corp_org.code] = corp_org

        jur_code = str(corp["jurisdiction_code"])
        jur = session.scalar(select(Jurisdiction).where(Jurisdiction.code == jur_code))
        if jur is None:
            jur = Jurisdiction(
                org_id=corp_org.org_id,
                code=jur_code,
                jurisdiction_type="corporation",
                name_en=str(corp["name_en"]),
                name_kn=str(corp["name_kn"]),
                official_ward_count=int(corp["official_ward_count"]),
                geom=str(corp["ewkt"]),
                dataset_version=dataset_version,
            )
            session.add(jur)
            session.flush()
        else:
            jur.org_id = corp_org.org_id
            jur.name_en = str(corp["name_en"])
            jur.name_kn = str(corp["name_kn"])
            jur.official_ward_count = int(corp["official_ward_count"])
            if jur.dataset_version != dataset_version or jur.geom is None:
                jur.geom = str(corp["ewkt"])
            jur.dataset_version = dataset_version
        jurs_by_code[jur_code] = jur

    agencies_synced = 0
    for agency in bundle["agencies"]:
        org_code = str(agency["org_code"])
        if org_code in orgs_by_code:
            agencies_synced += 1
            continue
        org = _upsert_organization(
            session,
            code=org_code,
            org_type=str(agency["org_type"]),
            name_en=str(agency["name_en"]),
            name_kn=str(agency["name_kn"]),
            parent_org_id=gba_org.org_id,
            helpline=agency.get("helpline"),
            portal_url=agency.get("portal_url"),
        )
        orgs_by_code[org.code] = org
        agencies_synced += 1

    existing_wards = {
        (w.org_id, w.ward_number): w for w in session.scalars(select(Ward)).all()
    }
    wards_inserted = 0
    wards_updated = 0
    new_wards: list[Ward] = []

    for ward_item in bundle["wards"]:
        org = orgs_by_code[str(ward_item["org_code"])]
        jur = jurs_by_code[str(ward_item["jurisdiction_code"])]
        ward_number = int(ward_item["ward_number"])
        key = (org.org_id, ward_number)
        existing = existing_wards.get(key)

        if existing is None:
            new_wards.append(
                Ward(
                    jurisdiction_id=jur.jurisdiction_id,
                    org_id=org.org_id,
                    ward_number=ward_number,
                    name_en=str(ward_item["name_en"]),
                    name_kn=str(ward_item["name_kn"]),
                    bbox_min_lat=float(ward_item["bbox_min_lat"]),
                    bbox_min_lon=float(ward_item["bbox_min_lon"]),
                    bbox_max_lat=float(ward_item["bbox_max_lat"]),
                    bbox_max_lon=float(ward_item["bbox_max_lon"]),
                    geom=str(ward_item["ewkt"]),
                    source_dataset=str(ward_item["source_dataset"]),
                    dataset_version=dataset_version,
                )
            )
            wards_inserted += 1
            continue

        needs_update = (
            existing.dataset_version != dataset_version
            or existing.source_dataset != ward_item["source_dataset"]
            or existing.geom is None
            or existing.name_en != ward_item["name_en"]
            or existing.name_kn != ward_item["name_kn"]
        )
        if needs_update:
            existing.jurisdiction_id = jur.jurisdiction_id
            existing.name_en = str(ward_item["name_en"])
            existing.name_kn = str(ward_item["name_kn"])
            existing.bbox_min_lat = float(ward_item["bbox_min_lat"])
            existing.bbox_min_lon = float(ward_item["bbox_min_lon"])
            existing.bbox_max_lat = float(ward_item["bbox_max_lat"])
            existing.bbox_max_lon = float(ward_item["bbox_max_lon"])
            existing.geom = str(ward_item["ewkt"])
            existing.source_dataset = str(ward_item["source_dataset"])
            existing.dataset_version = dataset_version
            wards_updated += 1

    if new_wards:
        session.add_all(new_wards)
    session.flush()

    return {
        "dataset_version": dataset_version,
        "corporations_synced": len(bundle["corporations"]),
        "agencies_synced": agencies_synced,
        "wards_synced": len(bundle["wards"]),
        "wards_inserted": wards_inserted,
        "wards_updated": wards_updated,
    }
