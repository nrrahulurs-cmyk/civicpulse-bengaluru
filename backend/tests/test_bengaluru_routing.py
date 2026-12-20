"""TG-06 boundary resolution, roster gating, Telegram triage and transfers."""

from datetime import UTC, datetime
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from telegram_harness import TelegramHarness

from app.ai.civic_ai import TextReading
from app.db.models import (
    Assignment,
    AuditEvent,
    Citizen,
    Grievance,
    Officer,
    Organization,
    SlaPolicy,
    StaffScope,
)
from app.factory import create_app
from app.jurisdiction.routing import TRIAGE, choose_route, recommend_org
from app.messaging.transcriber import TranscriptResult
from app.services.grievance_service import create_grievance_record, resolve_ward_for_coordinates


class BengaluruRoutingTest(TelegramHarness):
    def test_a_corrected_pin_resolves_a_conflict_when_gps_arrived_first(self) -> None:
        self.agree()
        self.telegram.push(location={"latitude": 12.9279, "longitude": 77.6271})
        self.run_bot()
        self.telegram.push(text="A large pothole is blocking the street near Kengeri")
        self.run_bot()
        self.assertIn("different wards", self.telegram.sent[-1]["text"])
        self.telegram.push(location={"latitude": 12.9152, "longitude": 77.4827})
        self.run_bot()
        preview = self.telegram.sent[-1]["text"]
        self.assertIn("Location: Kengeri", preview)
        self.assertNotIn("Ward 28", preview)
        self.assertTrue(any(key.startswith("submit_grievance:") for key in self.telegram.buttons()))

    def test_conflicting_written_ward_and_pin_are_preserved_for_review(self) -> None:
        self.agree()
        self.telegram.push(text="A large pothole is blocking our street")
        self.run_bot()
        self.telegram.push(text="Kengeri")
        self.run_bot()
        self.telegram.push(location={"latitude": 12.9279, "longitude": 77.6271})
        self.run_bot()
        self.assertIn("different wards", self.telegram.sent[-1]["text"])
        self.assertFalse(any(key.startswith("submit_grievance:") for key in self.telegram.buttons()))
        self.telegram.push(text="Use this location")
        self.run_bot()
        self.telegram.tap(next(key for key in self.telegram.buttons() if key.startswith("submit_grievance:")))
        self.run_bot()
        with self.sessions() as db:
            complaint = db.scalars(select(Grievance)).one()
            self.assertEqual(complaint.routing_disposition, TRIAGE)
            self.assertIsNone(complaint.ward_id)
            self.assertIn("Kengeri", complaint.location_text)
            self.assertEqual((complaint.latitude, complaint.longitude), (12.9279, 77.6271))

    def test_transcript_and_ai_location_cannot_override_a_report_location(self) -> None:
        self.agree()
        self.telegram.push(voice={"file_id": "voice", "mime_type": "audio/wav"})
        with (
            patch("app.messaging.conversation.transcribe_media_file", return_value=TranscriptResult(
                "A large pothole is blocking the road near Whitefield", "en", "test", 2,
            )),
            patch("app.messaging.intake_extractor.read_text", return_value=TextReading(
                "Reported pothole", "Reported pothole", "roads", "Kengeri", (), "en", "test", 0,
            )),
        ):
            self.run_bot()
        self.assertNotIn("Whitefield", self.telegram.sent[-1]["text"])
        self.assertNotIn("Kengeri", self.telegram.sent[-1]["text"])
        self.telegram.push(location={"latitude": 12.9279, "longitude": 77.6271})
        self.run_bot()
        preview = self.telegram.sent[-1]["text"]
        self.assertIn("Location: Kormangala East", preview)
        self.assertNotIn("Location: Whitefield", preview)

    def test_landmark_without_matched_ward_files_only_after_confirmation(self) -> None:
        self.agree()
        self.telegram.push(text="There is a pothole blocking our street")
        self.run_bot()
        self.telegram.push(text="Unmarked community centre behind the bakery")
        self.run_bot()
        self.telegram.push(text="Use this location")
        self.run_bot()
        self.assertIn("Admin triage", self.telegram.sent[-1]["text"])
        with self.sessions() as db:
            self.assertIsNone(db.scalar(select(Grievance)))
        self.telegram.tap(next(key for key in self.telegram.buttons() if key.startswith("submit_grievance:")))
        self.run_bot()
        with self.sessions() as db:
            complaint = db.scalars(select(Grievance)).one()
            self.assertEqual(complaint.routing_disposition, TRIAGE)
            self.assertEqual(complaint.status, "Submitted")
            self.assertIsNone(complaint.sla_due_at)
            self.assertIsNone(complaint.ward_id)

    def test_unmatched_pin_can_be_registered_without_reentering_location(self) -> None:
        self.agree()
        self.telegram.push(text="There is a pothole blocking our street")
        self.run_bot()
        self.telegram.push(location={"latitude": 12.5, "longitude": 77.5})
        self.run_bot()
        self.telegram.push(text="Use this location")
        self.run_bot()
        self.assertIn("GPS pin saved", self.telegram.sent[-1]["text"])
        with self.sessions() as db:
            self.assertIsNone(db.scalar(select(Grievance)))
        self.telegram.tap(next(key for key in self.telegram.buttons() if key.startswith("submit_grievance:")))
        self.run_bot()
        with self.sessions() as db:
            complaint = db.scalars(select(Grievance)).one()
            self.assertEqual(complaint.routing_disposition, TRIAGE)
            self.assertIsNone(complaint.ward_id)
            self.assertEqual((complaint.latitude, complaint.longitude), (12.5, 77.5))

    def test_representative_points_and_responsibilities(self) -> None:
        with self.sessions() as db:
            for lat, lon, corp, number in (
                (12.9152, 77.4827, "WEST", 21), (13.1, 77.5963, "NORTH", 1),
                (12.9507, 77.5848, "CENTRAL", 40), (12.9698, 77.75, "EAST", 39),
                (12.9279, 77.6271, "SOUTH", 28),
            ):
                ward = resolve_ward_for_coordinates(db, latitude=lat, longitude=lon, require_unique=True)
                assert ward is not None
                self.assertEqual(ward.ward_number, number)
                organization = db.get(Organization, ward.org_id)
                assert organization is not None
                self.assertEqual(organization.code, corp)
                self.assertEqual(recommend_org("roads", "Pothole", ward, db), corp)
                self.assertEqual(recommend_org("waste_management", "Waste", ward, db), "BSWML")
                self.assertEqual(recommend_org("sanitation_drainage", "Sewer overflow", ward, db), "BWSSB")
                self.assertEqual(recommend_org("sanitation_drainage", "Blocked stormwater channel", ward, db), corp)
                self.assertIsNone(recommend_org("sanitation_drainage", "Blocked drain", ward, db))
                self.assertTrue(choose_route(db, ward=ward, category="roads", description="Pothole").unassigned)
            self.assertIsNone(resolve_ward_for_coordinates(db, latitude=28.6139, longitude=77.209, require_unique=True))

    def test_admin_transfer_requires_an_approved_scoped_officer(self) -> None:
        self.agree()
        self.telegram.push(text="Broken footpath slab on the street")
        self.run_bot()
        self.telegram.push(text="I can't share a location")
        self.run_bot()
        self.telegram.tap(next(key for key in self.telegram.buttons() if key.startswith("submit_grievance:")))
        self.run_bot()
        with TestClient(create_app(self.settings.model_copy(update={"telegram_bot_token": ""}))) as client:
            self.assertIn(client.get("/grievances/officer/routing-options?ward_id=1").status_code, (401, 403))
            self.sign_in_officer(client)
            with self.sessions() as db:
                case = db.scalars(select(Grievance)).one()
                admin = db.scalars(select(Officer).where(Officer.role_code == "gba_admin")).one()
                ward = resolve_ward_for_coordinates(db, latitude=12.9279, longitude=77.6271, require_unique=True)
                assert ward is not None
                office = db.get(Organization, ward.org_id)
                assert office is not None
                officer = Officer(
                    org_id=office.org_id, role_code="ward_officer", employee_code="TG06-OFFICER",
                    email="tg06-officer@example.invalid", name="Test Ward Officer", password_hash="unused-test-account",
                    ward_id=ward.ward_id, is_active=True, is_demo=False, approved_at=datetime.now(UTC),
                )
                db.add(officer)
                db.flush()
                db.add(StaffScope(
                    officer_id=officer.officer_id, role_code="ward_officer", org_id=office.org_id,
                    ward_id=ward.ward_id, jurisdiction_id=ward.jurisdiction_id, is_active=True,
                ))
                case_id, old_org, ward_id, officer_id = case.grievance_id, case.org_id, ward.ward_id, officer.officer_id
                grant_id, office_code, ward_org = admin.officer_id, office.code, office.org_id
                db.commit()
            path = f"/grievances/officer/grievances/{case_id}/routing"
            request = {
                "ward_id": ward_id, "organization_code": office_code, "officer_id": officer_id,
                "expected_org_id": old_org, "reason": "Confirmed location with the assigned municipal intake desk.",
            }
            self.assertEqual(client.post(path, json=request).status_code, 409)
            with self.sessions() as db:
                scope = db.scalars(select(StaffScope).where(StaffScope.officer_id == officer_id)).one()
                scope.granted_by_officer_id = grant_id
                db.add(SlaPolicy(
                    org_id=ward_org, category_code=case.category_code, priority=case.priority, sla_hours=36,
                    escalation_l1_hours=24, escalation_l2_hours=48, is_demo_baseline=False,
                ))
                db.commit()
            options = client.get(f"/grievances/officer/routing-options?ward_id={ward_id}").raise_for_status().json()
            self.assertIn(office_code, [item["code"] for item in options["organizations"]])
            corrected = client.post(path, json=request).raise_for_status().json()
            self.assertEqual(corrected["assigned_officer_id"], officer_id)
            self.assertEqual(client.post(path, json=request).status_code, 409)
        with self.sessions() as db:
            corrected_case = db.get(Grievance, case_id)
            assert corrected_case is not None
            case = corrected_case
            self.assertEqual(case.org_id, ward_org)
            self.assertIsNotNone(case.sla_due_at)
            self.assertEqual(db.scalars(select(Assignment)).one().assigned_officer_id, officer_id)
            self.assertIsNotNone(db.scalar(select(AuditEvent).where(AuditEvent.event_type == "GRIEVANCE_ROUTE_CORRECTED")))
            citizen = db.get(Citizen, case.citizen_id)
            assert citizen is not None
            needs_review = create_grievance_record(
                db, citizen=citizen, title=case.title, category=case.category_code, location="Koramangala",
                description=case.description, latitude=12.9279, longitude=77.6271,
                source_channel="telegram", enforce_authorized_routing=True, category_requires_review=True,
            )
            review_case = db.get(Grievance, needs_review["grievance_id"])
            assert review_case is not None
            self.assertEqual(review_case.routing_disposition, TRIAGE)
            self.assertEqual(review_case.ward_id, ward_id)
            self.assertIsNone(review_case.sla_due_at)
            self.assertIsNone(db.scalar(select(Assignment).where(Assignment.grievance_id == review_case.grievance_id)))
            automatically_routed = create_grievance_record(
                db, citizen=citizen, title=case.title, category=case.category_code, location="Koramangala",
                description=case.description, latitude=12.9279, longitude=77.6271,
                source_channel="telegram", enforce_authorized_routing=True,
            )
            self.assertEqual(automatically_routed["organization_code"], office_code)
            self.assertIsNotNone(automatically_routed["sla_due_at"])
            auto_assignment = db.scalar(select(Assignment).where(
                Assignment.grievance_id == automatically_routed["grievance_id"],
            ))
            assert auto_assignment is not None
            self.assertEqual(auto_assignment.assigned_officer_id, officer_id)
