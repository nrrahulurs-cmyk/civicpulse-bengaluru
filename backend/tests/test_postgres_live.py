"""Live PostgreSQL 16 + PostGIS + pgvector + Row-Level Security integration tests."""

from __future__ import annotations

import os
import unittest

import psycopg
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError

from app.db.base import build_engine, create_session_factory
from app.db.models import Citizen, Grievance, Organization
from app.db.rls import apply_rls_context

PG_URL = os.getenv(
    "LIVE_PG_URL",
    "postgresql+psycopg://civicpulse:civicpulse_dev_change_me@127.0.0.1:5432/civicpulse",
)


def _pg_reachable() -> bool:
    raw = PG_URL.replace("postgresql+psycopg://", "postgresql://")
    try:
        with psycopg.connect(raw, connect_timeout=2):
            return True
    except Exception:
        return False


@unittest.skipUnless(_pg_reachable(), "Live PostgreSQL server not reachable")
class LivePostgreSQLIntegrationTest(unittest.TestCase):
    def test_postgis_and_pgvector_queries_on_live_postgres(self):
        engine = build_engine(PG_URL)
        with engine.connect() as conn:
            postgis_ver = conn.execute(text("SELECT PostGIS_Version()")).scalar_one()
            vec_ext = conn.execute(
                text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            ).scalar_one()
            dist_m = conn.execute(
                text(
                    "SELECT ST_Distance("
                    "ST_GeogFromText('SRID=4326;POINT(77.5946 12.9716)'), "
                    "ST_GeogFromText('SRID=4326;POINT(77.6412 12.9784)')"
                    ")"
                )
            ).scalar_one()
            cos_dist = conn.execute(
                text("SELECT '[1,0,0]'::vector <=> '[0.8,0.6,0]'::vector")
            ).scalar_one()

        self.assertIn("3.", str(postgis_ver))
        self.assertTrue(str(vec_ext).startswith("1.") or str(vec_ext).startswith("0."))
        self.assertGreater(float(dist_m), 4000.0)
        self.assertLess(float(dist_m), 6000.0)
        self.assertAlmostEqual(float(cos_dist), 0.2, places=4)

    def test_live_postgresql_rls_enforces_cross_organization_isolation(self):
        session_factory = create_session_factory(PG_URL)

        with session_factory() as setup_sess:
            west = setup_sess.scalar(select(Organization).where(Organization.code == "WEST"))
            north = setup_sess.scalar(select(Organization).where(Organization.code == "NORTH"))
            citizen = setup_sess.scalar(select(Citizen).limit(1))
            assert west is not None and north is not None and citizen is not None

            # Seed temporary grievances in WEST and NORTH if needed for isolation verification
            g_west = Grievance(
                tracking_code="CP-RLS-TEST-WEST",
                citizen_id=citizen.citizen_id,
                org_id=west.org_id,
                category_code="roads",
                title="RLS West Check",
                description="Temp RLS test",
                location_text="Rajajinagar",
                priority="Low",
                priority_reason="Test",
                status="Submitted",
                is_demo=True,
            )
            g_north = Grievance(
                tracking_code="CP-RLS-TEST-NORTH",
                citizen_id=citizen.citizen_id,
                org_id=north.org_id,
                category_code="roads",
                title="RLS North Check",
                description="Temp RLS test",
                location_text="Yelahanka",
                priority="Low",
                priority_reason="Test",
                status="Submitted",
                is_demo=True,
            )
            setup_sess.add_all([g_west, g_north])
            setup_sess.commit()
            west_gid = g_west.grievance_id
            north_gid = g_north.grievance_id
            west_org_id = west.org_id
            north_org_id = north.org_id
            cit_id = citizen.citizen_id

        try:
            # Verify NOBYPASSRLS enforcement under role civicpulse_app
            with session_factory() as west_sess:
                west_sess.execute(text("SET LOCAL ROLE civicpulse_app"))
                apply_rls_context(west_sess, role="ward_officer", user_id=10, org_id=west_org_id)
                visible_codes = {
                    row.tracking_code for row in west_sess.scalars(select(Grievance)).all()
                }
                self.assertIn("CP-RLS-TEST-WEST", visible_codes)
                self.assertNotIn("CP-RLS-TEST-NORTH", visible_codes)

                # Cross-organization write must be rejected by PostgreSQL WITH CHECK RLS policy
                with self.assertRaises(ProgrammingError):
                    west_sess.add(
                        Grievance(
                            tracking_code="CP-RLS-ILLEGAL-WRITE",
                            citizen_id=cit_id,
                            org_id=north_org_id,
                            category_code="roads",
                            title="Cross-org breach attempt",
                            description="Should fail RLS",
                            location_text="Yelahanka",
                            priority="Low",
                            priority_reason="Test",
                            status="Submitted",
                        )
                    )
                    west_sess.flush()
                west_sess.rollback()

            with session_factory() as cit_sess:
                cit_sess.execute(text("SET LOCAL ROLE civicpulse_app"))
                apply_rls_context(cit_sess, role="citizen", user_id=cit_id)
                cit_codes = {
                    row.tracking_code for row in cit_sess.scalars(select(Grievance)).all()
                }
                self.assertIn("CP-RLS-TEST-WEST", cit_codes)
                self.assertIn("CP-RLS-TEST-NORTH", cit_codes)

            with session_factory() as wrong_cit_sess:
                wrong_cit_sess.execute(text("SET LOCAL ROLE civicpulse_app"))
                apply_rls_context(wrong_cit_sess, role="citizen", user_id=999999)
                self.assertEqual(list(wrong_cit_sess.scalars(select(Grievance)).all()), [])
        finally:
            with session_factory() as cleanup_sess:
                for gid in (west_gid, north_gid):
                    row = cleanup_sess.get(Grievance, gid)
                    if row is not None:
                        cleanup_sess.delete(row)
                cleanup_sess.commit()


if __name__ == "__main__":
    unittest.main()
