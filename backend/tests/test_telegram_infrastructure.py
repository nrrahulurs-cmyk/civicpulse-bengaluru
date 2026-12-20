"""TG-02B: saved updates, retries, webhook mode, one running bot, recovery and branding."""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import unittest
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch

import httpx
import psycopg
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.exc import OperationalError
from telegram_harness import TOKEN, USER, TelegramHarness

from app.core.config import Settings
from app.core.logging import JsonLogFormatter
from app.db.models import TelegramUpdate, WhatsAppMessage
from app.factory import create_app
from app.messaging.conversation import process_inbound_message
from app.messaging.outbox import process_next_reply, retry_failed_replies
from app.telegram import branding
from app.telegram.client import TelegramError
from app.telegram.inbox import (
    MAX_ATTEMPTS,
    accept_updates,
    expire_updates,
    process_next_update,
    release_claims,
    retry_failed_updates,
)
from app.telegram.worker import BotLease, TelegramReceiver

WEBHOOK_URL = "https://bot.civichelp.example/api/v1/webhooks/telegram"
SECRET = "webhook-secret-for-offline-tests-0123456789"
PROCESS = "app.telegram.inbox.process_inbound_message"
PG_URL = os.getenv(
    "LIVE_PG_URL", "postgresql+psycopg://civicpulse:civicpulse_dev_change_me@127.0.0.1:5432/civicpulse"
)


def _pg_reachable() -> bool:
    try:
        with psycopg.connect(PG_URL.replace("+psycopg", ""), connect_timeout=2):
            return True
    except Exception:
        return False


class TelegramInfrastructureTest(TelegramHarness):
    def rows(self) -> list[TelegramUpdate]:
        with self.sessions() as db:
            return list(db.scalars(select(TelegramUpdate).order_by(TelegramUpdate.update_id)))

    def due(self) -> None:
        """Skip the waiting time of every retry."""
        with self.sessions() as db:
            db.execute(update(TelegramUpdate).values(next_attempt_at=None))
            db.execute(update(WhatsAppMessage).values(dispatch_ready_at=None))
            db.commit()

    def webhook_settings(self) -> Settings:
        return self.settings.model_copy(update={
            "telegram_mode": "webhook", "telegram_webhook_url": WEBHOOK_URL, "telegram_webhook_secret": SECRET,
        })

    # Receiving

    def test_update_is_saved_encrypted_before_telegram_is_told(self) -> None:
        self.telegram.push(text="Garbage near the temple")
        with patch("app.telegram.worker.accept_updates", side_effect=OperationalError("x", {}, Exception())):
            with self.assertRaises(OperationalError):
                self.poller.poll_once()
        self.assertIsNone(self.poller.offset)
        self.poller.poll_once()
        row = self.rows()[0]
        self.assertEqual((row.status, row.bot_id), ("pending", 7000000001))
        self.assertNotIn("Garbage", row.payload_encrypted or "")
        self.assertNotIn(str(USER), f"{row.payload_encrypted}{row.sender_digest}")
        self.assertEqual(self.poller.offset, row.update_id + 1)
        process_next_update(self.settings, self.http)
        row = self.rows()[0]
        self.assertEqual((row.status, row.payload_encrypted), ("processed", None))

    def test_same_update_is_saved_once_per_bot(self) -> None:
        self.telegram.push(text="hello")
        accept_updates(self.settings, self.telegram.updates * 2)
        accept_updates(self.settings, self.telegram.updates)
        self.assertEqual(len(self.rows()), 1)
        other = self.settings.model_copy(update={"telegram_bot_token": TOKEN.replace("7000000001", "7000000002")})
        accept_updates(other, self.telegram.updates)
        self.assertEqual([row.bot_id for row in self.rows()], [7000000001, 7000000002])

    def test_unexpected_content_does_not_stop_the_next_message(self) -> None:
        self.telegram.push(photo=[{"file_id": "x", "width": "wide", "height": 1}])
        self.telegram.push(text="/start", user=USER + 1)
        self.run_bot()
        self.assertEqual([row.status for row in self.rows()], ["pending", "processed"])
        self.assertEqual(self.telegram.sent[-1]["chat_id"], USER + 1)

    # Processing

    def test_failures_back_off_and_do_not_block_other_citizens(self) -> None:
        self.telegram.push(text="first")
        self.telegram.push(text="second")
        self.telegram.push(text="/start", user=USER + 1)

        def broken(*args: Any, **kwargs: Any) -> dict[str, Any]:
            if kwargs["raw_message"]["from_user_id"] == f"TG.{USER}":
                raise RuntimeError("boom")
            return process_inbound_message(*args, **kwargs)

        waits = []
        with patch(PROCESS, side_effect=broken):
            self.run_bot()
            self.assertEqual([row.status for row in self.rows()], ["pending", "pending", "processed"])
            # The second message waits for the first one from the same citizen.
            self.assertEqual([row.attempt_count for row in self.rows()], [1, 0, 1])
            for _ in range(MAX_ATTEMPTS - 1):
                due_at = self.rows()[0].next_attempt_at
                assert due_at is not None
                waits.append((due_at.replace(tzinfo=UTC) - datetime.now(UTC)).total_seconds())
                self.due()
                process_next_update(self.settings, self.http)
        self.assertEqual(waits, sorted(waits))
        self.assertGreater(waits[-1], 60)
        first = self.rows()[0]
        self.assertEqual((first.status, first.last_error), ("failed", "RuntimeError"))
        self.assertIn("send it again", self.telegram.sent[-1]["text"])

        # After the fault is fixed, the operator queues it again and it is answered.
        self.assertEqual(retry_failed_updates(self.settings), 1)
        self.run_bot()
        self.assertEqual({row.status for row in self.rows()}, {"processed"})

    def test_interrupted_update_continues_after_a_restart_and_cannot_loop_forever(self) -> None:
        self.telegram.push(text="/start")
        self.poller.poll_once()
        for attempt in range(MAX_ATTEMPTS):
            with patch(PROCESS, side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                process_next_update(self.settings, self.http)
            self.assertFalse(process_next_update(self.settings, self.http), "still claimed")
            release_claims(self.settings)
            self.assertEqual(self.rows()[0].attempt_count, attempt + 1)
        self.assertTrue(process_next_update(self.settings, self.http))
        self.assertEqual((self.rows()[0].status, self.rows()[0].last_error), ("failed", "Interrupted"))

    def test_button_press_is_answered_once(self) -> None:
        self.telegram.tap("accept_en")
        with patch(PROCESS, side_effect=RuntimeError):
            self.run_bot()
            self.due()
            self.run_bot()
        self.assertEqual(self.telegram.calls.count("answerCallbackQuery"), 1)

    def test_old_content_is_erased(self) -> None:
        self.telegram.push(text="hello")
        with patch(PROCESS, side_effect=RuntimeError):
            self.run_bot()
        with self.sessions() as db:
            db.execute(update(TelegramUpdate).values(
                status="failed", received_at=datetime.now(UTC) - timedelta(days=8)))
            db.commit()
        expire_updates(self.settings)
        self.assertEqual(self.rows()[0].payload_encrypted, None)
        self.assertEqual(retry_failed_updates(self.settings), 0)
        with self.sessions() as db:
            db.execute(update(TelegramUpdate).values(received_at=datetime.now(UTC) - timedelta(days=31)))
            db.commit()
        expire_updates(self.settings)
        self.assertEqual(self.rows(), [])

    # Replying

    def test_rate_limit_pauses_every_reply(self) -> None:
        self.telegram.push(text="/start")
        self.telegram.push(text="/start", user=USER + 1)
        self.telegram.next_error = httpx.Response(
            429, json={"ok": False, "error_code": 429, "parameters": {"retry_after": 40}})
        self.run_bot()
        self.assertEqual(self.telegram.sent, [])
        with self.sessions() as db:
            ready = list(db.scalars(select(WhatsAppMessage.dispatch_ready_at).where(
                WhatsAppMessage.direction == "outbound")))
        self.assertEqual(len(ready), 2)
        for value in ready:
            assert value is not None
            self.assertGreater(value.replace(tzinfo=UTC), datetime.now(UTC) + timedelta(seconds=35))
        self.due()
        self.run_bot()
        self.assertEqual([message["chat_id"] for message in self.telegram.sent], [USER, USER + 1])

    def test_undelivered_reply_can_be_recovered_but_an_uncertain_one_is_never_repeated(self) -> None:
        def status() -> list[str]:
            with self.sessions() as db:
                return list(db.scalars(select(WhatsAppMessage.delivery_status).where(
                    WhatsAppMessage.direction == "outbound").order_by(WhatsAppMessage.message_id)))

        self.telegram.push(text="/start")
        for _ in range(9):
            self.telegram.next_error = httpx.ConnectError("offline")
            self.run_bot()
            self.due()
        self.assertEqual(status(), ["failed"])
        self.telegram.next_error = None
        self.assertEqual(retry_failed_replies(self.settings), 1)
        self.run_bot()
        self.assertEqual((status(), len(self.telegram.sent)), (["sent"], 1))

        self.telegram.next_error = httpx.ReadTimeout("lost")
        self.telegram.push(text="/start")
        self.run_bot()
        self.assertEqual(status(), ["sent", "failed"])
        self.assertEqual(retry_failed_replies(self.settings), 0)

    # Receiving modes

    def test_identity_must_match_the_token(self) -> None:
        self.assertEqual(self.poller.connect(), "civichelp_test_bot")
        self.telegram.bot_id = 42
        with self.assertRaises(TelegramError) as caught:
            self.poller.connect()
        self.assertEqual(caught.exception.kind, "credential")

    def test_each_mode_turns_the_other_off(self) -> None:
        webhook = TelegramReceiver(self.webhook_settings(), self.http)
        webhook.connect()
        self.assertEqual(self.telegram.webhook["url"], WEBHOOK_URL)
        self.assertEqual(self.telegram.webhook["secret_token"], SECRET)
        self.assertFalse(self.telegram.webhook["drop_pending_updates"])
        self.assertEqual(webhook.check_webhook()["webhook_waiting"], 0)
        with self.assertRaises(TelegramError) as caught:
            self.poller.poll_once()
        self.assertEqual(caught.exception.code, 409)
        self.poller.connect()
        self.poller.poll_once()
        with self.assertRaises(TelegramError) as caught:
            webhook.check_webhook()
        self.assertEqual(caught.exception.code, 409)

    def test_webhook_settings_are_checked(self) -> None:
        good = {"telegram_bot_token": TOKEN, "telegram_mode": "webhook",
                "telegram_webhook_url": WEBHOOK_URL, "telegram_webhook_secret": SECRET}
        Settings(app_env="test", **good)  # type: ignore[arg-type]
        for name, value in (
            ("telegram_mode", "both"), ("telegram_webhook_secret", "short"), ("telegram_webhook_secret", "x y" * 20),
            ("telegram_webhook_url", WEBHOOK_URL.replace("https", "http")),
            ("telegram_webhook_url", "https://bot.civichelp.example/other"),
            ("telegram_webhook_url", WEBHOOK_URL.replace(".example", ".example:9000")),
        ):
            with self.subTest(name=name, value=value), self.assertRaises(ValidationError):
                Settings(app_env="test", **good | {name: value})  # type: ignore[arg-type]

    def test_webhook_accepts_only_telegram_and_answers_after_saving(self) -> None:
        path = "/api/v1/webhooks/telegram"
        self.telegram.push(text="/start")
        body = self.telegram.updates.pop()
        header = {"X-Telegram-Bot-Api-Secret-Token": SECRET}

        polling = create_app(self.settings)
        polling.state.telegram_http_client = self.http
        with TestClient(polling) as client:
            self.assertEqual(client.post(path, json=body, headers=header).status_code, 404)

        app = create_app(self.webhook_settings())
        app.state.telegram_http_client = self.http
        self.telegram.calls.clear()
        with TestClient(app) as client:
            self.assertEqual(client.post(path, json=body).status_code, 403)
            wrong = {"X-Telegram-Bot-Api-Secret-Token": SECRET[:-1] + "x"}
            self.assertEqual(client.post(path, json=body, headers=wrong).status_code, 403)
            self.assertEqual(client.post(path, content=b"[]", headers=header).status_code, 400)
            self.assertEqual(client.post(path, content=b" " * 1_100_000, headers=header).status_code, 413)
            self.assertEqual(self.rows(), [])
            with patch("app.telegram.webhook.accept_updates", side_effect=OperationalError("x", {}, Exception())):
                self.assertEqual(client.post(path, json=body, headers=header).status_code, 503)
            for _ in range(2):
                self.assertEqual(client.post(path, json=body, headers=header).status_code, 200)
            deadline = time.monotonic() + 15
            while not self.telegram.sent:
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.05)
        self.assertEqual(len(self.rows()), 1)
        self.assertNotIn("getUpdates", self.telegram.calls)

    # Operation

    def test_logs_are_structured_and_hide_the_token(self) -> None:
        record = logging.LogRecord("t", logging.INFO, "", 0, f"GET /bot{TOKEN}/getMe", (), None)
        record.fields = {"update_id": 7, "address": TOKEN}
        entry = json.loads(JsonLogFormatter().format(record))
        self.assertEqual(entry["update_id"], 7)
        self.assertNotIn(TOKEN, json.dumps(entry))

        with self.assertLogs("app.telegram.inbox", "INFO") as logs:
            self.telegram.push(text="My number is 9876543210")
            self.run_bot()
        text = JsonLogFormatter().format(logs.records[-1])
        self.assertEqual(json.loads(text)["attempt"], 1)
        self.assertNotIn("9876543210", text)
        self.assertNotIn(str(USER), text)

    def test_branding_is_sent_once_and_fits_telegrams_limits(self) -> None:
        for text in branding.SHORT_DESCRIPTION.values():
            self.assertLessEqual(len(text), 120)
        for text in branding.DESCRIPTION.values():
            self.assertLessEqual(len(text), 512)
        self.assertEqual(len(branding.apply_branding(self.settings, self.http)), 8)
        self.assertEqual(self.telegram.profile["Name", ""], {"name": "CivicHelp"})
        self.assertEqual(self.telegram.profile["Commands", "kn"][1]["description"], "ನಾಗರಿಕ ಸಮಸ್ಯೆ ತಿಳಿಸಿ")
        self.assertEqual(branding.apply_branding(self.settings, self.http), [])


@unittest.skipUnless(_pg_reachable(), "Live PostgreSQL server not reachable")
class BotLeaseTest(unittest.TestCase):
    def test_only_one_server_runs_the_bot_and_another_takes_over(self) -> None:
        # A test bot number, so the running bot's lock is not touched.
        settings = Settings(app_env="test", database_url=PG_URL, telegram_bot_token=TOKEN)
        first, second = BotLease(settings), BotLease(settings)
        try:
            self.assertTrue(first.hold())
            self.assertTrue(first.hold())
            self.assertFalse(second.hold())
            first.release()
            self.assertTrue(second.hold())
            # The lock ends with its connection, as when a server stops suddenly.
            assert second._connection is not None
            pid = second._connection.connection.driver_connection.info.backend_pid  # type: ignore[union-attr]
            with psycopg.connect(PG_URL.replace("+psycopg", ""), autocommit=True) as admin:
                admin.execute("SELECT pg_terminate_backend(%s)", (pid,))
            time.sleep(0.2)
            self.assertTrue(first.hold())
            self.assertFalse(second.hold())
        finally:
            first.release()
            second.release()


class ParallelWorkersTest(TelegramHarness):
    def test_many_workers_process_each_update_once(self) -> None:
        for number in range(12):
            self.telegram.push(text="/start", user=USER + number % 4)
        self.poller.poll_once()
        handled: list[str] = []

        def record(_db: Any, *, raw_message: dict[str, Any], **_: Any) -> dict[str, Any]:
            handled.append(raw_message["id"])
            time.sleep(0.01)
            return {}

        def work() -> None:
            idle = 0
            while idle < 20:
                try:
                    idle = 0 if process_next_update(self.settings, self.http) else idle + 1
                except OperationalError:
                    idle += 1
                time.sleep(0.01)

        with patch(PROCESS, side_effect=record):
            threads = [threading.Thread(target=work) for _ in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=60)
        self.assertEqual((len(handled), len(set(handled))), (12, 12))
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(TelegramUpdate).where(
                TelegramUpdate.status == "processed")), 12)
        self.assertFalse(process_next_reply(self.settings, self.http))
