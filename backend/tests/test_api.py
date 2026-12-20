import tempfile
import unittest
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

import routers.grievances as grievances_module
from app.auth.mfa import compute_totp, encrypt_mfa_secret, generate_totp_secret
from app.auth.passwords import hash_password
from app.core.config import Settings
from app.db.base import build_engine, create_session_factory
from app.db.models import Jurisdiction, Officer, Organization
from app.factory import create_app


class GrievanceSystemAPITest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        temp_path = Path(self.temp_dir.name)
        self.db_url = f"sqlite:///{temp_path / 'test_grievance.db'}"
        self.orig_upload_dir = grievances_module.UPLOAD_GRIEVANCES_DIR
        grievances_module.UPLOAD_GRIEVANCES_DIR = temp_path / "uploads" / "grievances"

        self.settings = Settings(
            app_env="test",
            database_url=self.db_url,
            upload_dir=temp_path / "uploads",
            seed_demo_data=False,
            auth_secret="TestAuthSecretKeyForCivicPulse!2026",
            mfa_encryption_key="TestMfaKeyForCivicPulseBengaluru!2026",
            auth_rate_limit_max=200,
        )
        app = create_app(self.settings)
        self.app = app
        self.client_ctx = TestClient(app)
        self.client = self.client_ctx.__enter__()

        self.admin_totp_secret = generate_totp_secret()
        session_factory = create_session_factory(self.db_url)
        with session_factory() as session:
            orgs = {
                org.code: org
                for org in session.scalars(select(Organization)).all()
            }
            jurs = {
                j.org_id: j.jurisdiction_id
                for j in session.scalars(select(Jurisdiction)).all()
            }
            now = datetime.now(UTC)
            session.add_all(
                [
                    Officer(
                        org_id=orgs["GBA"].org_id,
                        jurisdiction_id=jurs.get(orgs["GBA"].org_id),
                        role_code="gba_admin",
                        employee_code="TST-GBA-01",
                        name="GBA Nodal Administrator",
                        email="gba.admin@civicpulse.example",
                        password_hash=hash_password("GbaAdminStrong!2026"),
                        is_active=True,
                        mfa_enabled=True,
                        mfa_secret_encrypted=encrypt_mfa_secret(
                            self.admin_totp_secret, self.settings
                        ),
                        mfa_enrolled_at=now,
                    ),
                    Officer(
                        org_id=orgs["CENTRAL"].org_id,
                        jurisdiction_id=jurs.get(orgs["CENTRAL"].org_id),
                        role_code="dept_officer",
                        employee_code="TST-CEN-01",
                        name="Central Works Officer",
                        email="central.roads@civicpulse.example",
                        password_hash=hash_password("CentralOfficer!2026"),
                        is_active=True,
                    ),
                    Officer(
                        org_id=orgs["BWSSB"].org_id,
                        jurisdiction_id=jurs.get(orgs["BWSSB"].org_id),
                        role_code="dept_officer",
                        employee_code="TST-BWSSB-01",
                        name="BWSSB Water Officer",
                        email="bwssb.water@civicpulse.example",
                        password_hash=hash_password("BwssbOfficer!2026"),
                        is_active=True,
                    ),
                ]
            )
            session.commit()

    def tearDown(self):
        self.client_ctx.__exit__(None, None, None)
        build_engine(self.db_url).dispose()
        grievances_module.UPLOAD_GRIEVANCES_DIR = self.orig_upload_dir
        self.temp_dir.cleanup()

    def test_end_to_end_citizen_and_mfa_officer_workflow(self):
        home_res = self.client.get("/")
        self.assertEqual(home_res.status_code, 200)
        self.assertEqual(
            home_res.json()["message"], "Smart Public Grievance System is running!"
        )

        # Unauthenticated grievance submission & reads are rejected (401)
        self.assertEqual(self.client.get("/grievances/my/1").status_code, 401)
        self.assertEqual(self.client.get("/grievances/track/1").status_code, 401)
        self.assertEqual(
            self.client.post("/ai/classify", json={"complaint_text": "Water leak"}).status_code,
            401,
        )

        reg_res = self.client.post(
            "/auth/register",
            json={
                "name": "Asha Rao",
                "email": "asha@example.com",
                "phone": "9988776655",
                "password": "BengaluruCivic!2026",
            },
        )
        self.assertEqual(reg_res.status_code, 201)
        citizen_id = reg_res.json()["citizen_id"]

        login_res = self.client.post(
            "/auth/login",
            json={"email": "asha@example.com", "password": "BengaluruCivic!2026"},
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertEqual(login_res.json()["citizen_id"], citizen_id)
        cit_headers = {
            "Authorization": f"Bearer {login_res.json()['access_token']}",
        }

        ai_res = self.client.post(
            "/ai/classify",
            headers=cit_headers,
            json={
                "complaint_text": "Burst water pipe\nA major burst water pipe is flooding the road."
            },
        )
        self.assertEqual(ai_res.status_code, 200)
        self.assertEqual(ai_res.json()["predicted_category"], "water")

        submit_res = self.client.post(
            "/grievances/submit",
            headers=cit_headers,
            data={
                "title": "Burst water pipe",
                "category": ai_res.json()["predicted_category"],
                "location": "Indiranagar, Bengaluru",
                "description": "A major burst water pipe is flooding the road.",
            },
        )
        self.assertEqual(submit_res.status_code, 201)
        submit_body = submit_res.json()
        self.assertEqual(submit_body["priority"], "High")
        grievance_id = submit_body["grievance_id"]

        stats_res = self.client.get(f"/grievances/stats/{citizen_id}", headers=cit_headers)
        self.assertEqual(stats_res.status_code, 200)
        self.assertEqual(
            stats_res.json(),
            {"total_grievances": 1, "pending": 1, "resolved": 0, "notifications": 1},
        )

        my_res = self.client.get(f"/grievances/my/{citizen_id}", headers=cit_headers)
        self.assertEqual(my_res.status_code, 200)
        self.assertEqual(len(my_res.json()["grievances"]), 1)

        track_res = self.client.get(f"/grievances/track/{grievance_id}", headers=cit_headers)
        self.assertEqual(track_res.status_code, 200)
        self.assertEqual(track_res.json()["citizen_id"], citizen_id)
        self.assertEqual(track_res.json()["status"], "Submitted")

        unauth_officer = TestClient(self.app).get("/grievances/officer/my-grievances")
        self.assertEqual(unauth_officer.status_code, 401)
        # Citizen attempting officer endpoint receives 403
        self.assertEqual(
            self.client.get("/grievances/officer/my-grievances", headers=cit_headers).status_code,
            403,
        )

        # Admin login without MFA yields ERR_MFA_REQUIRED challenge
        admin_step1 = self.client.post(
            "/auth/officer-login",
            json={
                "email": "gba.admin@civicpulse.example",
                "password": "GbaAdminStrong!2026",
            },
        )
        self.assertEqual(admin_step1.status_code, 403)
        self.assertTrue(admin_step1.json()["mfa_required"])

        mfa_verify = self.client.post(
            "/api/v1/auth/mfa/challenge",
            json={
                "challenge_token": admin_step1.json()["challenge_token"],
                "totp_code": compute_totp(self.admin_totp_secret),
            },
        )
        self.assertEqual(mfa_verify.status_code, 200)
        officer_headers = {
            "Authorization": f"Bearer {mfa_verify.json()['access_token']}",
        }

        officer_list = self.client.get(
            "/grievances/officer/my-grievances", headers=officer_headers
        )
        self.assertEqual(officer_list.status_code, 200)
        self.assertGreaterEqual(officer_list.json()["statistics"]["total"], 1)

        detail_res = self.client.get(
            f"/grievances/officer/grievances/{grievance_id}",
            headers=officer_headers,
        )
        self.assertEqual(detail_res.status_code, 200)
        self.assertEqual(detail_res.json()["grievance"]["citizen_name"], "Asha Rao")

        skipped = self.client.put(
            f"/grievances/officer/grievances/{grievance_id}/status",
            headers=officer_headers,
            json={"status": "Resolved"},
        )
        self.assertEqual(skipped.status_code, 400)
        self.client.put(
            f"/grievances/officer/grievances/{grievance_id}/status",
            headers=officer_headers,
            json={"status": "Triaged"},
        ).raise_for_status()
        update_res = self.client.put(
            f"/grievances/officer/grievances/{grievance_id}/status",
            headers=officer_headers,
            json={"status": "In Progress"},
        )
        self.assertEqual(update_res.status_code, 200)
        self.assertEqual(update_res.json()["status"], "In Progress")

        notif_res = self.client.get(
            f"/grievances/notifications/{citizen_id}", headers=cit_headers
        )
        self.assertEqual(notif_res.status_code, 200)
        notifications = notif_res.json()["notifications"]
        self.assertEqual(len(notifications), 3)

        read_res = self.client.put(
            f"/grievances/notifications/read/{notifications[0]['notification_id']}",
            headers=cit_headers,
        )
        self.assertEqual(read_res.status_code, 200)

        stats_after = self.client.get(f"/grievances/stats/{citizen_id}", headers=cit_headers)
        self.assertEqual(stats_after.json()["notifications"], 2)

    def test_image_upload_and_department_scoping(self):
        reg_res = self.client.post(
            "/auth/register",
            json={
                "name": "Ravi Kumar",
                "email": "ravi@example.com",
                "phone": "9123456780",
                "password": "KaveriWater!2026",
            },
        )
        self.assertEqual(reg_res.status_code, 201)
        cit_headers = {"Authorization": f"Bearer {reg_res.json()['access_token']}"}

        photo = BytesIO()
        Image.new("RGB", (8, 8)).save(photo, format="PNG")
        submit_res = self.client.post(
            "/grievances/submit",
            headers=cit_headers,
            data={
                "title": "Large pothole on highway",
                "category": "roads",
                "location": "MG Road",
                "description": "Deep pothole causing traffic disruption.",
            },
            files={"image": ("road.png", photo.getvalue(), "image/png")},
        )
        self.assertEqual(submit_res.status_code, 201)
        grievance_id = submit_res.json()["grievance_id"]
        image_path = submit_res.json()["image_path"]
        self.assertTrue(image_path.startswith("grievances/"))
        self.assertTrue(
            (grievances_module.UPLOAD_GRIEVANCES_DIR / Path(image_path).name).exists()
        )

        # Unauthenticated upload fetch blocked (401); owner fetch succeeds (200)
        self.assertEqual(TestClient(self.app).get(f"/uploads/{image_path}").status_code, 401)
        self.assertEqual(
            self.client.get(f"/uploads/{image_path}", headers=cit_headers).status_code, 200
        )

        # Central officer can access this grievance; BWSSB officer receives 403.
        roads_login = self.client.post(
            "/auth/officer-login",
            json={"email": "central.roads@civicpulse.example", "password": "CentralOfficer!2026"},
        )
        self.assertEqual(roads_login.status_code, 200)
        roads_headers = {"Authorization": f"Bearer {roads_login.json()['access_token']}"}
        self.assertEqual(
            self.client.get(
                f"/grievances/officer/grievances/{grievance_id}",
                headers=roads_headers,
            ).status_code,
            200,
        )

        water_login = self.client.post(
            "/auth/officer-login",
            json={"email": "bwssb.water@civicpulse.example", "password": "BwssbOfficer!2026"},
        )
        self.assertEqual(water_login.status_code, 200)
        water_headers = {"Authorization": f"Bearer {water_login.json()['access_token']}"}
        self.assertEqual(
            self.client.get(
                f"/grievances/officer/grievances/{grievance_id}",
                headers=water_headers,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(f"/uploads/{image_path}", headers=water_headers).status_code,
            403,
        )


if __name__ == "__main__":
    unittest.main()
