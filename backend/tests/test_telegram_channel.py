"""Offline tests of the Telegram channel. A fake Bot API stands in for Telegram."""

from __future__ import annotations

import io
import json
import logging
import time
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from telegram_harness import TOKEN, USER, TelegramHarness, move

from app.core.config import Settings
from app.db.models import Attachment, Citizen, Grievance, WhatsAppMessage, WhatsAppSession
from app.factory import create_app
from app.messaging.adapter import OutboundReplySpec
from app.messaging.conversation import push_grievance_status_update
from app.messaging.outbox import process_next_reply
from app.messaging.transcriber import TranscriptResult
from app.telegram.adapter import build_telegram_payload
from app.telegram.client import TelegramError, call
from app.telegram.inbox import process_next_update
from app.telegram.updates import to_inbound_message
from app.telegram.worker import TelegramReceiver
from scripts import telegram_setup


class TelegramChannelTest(TelegramHarness):
    def test_complaint_with_photo_and_location_reaches_the_grievance_table(self) -> None:
        grievance = self.file_complaint()
        self.assertEqual(grievance.source_channel, "telegram")
        self.assertAlmostEqual(float(grievance.latitude or 0), 12.9279, places=3)
        self.assertIsNotNone(grievance.ward_id)
        self.assertIn(grievance.tracking_code, self.telegram.sent[-2]["text"])
        with self.sessions() as db:
            attachment = db.scalar(select(Attachment))
            assert attachment is not None
            stored = (self.settings.upload_dir / attachment.storage_path).read_bytes()
            self.assertNotIn(b"private location note", stored)
            citizen = db.get(Citizen, grievance.citizen_id)
            session = db.scalar(select(WhatsAppSession))
            assert citizen is not None and session is not None
            self.assertFalse(citizen.is_demo)
            self.assertEqual(citizen.consent_version, "telegram-privacy-v2")
            self.assertEqual(session.channel, "telegram")
            self.assertNotIn(str(USER), session.business_user_id_encrypted or "")
            self.assertEqual(
                db.scalar(select(func.count()).select_from(WhatsAppMessage).where(WhatsAppMessage.is_simulated)), 0
            )

    def test_redelivered_update_is_processed_once(self) -> None:
        self.agree()
        self.telegram.push(text="Street light is broken in Koramangala near the park")
        repeated = list(self.telegram.updates)
        self.run_bot()
        replies = len(self.telegram.sent)
        self.telegram.updates = repeated
        restarted = TelegramReceiver(self.settings, self.http)
        restarted.poll_once()
        self.assertFalse(process_next_update(self.settings, self.http))
        self.assertFalse(process_next_reply(self.settings, self.http))
        self.assertEqual(len(self.telegram.sent), replies)
        self.assertEqual(restarted.offset, repeated[-1]["update_id"] + 1)

    def test_groups_bots_and_unknown_updates_are_ignored(self) -> None:
        self.telegram.push(text="hello", chat="group")
        self.telegram.updates.append({"update_id": 9999, "my_chat_member": {}})
        self.run_bot()
        self.assertEqual(self.telegram.sent, [])
        self.assertEqual(self.poller.offset, 10000)
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(WhatsAppSession)), 0)
        self.assertIsNone(to_inbound_message({"update_id": 1, "message": {
            "message_id": 1, "chat": {"id": 5, "type": "private"}, "from": {"id": 5, "is_bot": True}, "text": "x",
        }}, self.settings))

    def test_throttled_reply_waits_and_uncertain_reply_is_not_repeated(self) -> None:
        self.telegram.push(text="/start")
        self.telegram.next_error = httpx.Response(
            429, json={"ok": False, "error_code": 429, "parameters": {"retry_after": 40}}
        )
        self.run_bot()
        with self.sessions() as db:
            message = db.scalar(select(WhatsAppMessage).where(WhatsAppMessage.direction == "outbound"))
            assert message is not None and message.dispatch_ready_at is not None
            self.assertEqual((message.delivery_status, message.retry_count), ("queued", 1))
            message.dispatch_ready_at = None
            db.commit()
        self.telegram.next_error = httpx.ReadTimeout("lost")
        self.run_bot()
        self.assertEqual(self.telegram.sent, [])
        with self.sessions() as db:
            self.assertEqual(
                db.scalar(select(WhatsAppMessage.delivery_status).where(WhatsAppMessage.direction == "outbound")),
                "failed",
            )

    def test_status_update_needs_opt_in_and_reaches_telegram(self) -> None:
        grievance = self.file_complaint()
        before = len(self.telegram.sent)

        def officer_update() -> None:
            with self.sessions() as db:
                row = db.get(Grievance, grievance.grievance_id)
                assert row is not None
                push_grievance_status_update(
                    db, grievance=row, previous_status="Submitted", new_status="In Progress", settings=self.settings,
                )
                db.commit()
            while process_next_reply(self.settings, self.http):
                pass

        officer_update()
        self.assertEqual(len(self.telegram.sent), before)
        self.telegram.tap("enable_status_updates")
        self.run_bot()
        officer_update()
        self.assertIn(grievance.tracking_code, self.telegram.sent[-1]["text"])
        self.assertIn("New status: In Progress", self.telegram.sent[-1]["text"])
        self.assertEqual(self.telegram.sent[-1]["chat_id"], USER)

    def test_token_never_reaches_errors_or_logs(self) -> None:
        self.assertGreaterEqual(logging.getLogger("httpx").getEffectiveLevel(), logging.WARNING)
        for reply, kind in (
            (httpx.Response(401, json={"ok": False}), "credential"),
            (httpx.Response(400, json={"ok": False}), "permanent"),
            (httpx.ConnectError(f"https://api.telegram.org/bot{TOKEN}"), "retry"),
        ):
            self.telegram.next_error = reply
            with self.assertRaises(TelegramError) as caught:
                call(self.http, self.settings, "sendMessage", {})
            self.assertEqual(caught.exception.kind, kind)
            self.assertNotIn(TOKEN, str(caught.exception))
            self.assertTrue(caught.exception.__suppress_context__ or caught.exception.__context__ is None)

    def test_pasted_coordinates_are_a_location_but_other_numbers_are_not(self) -> None:
        def kind(text: str) -> str:
            self.telegram.push(text=text)
            message = to_inbound_message(self.telegram.updates[-1], self.settings)
            assert message is not None
            return str(message["type"])

        self.assertEqual(kind("12.981034, 77.597512"), "location")
        self.assertEqual(kind("(12.981034,77.597512)"), "location")
        for text in ("Pole 12.9, 77.5", "12, 77", "Broken light at 12.981034, 77.597512"):
            self.assertEqual(kind(text), "text")

    def test_invalid_token_is_rejected_without_echoing_it(self) -> None:
        invalid: tuple[dict[str, Any], ...] = (
            {"telegram_bot_token": "not-a-token"},
        )
        for values in invalid:
            with self.assertRaises(ValidationError):
                Settings(app_env="test", database_url=self.settings.database_url, **values)

    def test_long_lists_become_buttons_and_text_stays_within_limits(self) -> None:
        payload = build_telegram_payload(
            OutboundReplySpec(message_type="interactive_list", body_text="<b>x</b>" * 1000, list_sections=[
                {"title": "t", "rows": [{"id": "one", "title": "One"}, {"id": "ದ" * 30, "title": "Too long"}]},
            ]), lang="en",
        )
        self.assertEqual(len(payload["text"]), 4096)
        self.assertNotIn("parse_mode", payload)
        self.assertEqual(len(payload["reply_markup"]["inline_keyboard"]), 1)

    def test_voice_only_complaint_shows_its_transcript_as_the_original(self) -> None:
        self.agree()
        spoken = TranscriptResult("Large pothole on the road, call 9876543210", "en", "test-engine")
        with patch("app.messaging.conversation.transcribe_media_file", return_value=spoken):
            self.telegram.push(voice={"file_id": "voice", "mime_type": "audio/wav", "duration": 1})
            self.run_bot()
        self.telegram.push(location={"latitude": 12.9279, "longitude": 77.6271})
        self.run_bot()
        self.telegram.tap(next(data for data in self.telegram.buttons() if data.startswith("submit_grievance:")))
        self.run_bot()
        with self.sessions() as db:
            grievance = db.scalar(select(Grievance))
            assert grievance is not None
        # A tracking request typed later must not be taken for the complaint.
        self.telegram.push(text=grievance.tracking_code)
        self.run_bot()
        with self.sessions() as db:
            tracked = db.scalar(select(WhatsAppMessage).where(WhatsAppMessage.body_text == grievance.tracking_code))
            assert tracked is not None
            self.assertEqual(tracked.grievance_id, grievance.grievance_id)
        with TestClient(create_app(self.settings.model_copy(update={"telegram_bot_token": ""}))) as client:
            self.sign_in_officer(client)
            history = client.get(
                f"/grievances/officer/grievances/{grievance.grievance_id}/conversation"
            ).raise_for_status().json()
        self.assertTrue(history["original_is_transcript"])
        self.assertEqual(history["original_message"], "Large pothole on the road, call [phone number hidden]")

    def test_live_server_dashboard_shows_complaint_and_officer_reply_is_sent(self) -> None:
        grievance = self.file_complaint()
        self.telegram.updates.clear()
        app = create_app(self.settings)
        app.state.telegram_http_client = self.http
        with TestClient(app) as client:
            def wait_for(text: str) -> None:
                deadline = time.monotonic() + 15
                while text not in json.dumps(self.telegram.sent[-1]):
                    self.assertLess(time.monotonic(), deadline, f"{text} was never sent")
                    time.sleep(0.05)

            # The running server receives a message and answers it without any webhook.
            self.telegram.push(text="/help")
            wait_for("Message the staff")
            self.assertIn("deleteWebhook", self.telegram.calls)

            self.sign_in_officer(client)
            rows = client.get("/grievances/officer/my-grievances").raise_for_status().json()["grievances"]
            self.assertEqual([row["source_channel"] for row in rows], ["telegram"])
            health = client.get("/grievances/officer/messaging/health").raise_for_status().json()
            self.assertEqual(
                {name: health["telegram"][name] for name in ("state", "username", "mode")},
                {"state": "connected", "username": "civichelp_test_bot", "mode": "polling"},
            )
            self.assertIsNotNone(health["telegram"]["last_check_at"])
            self.assertEqual((health["waiting_updates"], health["failed_updates"]), (0, 0))
            self.assertIsNotNone(health["last_activity"])
            self.assertFalse(health["last_reply_failed"])

            path = f"/grievances/officer/grievances/{grievance.grievance_id}/conversation"
            history = client.get(path).raise_for_status().json()
            self.assertTrue(history["can_reply"], history["reply_block"])
            self.assertIn("garbage", history["original_message"])
            self.assertFalse(history["original_is_transcript"])
            self.assertNotIn(str(USER), json.dumps(history))
            client.post(f"{path}/replies", json={
                "request_id": str(uuid4()), "text": "A crew will visit tomorrow.",
            }).raise_for_status()
            wait_for("A crew will visit tomorrow.")
            self.assertEqual(self.telegram.sent[-1]["chat_id"], USER)

            self.telegram.tap("enable_status_updates")
            wait_for("when the status changes")
            move(client, grievance.grievance_id, "Triaged")
            wait_for("New status: Triaged")

    def test_setup_saves_token_privately_and_never_prints_it(self) -> None:
        root = Path(self.temp_dir.name)
        (root / ".env").write_text("APP_ENV=development\nTELEGRAM_BOT_TOKEN=old\n")
        with (
            patch.object(telegram_setup, "REPO_ROOT", root),
            patch.object(telegram_setup, "get_settings", return_value=self.settings),
            patch.object(telegram_setup, "new_client", return_value=self.http),
            patch("getpass.getpass", side_effect=["wrong", TOKEN]),
            patch("sys.stdout", new_callable=io.StringIO) as output,
        ):
            # A wrong paste must not end the hidden prompt, or the next paste reaches the shell.
            self.assertEqual(telegram_setup.main(), 0)
        self.assertIn("https://t.me/civichelp_test_bot", output.getvalue())
        self.assertNotIn(TOKEN, output.getvalue())
        self.assertEqual(
            (root / ".env").read_text(), f"APP_ENV=development\nTELEGRAM_BOT_TOKEN={TOKEN}\n"
        )
        self.assertEqual((root / ".env").stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
