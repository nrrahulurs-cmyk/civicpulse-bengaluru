"""Tests for SHA-256 manifest verification, GBA 5-corporation/369-ward ingestion, and jurisdiction APIs."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import Settings
from app.db.base import Base, build_engine, create_session_factory
from app.db.models import Organization, Ward
from app.db.seed_dev import ensure_governance_seed
from app.factory import create_app
from app.jurisdiction.loader import (
    DEFAULT_DATA_DIR,
    ManifestVerificationError,
    sync_bengaluru_registry,
    verify_manifest,
)

EXPECTED_CORP_COUNTS = {
    "WEST": 112,
    "NORTH": 72,
    "SOUTH": 72,
    "CENTRAL": 63,
    "EAST": 50,
}


class BengaluruJurisdictionRegistryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.db_url = f"sqlite:///{self.temp_path / 'jurisdictions.db'}"

    def tearDown(self) -> None:
        build_engine(self.db_url).dispose()
        self.temp_dir.cleanup()

    def test_manifest_sha256_verification_passes_and_detects_tamper(self) -> None:
        manifest = verify_manifest(DEFAULT_DATA_DIR)
        self.assertEqual(manifest["dataset_version"], "gba-2025-delimitation-v1")
        self.assertEqual(manifest["total_official_wards"], 369)
        self.assertEqual(manifest["expected_corporation_ward_counts"], EXPECTED_CORP_COUNTS)
        self.assertEqual(len(manifest["files"]), 3)

        copied_dir = self.temp_path / "tampered_data"
        shutil.copytree(DEFAULT_DATA_DIR, copied_dir)
        self.assertEqual(verify_manifest(copied_dir)["total_official_wards"], 369)

        # Corrupt one byte in wards GeoJSON and verify checksum guard rejects it.
        wards_file = copied_dir / "wards_bengaluru_gba.geojson"
        wards_file.write_bytes(wards_file.read_bytes() + b" ")
        with self.assertRaises(ManifestVerificationError):
            verify_manifest(copied_dir)

        # Restore file, tamper manifest total mismatch.
        shutil.copy2(DEFAULT_DATA_DIR / "wards_bengaluru_gba.geojson", wards_file)
        manifest_path = copied_dir / "manifest.json"
        tampered_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        tampered_manifest["total_official_wards"] = 999
        manifest_path.write_text(json.dumps(tampered_manifest), encoding="utf-8")
        with self.assertRaises(ManifestVerificationError):
            verify_manifest(copied_dir)

    def test_sync_idempotency_and_exact_369_wards_in_db(self) -> None:
        engine = build_engine(self.db_url)
        Base.metadata.create_all(bind=engine)
        session_factory = create_session_factory(self.db_url)

        with session_factory() as session:
            ensure_governance_seed(session, seed_demo=False, app_env="test")
            first_sync = sync_bengaluru_registry(session)
            session.commit()

            self.assertEqual(first_sync["corporations_synced"], 5)
            self.assertEqual(first_sync["wards_synced"], 369)
            self.assertEqual(first_sync["wards_updated"], 0)

            second_sync = sync_bengaluru_registry(session)
            session.commit()
            self.assertEqual(second_sync["wards_inserted"], 0)
            self.assertEqual(second_sync["wards_updated"], 0)

            rows = session.execute(
                select(Organization.code, func.count(Ward.ward_id))
                .join(Ward, Organization.org_id == Ward.org_id)
                .group_by(Organization.code)
            ).all()
            counts = {str(code): int(cnt) for code, cnt in rows}
            self.assertEqual(counts, EXPECTED_CORP_COUNTS)
            self.assertEqual(sum(counts.values()), 369)

            null_kn = session.scalar(
                select(func.count(Ward.ward_id)).where(
                    (Ward.name_kn == "") | (Ward.geom.is_(None))
                )
            )
            self.assertEqual(null_kn, 0)

    def test_jurisdiction_api_endpoints_and_readyz(self) -> None:
        settings = Settings(
            app_env="test",
            database_url=self.db_url,
            upload_dir=self.temp_path / "uploads",
            seed_demo_data=False,
            auth_secret="JurisdictionSuiteAuthSecret!2026!LongKey",
            mfa_encryption_key="JurisdictionSuiteMfaSecret!2026!LongKey",
        )
        app = create_app(settings)
        with TestClient(app) as client:
            ready = client.get("/readyz")
            self.assertEqual(ready.status_code, 200)
            ready_body = ready.json()
            self.assertEqual(ready_body["status"], "ready")
            self.assertEqual(ready_body["jurisdiction_data"], "ok")
            self.assertEqual(ready_body["official_wards"], 369)
            self.assertEqual(ready_body["dataset_version"], "gba-2025-delimitation-v1")

            corps_resp = client.get("/api/v1/jurisdictions/corporations")
            self.assertEqual(corps_resp.status_code, 200)
            corps_body = corps_resp.json()
            self.assertEqual(corps_body["total_official_wards"], 369)
            self.assertEqual(corps_body["total_ingested_wards"], 369)
            self.assertEqual(corps_body["gba"]["code"], "GBA")
            self.assertEqual(corps_body["gba"]["helpline"], "1533")
            actual_corps = {
                c["code"]: (c["official_ward_count"], c["ingested_ward_count"], c["polygon_loaded"])
                for c in corps_body["corporations"]
            }
            self.assertEqual(
                actual_corps,
                {code: (cnt, cnt, True) for code, cnt in EXPECTED_CORP_COUNTS.items()},
            )

            west_page = client.get("/api/v1/jurisdictions/wards?corporation_code=WEST&limit=25&offset=0")
            self.assertEqual(west_page.status_code, 200)
            west_body = west_page.json()
            self.assertEqual(west_body["total"], 112)
            self.assertEqual(west_body["polygons_loaded"], 112)
            self.assertEqual(len(west_body["items"]), 25)
            self.assertTrue(all(item["corporation_code"] == "WEST" for item in west_body["items"]))
            self.assertTrue(all(item["polygon_loaded"] for item in west_body["items"]))
            first_bbox = west_body["items"][0]["bbox"]
            self.assertLess(first_bbox["min_lat"], first_bbox["max_lat"])
            self.assertLess(first_bbox["min_lon"], first_bbox["max_lon"])

            kn_search = client.get("/api/v1/jurisdictions/wards?q=ವಿನಾಯಕ")
            self.assertEqual(kn_search.status_code, 200)
            kn_body = kn_search.json()
            self.assertGreaterEqual(kn_body["total"], 1)
            self.assertTrue(any(item["name_en"] == "Vinayaka Layout" for item in kn_body["items"]))

            bad_corp = client.get("/api/v1/jurisdictions/wards?corporation_code=INVALID")
            self.assertEqual(bad_corp.status_code, 400)

            agencies_resp = client.get("/api/v1/jurisdictions/agencies")
            self.assertEqual(agencies_resp.status_code, 200)
            agencies_by_code = {a["agency_code"]: a for a in agencies_resp.json()["agencies"]}
            self.assertEqual(
                set(agencies_by_code.keys()),
                {"GBA_CORP", "BWSSB", "BESCOM", "BDA", "BTP", "KSPCB", "SAKALA", "BSWML"},
            )
            self.assertEqual(agencies_by_code["GBA_CORP"]["helpline"], "1533")
            self.assertEqual(agencies_by_code["BWSSB"]["helpline"], "1916")
            self.assertEqual(agencies_by_code["BESCOM"]["helpline"], "1912")
            self.assertEqual(agencies_by_code["BTP"]["helpline"], "1073")
            self.assertEqual(agencies_by_code["KSPCB"]["helpline"], "080-25589112")
            self.assertEqual(agencies_by_code["SAKALA"]["helpline"], "1902")
