"""The web portal, the officer portal and Telegram must share one grievance service and database."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select
from telegram_harness import USER, TelegramHarness, move

from app.auth.passwords import hash_password
from app.db.models import (
    AiEvaluation,
    Appeal,
    Attachment,
    AuditEvent,
    Grievance,
    Notification,
    Officer,
    Organization,
    WhatsAppMessage,
    WhatsAppSession,
)
from app.factory import create_app
from app.messaging.adapter import OutboundReplySpec
from app.messaging.evidence_retention import expire_staged_evidence
from app.messaging.outbox import process_next_reply, queue_reply
from app.messaging.transcriber import TranscriptResult

PIN = {"latitude": 12.9279, "longitude": 77.6271}


def clip_bytes() -> bytes:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "clip.mp4"
        subprocess.run(  # noqa: S603 - builds a local test clip
            [shutil.which("ffmpeg") or "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
             "color=size=32x32:duration=0.2", "-c:v", "libx264", str(path)], check=True,
        )
        return path.read_bytes()


class GrievanceChannelTest(TelegramHarness):
    def portal(self) -> TestClient:
        """The web server with its own Telegram worker off, so the test controls each turn."""
        return TestClient(create_app(self.settings.model_copy(update={"telegram_bot_token": ""})))

    def replying_portal(self) -> TestClient:
        """The web server with its Telegram worker running against the fake Bot API."""
        self.telegram.updates.clear()
        app = create_app(self.settings)
        app.state.telegram_http_client = self.http
        return TestClient(app)

    def say(self, text: str, *, user: int = USER) -> str:
        self.telegram.push(text=text, user=user)
        self.run_bot()
        return str(self.telegram.sent[-1].get("text", ""))

    def confirm(self) -> None:
        self.telegram.tap(next(data for data in self.telegram.buttons() if data.startswith("submit_grievance:")))
        self.run_bot()

    def only_grievance(self) -> Grievance:
        with self.sessions() as db:
            return db.scalars(select(Grievance)).one()

    def test_web_and_telegram_complaints_get_the_same_treatment(self) -> None:
        title, details = "Large pothole on the main road", "Large pothole on the main road is causing accidents"
        self.agree()
        self.say(details)
        self.telegram.push(location=PIN)
        self.run_bot()
        self.confirm()
        from_telegram = self.only_grievance()
        with self.replying_portal() as client:
            account = client.post("/auth/register", json={
                "name": "Meera Nair", "email": "meera@civicpulse.example", "phone": "9880112233",
                "password": "CivicPortal!2026Pass", "preferred_lang": "en",
            }).raise_for_status().json()
            client.cookies.clear()
            citizen = {"Authorization": f"Bearer {account['access_token']}"}
            category = client.post(
                "/ai/classify", headers=citizen, json={"complaint_text": f"{title}\n{details}"},
            ).raise_for_status().json()
            web = client.post("/grievances/submit", headers=citizen, data={
                "title": title, "category": category.get("result", category)["predicted_category"],
                "location": from_telegram.location_text, "description": details,
                "ward_id": str(from_telegram.ward_id),
            }).raise_for_status().json()
            with self.sessions() as db:
                from_web = db.get(Grievance, web["grievance_id"])
                assert from_web is not None
                self.assertEqual((from_telegram.source_channel, from_web.source_channel), ("telegram", "web"))
                for field in ("category_code", "priority", "priority_reason", "status", "org_id",
                              "jurisdiction_id", "ward_id", "routing_disposition"):
                    self.assertEqual(getattr(from_telegram, field), getattr(from_web, field), field)
                for row in (from_telegram, from_web):
                    assert row.sla_due_at is not None
                    self.assertTrue(row.tracking_code.startswith("CP-BLR-"))
                    for model in (AiEvaluation, Notification):
                        self.assertEqual(db.scalar(
                            select(func.count()).select_from(model).where(model.grievance_id == row.grievance_id)
                        ), 1)
                    self.assertEqual(db.scalar(select(func.count()).select_from(AuditEvent).where(
                        AuditEvent.target_id == str(row.grievance_id), AuditEvent.event_type == "GRIEVANCE_SUBMITTED",
                    )), 1)
                assert from_telegram.sla_due_at is not None and from_web.sla_due_at is not None
                self.assertEqual(
                    from_telegram.sla_due_at - from_telegram.created_at, from_web.sla_due_at - from_web.created_at,
                )

            # A citizen sees only their own records, whichever channel filed them.
            mine = client.get("/api/v1/grievances", headers=citizen).raise_for_status().json()["items"]
            self.assertEqual([row["grievance_id"] for row in mine], [web["grievance_id"]])
            self.assertEqual(client.get(
                f"/grievances/track/{from_telegram.grievance_id}", headers=citizen).status_code, 403)
            self.assertEqual(client.get("/grievances/officer/my-grievances", headers=citizen).status_code, 403)

            # The officer sees both, and the same status endpoint changes both.
            self.sign_in_officer(client)
            rows = client.get("/grievances/officer/my-grievances").raise_for_status().json()["grievances"]
            self.assertEqual({row["source_channel"] for row in rows}, {"telegram", "web"})
            for row in rows:
                move(client, row["grievance_id"], "Triaged", "In Progress")
        with self.sessions() as db:
            self.assertEqual(set(db.scalars(select(Grievance.status))), {"In Progress"})

    def test_kannada_evidence_in_any_order_with_scoped_access(self) -> None:
        self.telegram.files["clip"] = ("videos/file_3.mp4", clip_bytes())
        spoken = TranscriptResult("ಕೋರಮಂಗಲ ಹತ್ತಿರ ರಸ್ತೆ ಗುಂಡಿ ತುರ್ತಾಗಿ ಸರಿಪಡಿಸಿ", "kn", "test-engine")
        self.agree()
        self.telegram.push(location=PIN)
        self.run_bot()
        self.telegram.push(photo=[{"file_id": "big", "width": 90, "height": 90}], caption="ರಸ್ತೆ ಗುಂಡಿ")
        self.run_bot()
        stale = next(data for data in self.telegram.buttons() if data.startswith("submit_grievance:"))
        with patch("app.messaging.conversation.transcribe_media_file", side_effect=[spoken, None]):
            self.telegram.push(voice={"file_id": "voice", "mime_type": "audio/wav", "duration": 1})
            self.telegram.push(video={"file_id": "clip", "mime_type": "video/mp4", "duration": 1})
            self.run_bot()
        # An older preview must not submit a draft that has changed since.
        self.telegram.tap(stale)
        self.run_bot()
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Grievance)), 0)
            self.assertEqual(db.scalar(select(func.count()).select_from(Attachment)), 0)
        self.telegram.tap("edit_location")
        self.run_bot()
        self.telegram.push(location={"latitude": 28.61, "longitude": 77.2})
        self.run_bot()
        self.assertFalse([data for data in self.telegram.buttons() if data.startswith("submit_grievance:")])
        self.telegram.push(location=PIN)
        self.run_bot()
        self.assertIn("ಎಲ್ಲವೂ ಸರಿ ಇದೆಯೇ?", self.telegram.sent[-1]["text"])
        self.confirm()
        self.assertIn("ದೂರು ದಾಖಲಾಗಿದೆ", self.telegram.sent[-2]["text"])
        grievance = self.only_grievance()
        self.assertEqual((grievance.language, grievance.category_code), ("kn", "roads"))
        with self.sessions() as db:
            evidence = {row.media_kind: row for row in db.scalars(select(Attachment))}
            self.assertEqual(set(evidence), {"image", "audio", "video"})
            self.assertEqual(evidence["audio"].transcript_text, spoken.text)
            linked = set(db.scalars(select(WhatsAppMessage.message_type).where(
                WhatsAppMessage.grievance_id == grievance.grievance_id, WhatsAppMessage.direction == "inbound",
            )))
            self.assertLessEqual({"image", "audio", "video", "location"}, linked)
            other = db.scalar(select(Organization).where(
                Organization.code == "NORTH", Organization.org_id != grievance.org_id))
            assert other is not None
            db.add(Officer(
                employee_code="N-1", name="North Officer", email="north@civicpulse.example",
                password_hash=hash_password("NorthOfficer!2026"), role_code="dept_officer", org_id=other.org_id,
            ))
            db.commit()

        case = f"/grievances/officer/grievances/{grievance.grievance_id}"
        media = f"/uploads/{evidence['video'].storage_path}"
        with self.portal() as client:
            self.assertEqual(client.get(media).status_code, 401)
            self.sign_in_officer(client)
            detail = client.get(case).raise_for_status().json()["grievance"]
            self.assertEqual(len(detail["attachments"]), 3)
            self.assertEqual(detail["voice_transcripts"][0]["text"], spoken.text)
            part = client.get(media, headers={"Range": "bytes=0-15"})
            self.assertEqual((part.status_code, len(part.content)), (206, 16))
            # A read-only view when the bot is not configured.
            self.assertFalse(client.get(f"{case}/conversation").raise_for_status().json()["can_reply"])

            outsider = client.post("/auth/officer-login", json={
                "email": "north@civicpulse.example", "password": "NorthOfficer!2026",
            }).raise_for_status().json()
            client.cookies.clear()
            client.headers["Authorization"] = f"Bearer {outsider['access_token']}"
            self.assertEqual(client.get("/grievances/officer/my-grievances").json()["grievances"], [])
            for path in (case, f"{case}/conversation", media):
                self.assertEqual(client.get(path).status_code, 403, path)
            self.assertEqual(client.post(f"{case}/conversation/replies", json={
                "request_id": str(uuid4()), "text": "Not my case",
            }).status_code, 403)

    def test_repeated_complaint_adds_only_new_evidence(self) -> None:
        first = self.file_complaint()
        self.telegram.files["fresh"] = ("photos/file_9.png", self.png((1, 2, 3)))
        for _ in range(2):
            self.say("Large garbage pile near the bus stop has not been cleared for a week")
            self.telegram.push(
                photo=[{"file_id": "big", "width": 90, "height": 90}], caption="Photo of the garbage")
            self.run_bot()
            self.telegram.push(document={"file_id": "fresh", "mime_type": "image/png", "file_name": "new.png"})
            self.run_bot()
            self.telegram.push(location=PIN)
            self.run_bot()
            self.confirm()
            self.assertIn("You have already reported this", self.telegram.sent[-1]["text"])
            self.assertIn(first.tracking_code, self.telegram.sent[-1]["text"])
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Grievance)), 1)
            self.assertEqual(db.scalar(select(func.count()).select_from(Attachment)), 2)

    @staticmethod
    def png(colour: tuple[int, int, int]) -> bytes:
        out = io.BytesIO()
        Image.new("RGB", (16, 16), colour).save(out, "PNG")
        return out.getvalue()

    def test_tracking_proof_reopen_and_opt_out(self) -> None:
        grievance = self.file_complaint()
        code = grievance.tracking_code
        self.assertIn("Status: Submitted", self.say("Where is my complaint?"))
        self.assertIn(code, self.say(code.lower()))
        stranger = USER + 1
        self.telegram.tap("accept_en", user=stranger)
        self.run_bot()
        answer = self.say(code, user=stranger)
        self.assertIn("can't find that number", answer)
        self.assertNotIn(code, answer)

        self.say("start updates")
        case = f"/grievances/officer/grievances/{grievance.grievance_id}"
        photo = self.png((9, 9, 9))
        with self.replying_portal() as client:
            self.sign_in_officer(client)
            signed_in = client.headers["Authorization"]
            move(client, grievance.grievance_id, "Triaged", "In Progress", "Resolved")
            approved = client.post(
                f"{case}/resolution-evidence", files={"photo": ("repair.png", photo, "image/png")},
                data={"summary_en": "Garbage cleared.", "summary_kn": "ಕಸ ತೆರವುಗೊಳಿಸಲಾಗಿದೆ."},
            )
            self.assertEqual(approved.status_code, 201, approved.text)
            deadline = time.monotonic() + 15
            while not (self.telegram.sent[-1].get("photo") and photo in self.telegram.sent[-1]["photo"]):
                self.assertLess(time.monotonic(), deadline, "The approved photo was never sent.")
                time.sleep(0.05)
        self.assertIn(b"Garbage cleared.", self.telegram.sent[-1]["photo"])

        self.assertIn("no updates", self.say("STOP"))
        self.telegram.tap(f"start_reopen:{grievance.grievance_id}")
        self.run_bot()
        self.assertIn("is open again", self.say("The garbage is back again"))
        with self.sessions() as db:
            row = db.get(Grievance, grievance.grievance_id)
            assert row is not None
            self.assertEqual((row.status, row.reopen_count, row.resolution_summary_en), ("Reopened", 1, None))
            self.assertEqual(db.scalar(select(func.count()).select_from(Appeal)), 1)
        self.assertIn("no approved repair photo", self.say(f"proof {code}"))
        sent = len(self.telegram.sent)
        with self.portal() as client:
            client.headers["Authorization"] = signed_in
            changed = move(client, grievance.grievance_id, "Triaged", "In Progress")
        self.assertEqual(changed["delivery_status"], "on_demand")
        self.run_bot()
        self.assertEqual(len(self.telegram.sent), sent)

    def test_officer_reply_is_sent_once_and_history_pages(self) -> None:
        grievance = self.file_complaint()
        case = f"/grievances/officer/grievances/{grievance.grievance_id}/conversation"
        reply = {"request_id": str(uuid4()), "text": "Call the ward office on 9876543210."}
        with self.replying_portal() as client:
            self.sign_in_officer(client)
            first = client.post(f"{case}/replies", json=reply).raise_for_status().json()
            repeated = client.post(f"{case}/replies", json=reply).raise_for_status().json()
            self.assertEqual(first["id"], repeated["id"])
            self.assertNotIn("9876543210", first["body"])
            self.assertEqual(
                client.post(f"{case}/replies", json={**reply, "text": "Something else"}).status_code, 409)
            newest = client.get(f"{case}?latest=1").raise_for_status().json()
            older = client.get(f"{case}?latest=1&before={newest['next_before']}").raise_for_status().json()
            self.assertLess(older["messages"][0]["id"], newest["messages"][0]["id"])
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(WhatsAppMessage).where(
                WhatsAppMessage.officer_request_key == reply["request_id"])), 1)

    def test_outbox_keeps_order_and_never_resends_an_unknown_claim(self) -> None:
        self.telegram.push(text="/start")
        self.run_bot()
        self.telegram.sent.clear()
        with self.sessions() as db:
            session = db.scalars(select(WhatsAppSession)).one()
            early = queue_reply(db, session, OutboundReplySpec("text", "Interrupted send"))
            queue_reply(db, session, OutboundReplySpec("text", "Second message"))
            claimed = db.get(WhatsAppMessage, early.message_id)
            assert claimed is not None
            claimed.dispatch_claimed_at = datetime.now(UTC) - timedelta(minutes=6)
            db.commit()
        while process_next_reply(self.settings, self.http):
            pass
        self.assertEqual([message["text"] for message in self.telegram.sent], ["Second message"])
        with self.sessions() as db:
            failed = db.get(WhatsAppMessage, early.message_id)
            assert failed is not None
            self.assertEqual(failed.delivery_status, "failed")
            self.assertIn("outcome unknown", failed.delivery_error or "")

    def test_disguised_file_is_refused_and_the_draft_survives(self) -> None:
        self.telegram.files["bad"] = ("photos/bad.jpg", b"MZ\x90\x00not a photo")
        self.agree()
        self.say("Large garbage pile near the bus stop")
        self.telegram.push(photo=[{"file_id": "bad", "width": 9, "height": 9}])
        self.run_bot()
        self.assertIn("couldn't use that file", self.telegram.sent[-1]["text"])
        self.telegram.push(location=PIN)
        self.run_bot()
        self.confirm()
        self.assertIn("garbage", self.only_grievance().description)
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Attachment)), 0)

    def test_unconfirmed_evidence_expires_and_confirmed_evidence_stays(self) -> None:
        self.file_complaint()
        with self.sessions() as db:
            kept = self.settings.upload_dir / db.scalars(select(Attachment.storage_path)).one()
        self.telegram.push(photo=[{"file_id": "big", "width": 9, "height": 9}], caption="Broken street light")
        self.run_bot()
        staged = next(path for path in kept.parent.iterdir() if path != kept)
        old = time.time() - 3 * 86400
        for path in (kept, staged):
            os.utime(path, (old, old))
        expire_staged_evidence(self.settings)
        self.assertTrue(staged.exists(), "A file in an active draft must stay.")
        with self.sessions() as db:
            session = db.scalars(select(WhatsAppSession)).one()
            session.updated_at = datetime.now(UTC) - timedelta(days=3)
            db.commit()
        expire_staged_evidence(self.settings)
        self.assertTrue(kept.exists())
        self.assertFalse(staged.exists())

    def test_retired_whatsapp_records_stay_readable_but_cannot_be_answered(self) -> None:
        grievance = self.file_complaint()
        with self.sessions() as db:
            old = db.get(Grievance, grievance.grievance_id)
            assert old is not None
            old.source_channel = "whatsapp"
            session = db.scalars(select(WhatsAppSession)).one()
            session.channel, session.masked_phone, session.status_updates_opted_in = "whatsapp", "+91 ••••• 2233", True
            db.commit()
        sent = len(self.telegram.sent)
        case = f"/grievances/officer/grievances/{grievance.grievance_id}"
        with self.replying_portal() as client:
            self.sign_in_officer(client)
            history = client.get(f"{case}/conversation").raise_for_status().json()
            self.assertEqual(history["masked_phone"], "+91 ••••• 2233")
            self.assertIn("garbage", history["original_message"])
            self.assertFalse(history["can_reply"])
            self.assertIn("WhatsApp has been retired", history["reply_block"])
            self.assertEqual(client.post(f"{case}/conversation/replies", json={
                "request_id": str(uuid4()), "text": "Hello",
            }).status_code, 409)
            changed = move(client, grievance.grievance_id, "Triaged")
            self.assertEqual(changed["delivery_status"], "on_demand")
            for path in ("/api/v1/webhooks/whatsapp", "/api/v1/simulator/whatsapp/sessions"):
                self.assertEqual(client.get(path).status_code, 404, path)
        self.assertEqual(len(self.telegram.sent), sent)
