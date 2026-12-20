"""TG-03: one set of status and reopening rules for officers, the web and Telegram."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import ProgrammingError
from telegram_harness import TelegramHarness, move

from alembic import command
from alembic.config import Config
from app.auth.passwords import hash_password
from app.db.base import build_engine, create_session_factory
from app.db.models import (
    Appeal,
    Assignment,
    Citizen,
    Grievance,
    GrievanceStatusHistory,
    Notification,
    Officer,
    Organization,
)
from app.factory import create_app
from app.services.grievance_service import reopen_grievance_by_citizen
from app.services.grievance_workflow import STATUSES, TRANSITIONS, GrievanceServiceError

BACKEND_DIR = Path(__file__).resolve().parent.parent
PG_URL = os.getenv(
    "LIVE_PG_URL", "postgresql+psycopg://civicpulse:civicpulse_dev_change_me@127.0.0.1:5432/civicpulse"
)
REASON = "The problem was not fixed at all"


def _pg_reachable() -> bool:
    try:
        with psycopg.connect(PG_URL.replace("+psycopg", ""), connect_timeout=2):
            return True
    except Exception:
        return False


def _alembic(url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", url)
    return config


class GrievanceWorkflowTest(TelegramHarness):
    def portal(self) -> TestClient:
        return TestClient(create_app(self.settings.model_copy(update={"telegram_bot_token": ""})))

    def set_row(self, grievance_id: int, **values: Any) -> None:
        with self.sessions() as db:
            row = db.get(Grievance, grievance_id)
            for name, value in values.items():
                setattr(row, name, value)
            db.commit()

    def row(self, grievance_id: int) -> Grievance:
        with self.sessions() as db:
            row = db.get(Grievance, grievance_id)
            assert row is not None
            return row

    def citizen(self, client: TestClient, name: str) -> dict[str, str]:
        account = client.post("/auth/register", json={
            "name": name, "email": f"{name.lower()}@civicpulse.example", "phone": "9880112233",
            "password": "CivicPortal!2026Pass", "preferred_lang": "en",
        }).raise_for_status().json()
        client.cookies.clear()
        return {"Authorization": f"Bearer {account['access_token']}"}

    def file_on_web(self, client: TestClient, citizen: dict[str, str]) -> int:
        return int(client.post("/grievances/submit", headers=citizen, data={
            "title": "Broken street light", "category": "street_lights", "location": "Koramangala",
            "description": "The street light near the park has been broken for a week",
        }).raise_for_status().json()["grievance_id"])

    def officer(self, client: TestClient, role: str, org_id: int) -> tuple[int, dict[str, str]]:
        email, password = f"{role}@civicpulse.example", "WorkflowOfficer!2026"
        with self.sessions() as db:
            row = Officer(employee_code=role, name=role, email=email, password_hash=hash_password(password),
                          role_code=role, org_id=org_id)
            db.add(row)
            db.commit()
            officer_id = row.officer_id
        token = client.post("/api/v1/auth/staff-login", json={"email": email, "password": password})
        client.cookies.clear()
        return officer_id, {"Authorization": f"Bearer {token.raise_for_status().json()['access_token']}"}

    def test_every_status_change_outside_the_table_is_refused(self) -> None:
        with self.portal() as client:
            grievance_id = self.file_on_web(client, self.citizen(client, "Meera"))
            self.sign_in_officer(client)
            path = f"/grievances/officer/grievances/{grievance_id}"
            for current in sorted(STATUSES):
                self.set_row(grievance_id, status=current)
                offered = client.get(path).raise_for_status().json()["next_statuses"]
                self.assertEqual(offered, [name for name in TRANSITIONS[current] if name != "Assigned"], current)
                for target in sorted(STATUSES - {current}):
                    self.set_row(grievance_id, status=current)
                    answer = client.put(
                        f"{path}/status", json={"status": target, "remark": "A reason that is long enough"})
                    expected = 403 if target == "Reopened" else 200 if target in offered else 400
                    with self.subTest(current=current, target=target):
                        self.assertEqual(answer.status_code, expected, answer.text)
                        self.assertEqual(
                            self.row(grievance_id).status, target if expected == 200 else current)
            self.assertEqual(client.put(f"{path}/status", json={"status": "Closed"}).status_code, 400)

    def test_rejection_needs_a_reason_that_reaches_the_citizen(self) -> None:
        grievance = self.file_complaint()
        self.telegram.tap("enable_status_updates")
        self.run_bot()
        why = "This road belongs to a private layout."
        with self.portal() as client:
            # The fake bot sends what the portal queues, so this copy of the portal may queue replies.
            client.app.state.settings = self.settings  # type: ignore[attr-defined]
            self.sign_in_officer(client)
            path = f"/grievances/officer/grievances/{grievance.grievance_id}/status"
            move(client, grievance.grievance_id, "Triaged")
            for remark in ("", "Too short", " " * 40):
                self.assertEqual(
                    client.put(path, json={"status": "Rejected", "remark": remark}).status_code, 400)
            self.assertEqual(
                client.put(path, json={"status": "In Progress", "remark": "x" * 501}).status_code, 400)
            move(client, grievance.grievance_id, "Rejected", remark=why)
            history = client.get(path.removesuffix("/status")).json()["status_history"]
        self.run_bot()
        self.assertIn(f"Note: {why}", self.telegram.sent[-1]["text"])
        self.assertEqual([entry["status"] for entry in history], ["Submitted", "Triaged", "Rejected"])
        self.assertEqual(history[-1]["remark"], why)
        self.assertNotIn("Telegram Admin", json.dumps(history))
        with self.sessions() as db:
            notes = list(db.scalars(select(Notification).order_by(Notification.notification_id)))
        self.assertIn(why, notes[-1].message_en)
        self.assertIn(why, notes[-1].message_kn)

        # A rejected complaint cannot be reopened, even from a button in an old message.
        self.telegram.tap(f"start_reopen:{grievance.grievance_id}")
        self.run_bot()
        self.assertIn("Only a resolved complaint", self.telegram.sent[-1]["text"])
        self.telegram.tap("start_reopen:not-a-number")
        self.run_bot()
        self.assertIn("can't find that number", self.telegram.sent[-1]["text"])

    def test_each_role_can_make_only_its_own_decisions(self) -> None:
        with self.portal() as client:
            grievance_id = self.file_on_web(client, self.citizen(client, "Meera"))
            org_id = self.row(grievance_id).org_id
            _, department = self.officer(client, "dept_officer", org_id)
            _, supervisor = self.officer(client, "supervisor", org_id)
            worker_id, worker = self.officer(client, "field_worker", org_id)
            path = f"/grievances/officer/grievances/{grievance_id}"

            def change(who: dict[str, str], current: str, target: str) -> int:
                self.set_row(grievance_id, status=current)
                return client.put(f"{path}/status", headers=who, json={
                    "status": target, "remark": "A reason that is long enough"}).status_code

            self.assertEqual(change(department, "Triaged", "Rejected"), 403)
            self.assertEqual(change(department, "Triaged", "Escalated"), 403)
            self.assertEqual(change(supervisor, "Triaged", "Rejected"), 200)
            self.assertEqual(change(supervisor, "Triaged", "Escalated"), 200)
            self.assertEqual(change(department, "Triaged", "Assigned"), 400)
            self.assertEqual(change(worker, "In Progress", "Pending Verification"), 403)
            with self.sessions() as db:
                db.add(Assignment(grievance_id=grievance_id, org_id=org_id, assigned_officer_id=worker_id,
                                  assignment_role="field_worker"))
                db.commit()
            self.assertEqual(change(department, "Triaged", "Assigned"), 200)
            self.assertEqual(change(worker, "In Progress", "Pending Verification"), 200)
            self.assertEqual(change(worker, "Pending Verification", "In Progress"), 403)
            self.assertEqual(change(worker, "In Progress", "Resolved"), 403)
            self.assertEqual(change(department, "Pending Verification", "In Progress"), 200)
            self.set_row(grievance_id, status="Triaged")
            offered = client.get(path, headers=department).json()["next_statuses"]
            self.assertEqual(offered, ["Assigned", "Field Inspection", "In Progress"])

    def test_web_and_telegram_reopen_under_the_same_rules(self) -> None:
        telegram_id = self.file_complaint().grievance_id
        with self.portal() as client:
            owner, stranger = self.citizen(client, "Meera"), self.citizen(client, "Ravi")
            web_id = self.file_on_web(client, owner)

            def on_web(reason: str = REASON, who: dict[str, str] = owner) -> tuple[bool, str]:
                answer = client.post(
                    f"/api/v1/grievances/{web_id}/reopen", headers=who, json={"reason": reason})
                if answer.status_code != 200:
                    self.assertIn(answer.status_code, (400, 403))
                return answer.status_code == 200, str(answer.json().get("detail", ""))

            def on_telegram(reason: str = REASON) -> tuple[bool, str]:
                self.telegram.tap(f"start_reopen:{telegram_id}")
                self.run_bot()
                if "still wrong" in self.telegram.sent[-1]["text"]:
                    self.telegram.push(text=reason)
                    self.run_bot()
                answer = self.telegram.sent[-1]["text"]
                return "is open again" in answer, answer

            def both(expected: bool, message: str = "", **values: Any) -> None:
                for grievance_id, reopen in ((web_id, on_web), (telegram_id, on_telegram)):
                    if values:
                        self.set_row(grievance_id, **values)
                    done, answer = reopen()
                    self.assertEqual(done, expected, answer)
                    self.assertIn(message, answer)

            now = datetime.now(UTC)
            for status in sorted(STATUSES - {"Resolved"}):
                both(False, "Only a resolved complaint", status=status)
            both(False, "within 7 days", status="Resolved", resolved_at=now - timedelta(days=7, minutes=1))
            self.set_row(web_id, resolved_at=now)
            self.assertFalse(on_web("too short")[0])
            self.assertFalse(on_web(who=stranger)[0])
            both(True, status="Resolved", resolved_at=now - timedelta(days=6, hours=23))
            both(False, "Only a resolved complaint")
            both(True, status="Resolved", resolved_at=now)
            both(False, "already reopened 2 times", status="Resolved", resolved_at=now)

            tracked = client.get(f"/api/v1/grievances/{web_id}", headers=owner).raise_for_status().json()
            self.assertFalse(tracked["can_reopen"])
            self.assertEqual(tracked["reopen_until"], None)
            reopened = [entry for entry in tracked["status_history"] if entry["status"] == "Reopened"]
            self.assertEqual([(entry["remark"], entry["changed_by"]) for entry in reopened], [(REASON, "citizen")] * 2)
        with self.sessions() as db:
            for grievance_id in (web_id, telegram_id):
                self.assertEqual(db.scalar(select(func.count()).select_from(Appeal).where(
                    Appeal.grievance_id == grievance_id)), 2)

    def test_kannada_citizens_get_the_rules_in_kannada(self) -> None:
        grievance_id = self.file_complaint().grievance_id
        self.telegram.tap("lang_kn")
        self.run_bot()
        self.telegram.tap(f"start_reopen:{grievance_id}")
        self.run_bot()
        self.assertIn("ಪರಿಹರಿಸಿದ ದೂರನ್ನು ಮಾತ್ರ", self.telegram.sent[-1]["text"])
        self.set_row(grievance_id, status="Resolved", resolved_at=datetime.now(UTC))
        self.telegram.tap(f"start_reopen:{grievance_id}")
        self.run_bot()
        self.telegram.push(text="ಇಲ್ಲ")
        self.run_bot()
        self.assertIn("ಅಕ್ಷರಗಳ ಕಾರಣ", self.telegram.sent[-1]["text"])
        # The bot still waits for the reason after a short answer.
        self.telegram.push(text="ಕಸವನ್ನು ಇನ್ನೂ ತೆಗೆದಿಲ್ಲ")
        self.run_bot()
        self.assertEqual(self.row(grievance_id).status, "Reopened")


class StatusHistoryMigrationTest(unittest.TestCase):
    def test_old_records_keep_only_the_history_that_is_known(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            url = f"sqlite:///{Path(folder) / 'old.db'}"
            with patch.dict(os.environ, {"ALEMBIC_DATABASE_URL": url}):
                # The models describe the newest schema, so fill that and step back to the old one.
                command.upgrade(_alembic(url), "head")
                factory = create_session_factory(url)
                ids = _seed(factory, 2)
                command.downgrade(_alembic(url), "0014_telegram_channel")
                with factory() as db:
                    db.execute(text(
                        "INSERT INTO audit_events (event_type, actor_type, actor_id, actor_role, target_type, "
                        "target_id, details_json, prev_hash, entry_hash, request_id, created_at) VALUES "
                        "('GRIEVANCE_STATUS_UPDATED', 'officer', 7, 'supervisor', 'grievance', :id, :details, "
                        "'0', '1', 'old', '2026-12-01 10:00:00')"
                    ), {"id": str(ids[0]), "details": '{"from_status": "Submitted", "to_status": "In Progress"}'})
                    db.commit()
                command.upgrade(_alembic(url), "head")
                with factory() as db:
                    rows = [
                        (row.grievance_id, row.from_status, row.to_status, row.changed_by_type)
                        for row in db.scalars(select(GrievanceStatusHistory).order_by(GrievanceStatusHistory.history_id))
                    ]
                command.downgrade(_alembic(url), "0014_telegram_channel")
                command.upgrade(_alembic(url), "head")
                build_engine(url).dispose()
        self.assertEqual(rows, [
            (ids[0], None, "Submitted", "citizen"), (ids[1], None, "Submitted", "citizen"),
            (ids[0], "Submitted", "In Progress", "officer"),
        ])


def _seed(factory: Any, count: int, **values: Any) -> list[int]:
    with factory() as db:
        org = Organization(code="T", name_en="Test", name_kn="ಪರೀಕ್ಷೆ", org_type="authority")
        citizen = Citizen(name="Old", email="old@civicpulse.example", phone="9", password_hash="x")
        db.add_all([org, citizen])
        db.flush()
        rows = [
            Grievance(tracking_code=f"CP-OLD-{number}", citizen_id=citizen.citizen_id, org_id=org.org_id,
                      category_code="roads", title="Old", description="Old", location_text="Old", **values)
            for number in range(count)
        ]
        db.add_all(rows)
        db.commit()
        return [row.grievance_id for row in rows]


@unittest.skipUnless(_pg_reachable(), "Live PostgreSQL server not reachable")
class StatusHistoryPostgresTest(unittest.TestCase):
    """Runs in a database of its own, which is removed afterwards."""

    def setUp(self) -> None:
        self.name = f"civicpulse_test_{uuid4().hex[:12]}"
        self.admin = PG_URL.replace("+psycopg", "")
        with psycopg.connect(self.admin, autocommit=True) as connection:
            connection.execute(f'CREATE DATABASE "{self.name}"')
        self.url = PG_URL.rsplit("/", 1)[0] + f"/{self.name}"
        with patch.dict(os.environ, {"ALEMBIC_DATABASE_URL": self.url}):
            command.upgrade(_alembic(self.url), "head")

    def tearDown(self) -> None:
        build_engine(self.url).dispose()
        with psycopg.connect(self.admin, autocommit=True) as connection:
            connection.execute(f'DROP DATABASE IF EXISTS "{self.name}" WITH (FORCE)')

    def test_one_of_two_simultaneous_reopenings_wins_and_history_is_append_only(self) -> None:
        factory = create_session_factory(self.url)
        grievance_id = _seed(factory, 1, status="Resolved", resolved_at=datetime.now(UTC))[0]
        start = threading.Barrier(2)
        answers: list[int | str] = []

        def reopen() -> None:
            with factory() as db:
                row = db.get(Grievance, grievance_id)
                assert row is not None
                citizen = db.get(Citizen, row.citizen_id)
                assert citizen is not None
                start.wait(timeout=10)
                try:
                    reopen_grievance_by_citizen(db, citizen=citizen, grievance=row, reason=REASON)
                    db.commit()
                    answers.append("reopened")
                except GrievanceServiceError as error:
                    answers.append(error.status_code)

        threads = [threading.Thread(target=reopen) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)
        self.assertEqual(sorted(answers, key=str), [400, "reopened"])

        with factory() as db:
            row = db.get(Grievance, grievance_id)
            assert row is not None
            self.assertEqual((row.status, row.reopen_count), ("Reopened", 1))
            context = text("SELECT set_config('app.current_role', 'citizen', true), "
                           "set_config('app.current_user_id', :id, true)")
            for citizen_id, visible in ((row.citizen_id, 1), (row.citizen_id + 1, 0)):
                db.execute(text("SET LOCAL ROLE civicpulse_app"))
                db.execute(context, {"id": str(citizen_id)})
                self.assertEqual(db.scalar(select(func.count()).select_from(GrievanceStatusHistory)), visible)
                db.rollback()
            for statement in (
                "UPDATE grievance_status_history SET to_status = 'Resolved'", "DELETE FROM grievance_status_history",
            ):
                db.execute(text("SET LOCAL ROLE civicpulse_app"))
                with self.assertRaises(ProgrammingError):
                    db.execute(text(statement))
                db.rollback()
