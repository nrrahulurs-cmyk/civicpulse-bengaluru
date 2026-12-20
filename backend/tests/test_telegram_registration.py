"""TG-04: Telegram complaints are filed once, only after they are saved, and only for their owner."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from telegram_harness import USER, TelegramHarness

from app.db.models import AiEvaluation, Attachment, AuditEvent, Grievance, WhatsAppSession
from app.db.models.telegram import TelegramUpdate
from app.factory import create_app
from app.messaging.drafts import load_draft

PIN = {"latitude": 12.9279, "longitude": 77.6271}
LIGHT = "The street light near the bus stop is not working since Monday"
OTHER_USER = USER + 1


class RegistrationTest(TelegramHarness):
    def say(self, text: str, user: int = USER) -> str:
        self.telegram.push(text=text, user=user)
        return self.answer()

    def answer(self) -> str:
        self.run_bot()
        return str(self.telegram.sent[-1].get("text", "")) if self.telegram.sent else ""

    def count(self) -> int:
        with self.sessions() as db:
            return int(db.scalar(select(func.count()).select_from(Grievance)) or 0)

    def ready(self, user: int = USER) -> str:
        self.say(LIGHT, user)
        self.telegram.push(location=PIN, user=user)
        self.run_bot()
        return next(data for data in self.telegram.buttons() if data.startswith("submit_grievance:"))

    def agree_as(self, user: int) -> None:
        self.say("/start", user)
        self.telegram.tap("accept_en", user=user)
        self.run_bot()

    def test_summary_shows_the_office_and_a_suggested_priority(self) -> None:
        self.agree()
        self.ready()
        summary = self.telegram.sent[-1]["text"]
        self.assertIn("Office: Bangalore Electricity Supply Company", summary)
        self.assertIn("Priority (suggested): Medium.", summary)

    def test_confirming_twice_or_resending_the_update_files_once(self) -> None:
        self.agree()
        confirm = self.ready()
        self.telegram.tap(confirm)
        self.telegram.tap(confirm)
        self.telegram.updates.append(dict(self.telegram.updates[-1]))  # Telegram delivers it again.
        self.run_bot()
        self.assertEqual(self.count(), 1)
        with self.sessions() as db:
            grievance = db.scalars(select(Grievance)).one()
            self.assertTrue(str(grievance.intake_key).startswith("tg:"))
        self.assertIn("already registered", self.telegram.sent[-1]["text"])
        self.assertIn(grievance.tracking_code, self.telegram.sent[-1]["text"])
        self.say("yes")
        self.telegram.tap(confirm)
        self.assertIn("Nothing new was filed", self.answer())
        self.assertEqual(self.count(), 1)

    def test_nothing_is_announced_when_saving_fails(self) -> None:
        self.agree()
        confirm = self.ready()
        sent = len(self.telegram.sent)
        with patch("app.messaging.conversation._queue_replies", side_effect=RuntimeError("disk full")):
            self.telegram.tap(confirm)
            self.run_bot()
        self.assertEqual(self.count(), 0)
        self.assertFalse(any("registered" in str(m.get("text")) for m in self.telegram.sent[sent:]))
        with self.sessions() as db:
            db.execute(update(TelegramUpdate).where(TelegramUpdate.status != "processed").values(next_attempt_at=None, claimed_at=None))
            db.commit()
        self.run_bot()  # The saved update is tried again and now succeeds.
        self.assertEqual(self.count(), 1)
        self.assertIn("Your complaint is registered", self.telegram.sent[-2]["text"])

    def test_a_chat_that_is_not_the_senders_own_is_ignored(self) -> None:
        self.telegram.push(text="/start")
        self.telegram.updates[-1]["message"]["chat"]["id"] = OTHER_USER
        self.run_bot()
        self.assertEqual(self.telegram.sent, [])
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(WhatsAppSession)), 0)

    def test_unfinished_reports_are_encrypted_and_survive_a_restart(self) -> None:
        self.agree()
        self.say(LIGHT)
        with self.sessions() as db:
            session = db.scalars(select(WhatsAppSession)).one()
            self.assertTrue(session.draft_json.startswith("enc1:"))
            self.assertNotIn("street light", session.draft_json)
            self.assertIn(LIGHT, load_draft(session, self.settings)["texts"])
        self.poller = type(self.poller)(self.settings, self.http)  # As if the app restarted.
        self.assertIn("unfinished", self.say("/start").lower().replace("half-finished", "unfinished"))

    def test_more_evidence_goes_to_the_citizens_own_open_complaint_only(self) -> None:
        mine = self.file_complaint()
        self.agree_as(OTHER_USER)
        self.telegram.tap(f"add_evidence:{mine.grievance_id}", user=OTHER_USER)
        self.assertIn("can't find", self.answer().lower())

        self.telegram.tap(f"add_evidence:{mine.grievance_id}")
        self.assertIn(f"Send photos, videos or voice notes for {mine.tracking_code}", self.answer())
        self.assertIn("Only photos", self.say("here it is"))
        self.telegram.push(voice={"file_id": "voice", "mime_type": "audio/wav", "duration": 1})
        self.assertIn(f"Added to {mine.tracking_code}", self.answer())
        self.telegram.push(voice={"file_id": "voice", "mime_type": "audio/wav", "duration": 1})
        self.assertIn("already has this file", self.answer())
        self.telegram.tap("evidence_done")
        self.assertIn("will see them", self.answer())
        with self.sessions() as db:
            kinds = sorted(db.scalars(select(Attachment.media_kind).where(Attachment.grievance_id == mine.grievance_id)))
            self.assertEqual(kinds, ["audio", "image"])
            self.assertEqual(db.scalar(select(func.count()).select_from(AuditEvent).where(
                AuditEvent.event_type == "GRIEVANCE_EVIDENCE_ADDED")), 1)
            self.assertEqual(db.scalar(select(func.count()).select_from(Grievance)), 1)

    def test_a_type_the_ai_is_unsure_of_is_marked_for_staff(self) -> None:
        self.agree()
        self.say("/report")
        self.say("Something here needs attention from the corporation please")
        self.telegram.push(location=PIN)
        self.run_bot()
        summary = self.telegram.sent[-1]["text"]
        self.assertIn("the staff will check it", summary)
        self.telegram.tap(next(d for d in self.telegram.buttons() if d.startswith("submit_grievance:")))
        self.run_bot()
        with self.sessions() as db:
            evaluation = db.scalars(select(AiEvaluation)).one()
            self.assertTrue(evaluation.needs_review)
        with TestClient(create_app(self.settings)) as client:
            self.sign_in_officer(client)
            rows: list[dict[str, Any]] = client.get("/grievances/officer/my-grievances").json()["grievances"]
            self.assertTrue(rows[0]["ai_needs_review"])
            self.assertEqual(rows[0]["status"], "Submitted", "The AI never rejects or closes a complaint.")

    def test_citizens_do_not_see_or_add_to_each_others_complaints(self) -> None:
        self.agree()
        self.telegram.tap(self.ready())
        self.run_bot()
        self.agree_as(OTHER_USER)
        self.telegram.tap(self.ready(OTHER_USER), user=OTHER_USER)
        self.run_bot()
        with self.sessions() as db:
            first, second = db.scalars(select(Grievance).order_by(Grievance.grievance_id)).all()
        self.assertNotEqual(first.citizen_id, second.citizen_id)
        self.assertIn("can't find", self.say(first.tracking_code, OTHER_USER).lower())
        self.say("/myreports", OTHER_USER)
        self.assertEqual(self.telegram.buttons(), [f"track_grv:{second.grievance_id}"])
