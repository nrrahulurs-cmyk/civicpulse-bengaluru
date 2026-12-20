import os
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from io import StringIO
from pathlib import Path

from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from alembic import command
from alembic.config import Config
from app.db.base import create_session_factory
from app.db.migrate_legacy import migrate_legacy_sqlite
from app.db.models import (
    AiEvaluation,
    Asset,
    Assignment,
    Attachment,
    AuditEvent,
    Citizen,
    Grievance,
    Notification,
    Officer,
    Organization,
    Permission,
    RetentionPolicy,
    RolePermission,
    SlaPolicy,
    UserSession,
    WorkOrder,
)
from app.db.rbac_seed import ensure_rbac_permissions
from app.db.retention import ensure_retention_policies, run_retention_sweep
from app.db.rls import (
    ALL_RLS_TABLES,
    apply_rls_context,
    build_rls_statements,
    scope_query_by_context,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent


class DatabaseMigrationsAndRLSTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.target_db_path = self.temp_path / "target_civicpulse.db"
        self.target_url = f"sqlite:///{self.target_db_path}"

    def tearDown(self):
        os.environ.pop("ALEMBIC_DATABASE_URL", None)
        self.temp_dir.cleanup()

    def _alembic_cfg(self) -> Config:
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        cfg.set_main_option("sqlalchemy.url", self.target_url)
        return cfg

    def test_alembic_upgrade_downgrade_and_reupgrade(self):
        os.environ["ALEMBIC_DATABASE_URL"] = self.target_url
        cfg = self._alembic_cfg()

        command.upgrade(cfg, "head")
        session_factory = create_session_factory(self.target_url)
        with session_factory() as session:
            inspector = inspect(session.get_bind())
            tables = set(inspector.get_table_names())

        expected_tables = {
            "organizations",
            "jurisdictions",
            "wards",
            "citizens",
            "officers",
            "permissions",
            "role_permissions",
            "user_sessions",
            "assets",
            "sla_policies",
            "grievances",
            "attachments",
            "assignments",
            "work_orders",
            "appeals",
            "notifications",
            "ai_evaluations",
            "audit_events",
            "retention_policies",
            "whatsapp_sessions",
            "whatsapp_messages",
            "whatsapp_webhook_events",
        }
        self.assertTrue(expected_tables.issubset(tables))

        command.downgrade(cfg, "base")
        with session_factory() as session:
            tables_after_down = set(inspect(session.get_bind()).get_table_names())
        self.assertEqual(tables_after_down - {"alembic_version"}, set())

        command.upgrade(cfg, "head")

    def test_postgresql_offline_ddl_includes_postgis_pgvector_and_rls(self):
        os.environ["ALEMBIC_DATABASE_URL"] = "postgresql+psycopg://user:pass@localhost:5432/civic"
        buf = StringIO()
        cfg = self._alembic_cfg()
        with redirect_stdout(buf):
            command.upgrade(cfg, "head", sql=True)
        sql_text = buf.getvalue()

        self.assertIn("CREATE EXTENSION IF NOT EXISTS postgis", sql_text)
        self.assertIn("CREATE EXTENSION IF NOT EXISTS vector", sql_text)
        self.assertIn("geometry(MULTIPOLYGON,4326)", sql_text)
        self.assertIn("geometry(POINT,4326)", sql_text)
        self.assertIn("vector(384)", sql_text.lower())
        self.assertIn("USING GIST", sql_text)
        self.assertIn("USING hnsw", sql_text)
        for tbl in ALL_RLS_TABLES:
            self.assertIn(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY", sql_text)
            self.assertIn(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY", sql_text)
        self.assertGreaterEqual(len(build_rls_statements()), len(ALL_RLS_TABLES) * 4)

    def test_legacy_sqlite_migration_preserves_data_and_is_idempotent(self):
        legacy_db = BACKEND_DIR / "grievance.db"
        self.assertTrue(legacy_db.exists())

        src = sqlite3.connect(legacy_db)
        src_citizens = src.execute("SELECT COUNT(*) FROM citizens").fetchone()[0]
        src_officers = src.execute("SELECT COUNT(*) FROM officers").fetchone()[0]
        src_grievances = src.execute("SELECT COUNT(*) FROM grievances").fetchone()[0]
        src_notifications = src.execute("SELECT COUNT(*) FROM notifications").fetchone()[0]
        src.close()

        os.environ["ALEMBIC_DATABASE_URL"] = self.target_url
        command.upgrade(self._alembic_cfg(), "head")

        first = migrate_legacy_sqlite(legacy_db, self.target_url)
        self.assertEqual(first["citizens"], src_citizens)
        self.assertEqual(first["officers"], src_officers)
        self.assertEqual(first["grievances"], src_grievances)
        self.assertEqual(first["notifications"], src_notifications)

        second = migrate_legacy_sqlite(legacy_db, self.target_url)
        self.assertEqual(second["citizens"], 0)
        self.assertEqual(second["officers"], 0)
        self.assertEqual(second["grievances"], 0)

        session_factory = create_session_factory(self.target_url)
        with session_factory() as session:
            self.assertEqual(len(list(session.scalars(select(Organization)))), 9)
            self.assertEqual(len(list(session.scalars(select(Grievance)))), src_grievances)
            self.assertEqual(len(list(session.scalars(select(AiEvaluation)))), src_grievances)
            self.assertEqual(len(list(session.scalars(select(Notification)))), src_notifications)
            self.assertGreaterEqual(len(list(session.scalars(select(AuditEvent)))), 1)
            self.assertGreaterEqual(len(list(session.scalars(select(RetentionPolicy)))), 4)
            self.assertEqual(len(list(session.scalars(select(Permission)))), 13)
            self.assertGreaterEqual(len(list(session.scalars(select(RolePermission)))), 40)

    def test_transactional_integrity_rollback_and_rbac_seed_idempotency(self):
        os.environ["ALEMBIC_DATABASE_URL"] = self.target_url
        command.upgrade(self._alembic_cfg(), "head")
        session_factory = create_session_factory(self.target_url)

        with session_factory() as session:
            first = ensure_rbac_permissions(session)
            second = ensure_rbac_permissions(session)
            self.assertEqual(first["permissions"], 13)
            self.assertEqual(second["new_mappings"], 0)
            session.commit()

        # Verify atomic rollback leaves zero partial writes on failure
        with session_factory() as session:
            org = Organization(
                code="ROLLBACK-ORG",
                org_type="corporation",
                name_en="Rollback Corp",
                name_kn="ರೋಲ್‌ಬ್ಯಾಕ್",
            )
            session.add(org)
            session.flush()
            try:
                session.add(
                    Citizen(
                        name="Atomicity Test",
                        email="atom@example.com",
                        phone="9000000099",
                        password_hash="hash",
                    )
                )
                session.flush()
                raise RuntimeError("Simulated mid-transaction failure")
            except RuntimeError:
                session.rollback()

        with session_factory() as session:
            self.assertIsNone(
                session.scalar(select(Organization).where(Organization.code == "ROLLBACK-ORG"))
            )
            self.assertIsNone(
                session.scalar(select(Citizen).where(Citizen.email == "atom@example.com"))
            )

    def test_cross_organization_isolation_constraints_and_retention(self):
        os.environ["ALEMBIC_DATABASE_URL"] = self.target_url
        command.upgrade(self._alembic_cfg(), "head")
        session_factory = create_session_factory(self.target_url)

        with session_factory() as session:
            org_west = Organization(
                code="WEST",
                org_type="corporation",
                name_en="Bengaluru West City Corporation",
                name_kn="ಬೆಂಗಳೂರು ಪಶ್ಚಿಮ ನಗರ ಪಾಲಿಕೆ",
            )
            org_north = Organization(
                code="NORTH",
                org_type="corporation",
                name_en="Bengaluru North City Corporation",
                name_kn="ಬೆಂಗಳೂರು ಉತ್ತರ ನಗರ ಪಾಲಿಕೆ",
            )
            session.add_all([org_west, org_north])
            session.flush()

            c1 = Citizen(
                name="Citizen A",
                email="cit_a@example.com",
                phone="9000000001",
                password_hash="hash1",
            )
            c2 = Citizen(
                name="Citizen B",
                email="cit_b@example.com",
                phone="9000000002",
                password_hash="hash2",
            )
            session.add_all([c1, c2])
            session.flush()

            o_west = Officer(
                org_id=org_west.org_id,
                role_code="ward_officer",
                employee_code="EMP-W-1",
                name="West Officer",
                email="west_off@example.com",
                password_hash="hash",
            )
            session.add(o_west)
            session.flush()

            g_west = Grievance(
                tracking_code="CP-BLR-W-1",
                citizen_id=c1.citizen_id,
                org_id=org_west.org_id,
                category_code="roads",
                title="West road pothole",
                description="Deep pothole",
                location_text="Rajajinagar",
                embedding=[0.1] * 384,
                priority="High",
                priority_reason="Hazard",
                status="Submitted",
            )
            g_north = Grievance(
                tracking_code="CP-BLR-N-1",
                citizen_id=c2.citizen_id,
                org_id=org_north.org_id,
                category_code="roads",
                title="North road pothole",
                description="Deep pothole",
                location_text="Yelahanka",
                embedding=[0.2] * 384,
                priority="Medium",
                priority_reason="Routine",
                status="Submitted",
            )
            session.add_all([g_west, g_north])
            session.flush()

            session.add_all(
                [
                    Assignment(
                        grievance_id=g_west.grievance_id,
                        org_id=org_west.org_id,
                        assigned_officer_id=o_west.officer_id,
                        assignment_role="ward_officer",
                    ),
                    WorkOrder(
                        grievance_id=g_west.grievance_id,
                        org_id=org_west.org_id,
                        assigned_field_officer_id=o_west.officer_id,
                        title="Patch asphalt",
                        instructions="Cold mix repair",
                    ),
                    Asset(
                        org_id=org_north.org_id,
                        asset_code="BLR-N-SL-001",
                        asset_type="streetlight",
                        name_en="Yelahanka LED Pole 1",
                        name_kn="ಯಲಹಂಕ ದೀಪ 1",
                    ),
                ]
            )
            session.commit()

            # Cross-organization isolation checks
            apply_rls_context(
                session, role="ward_officer", user_id=o_west.officer_id, org_id=org_west.org_id
            )
            west_grievances = list(
                session.scalars(scope_query_by_context(select(Grievance), Grievance, session))
            )
            self.assertEqual([g.tracking_code for g in west_grievances], ["CP-BLR-W-1"])
            west_assets = list(
                session.scalars(scope_query_by_context(select(Asset), Asset, session))
            )
            self.assertEqual(west_assets, [])

            # Citizen isolation check
            apply_rls_context(session, role="citizen", user_id=c2.citizen_id)
            c2_grievances = list(
                session.scalars(scope_query_by_context(select(Grievance), Grievance, session))
            )
            self.assertEqual([g.tracking_code for g in c2_grievances], ["CP-BLR-N-1"])

            # GBA Admin / Auditor metropolitan access check
            apply_rls_context(session, role="auditor", user_id=99)
            all_grievances = list(
                session.scalars(scope_query_by_context(select(Grievance), Grievance, session))
            )
            self.assertEqual(len(all_grievances), 2)

            # Check constraint enforcement
            with self.assertRaises(IntegrityError):
                session.add(
                    SlaPolicy(
                        org_id=org_west.org_id,
                        category_code="roads",
                        priority="High",
                        sla_hours=0,
                        escalation_l1_hours=0,
                        escalation_l2_hours=0,
                    )
                )
                session.flush()
            session.rollback()

            # Retention sweep test
            ensure_retention_policies(session)
            old_ts = datetime.now(UTC) - timedelta(days=400)
            session.add(
                UserSession(
                    session_id="expired-sess-1",
                    subject_type="citizen",
                    subject_id=c1.citizen_id,
                    refresh_token_hash="rhash",
                    csrf_token_hash="chash",
                    expires_at=old_ts,
                )
            )
            session.add(
                Notification(
                    recipient_type="citizen",
                    citizen_id=c1.citizen_id,
                    grievance_id=g_west.grievance_id,
                    title_en="Old read alert",
                    message_en="Done",
                    is_read=True,
                    created_at=old_ts,
                )
            )
            session.add(
                Attachment(
                    grievance_id=g_west.grievance_id,
                    org_id=org_west.org_id,
                    uploaded_by_type="citizen",
                    uploaded_by_id=c1.citizen_id,
                    stage="submission",
                    storage_path="grievances/sample.jpg",
                    mime_type="image/jpeg",
                    byte_size=123,
                    sha256_checksum="abc",
                    exif_stripped=True,
                    retention_until=old_ts,
                )
            )
            session.commit()

            sweep = run_retention_sweep(session)
            self.assertEqual(sweep["purged_sessions"], 1)
            self.assertEqual(sweep["purged_notifications"], 1)
            self.assertEqual(sweep["attachments_due_for_archive"], 1)


if __name__ == "__main__":
    unittest.main()
