"""TG-04 on real PostgreSQL: many Telegram users file at once, each exactly once, each only their own.

Runs on a scratch database that is created, migrated to head and dropped. The live data is not touched.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import httpx
import psycopg
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from telegram_harness import TOKEN, FakeTelegram, TelegramHarness

from app.core.config import Settings
from app.db.base import build_engine, create_session_factory
from app.db.models import Grievance, WhatsAppSession
from app.db.models.telegram import TelegramUpdate
from app.factory import create_app
from app.messaging.outbox import process_next_reply
from app.messaging.security import telegram_identity_digest
from app.telegram.inbox import process_next_update
from app.telegram.worker import TelegramReceiver

BASE = os.getenv(
    "LIVE_PG_URL", "postgresql+psycopg://civicpulse:civicpulse_dev_change_me@127.0.0.1:5432/civicpulse"
)
SCRATCH = "tg04_concurrency"
USERS = [910000000 + n for n in range(12)]
WORKERS = 4
PIN = {"latitude": 12.9279, "longitude": 77.6271}
BACKEND = Path(__file__).resolve().parents[1]


def _admin_url() -> str:
    return BASE.replace("postgresql+psycopg://", "postgresql://")


def _reachable() -> bool:
    try:
        with psycopg.connect(_admin_url(), connect_timeout=2):
            return True
    except Exception:
        return False


class LockedTelegram(FakeTelegram):
    """The fake server is shared by worker threads, so one request at a time."""

    def __init__(self) -> None:
        super().__init__()
        self.lock = threading.Lock()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        with self.lock:
            return super().__call__(request)


class ParallelTelegramUsersTest(TelegramHarness):
    def setUp(self) -> None:
        if os.getenv("TG04_LIVE") != "1" or not _reachable():
            self.skipTest("Set TG04_LIVE=1 with PostgreSQL running to run this test.")
        self.temp_dir = tempfile.TemporaryDirectory()
        self._drop()
        with psycopg.connect(_admin_url(), autocommit=True) as conn:
            conn.execute(f"CREATE DATABASE {SCRATCH}")
        url = BASE.rsplit("/", 1)[0] + f"/{SCRATCH}"
        subprocess.run(  # noqa: S603
            [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True,
            env=os.environ | {"ALEMBIC_DATABASE_URL": url}, capture_output=True,
        )
        self.settings = Settings(
            app_env="test", database_url=url, upload_dir=Path(self.temp_dir.name) / "uploads",
            seed_demo_data=False, telegram_bot_token=TOKEN,
            messaging_identity_key="TelegramTestSalt!2026!StrongKeyForTests",
            auth_secret="TelegramAuthSecret!2026!LongKey", mfa_encryption_key="TelegramMfaSecret!2026!LongKey",
            whisper_enabled=False,
        )
        with TestClient(create_app(self.settings.model_copy(update={"telegram_bot_token": ""}))):
            pass  # Seeds wards, agencies and roles.
        self.telegram = LockedTelegram()
        self.http = httpx.Client(transport=httpx.MockTransport(self.telegram))
        self.poller = TelegramReceiver(self.settings, self.http)
        self.sessions = create_session_factory(self.settings.database_url)

    def tearDown(self) -> None:
        if not hasattr(self, "http"):
            return
        self.http.close()
        build_engine(self.settings.database_url).dispose()
        self._drop()
        self.temp_dir.cleanup()

    @staticmethod
    def _drop() -> None:
        with psycopg.connect(_admin_url(), autocommit=True) as conn:
            conn.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s", (SCRATCH,)
            )
            conn.execute(f"DROP DATABASE IF EXISTS {SCRATCH}")

    def run_in_parallel(self) -> None:
        """Save what Telegram holds, then let several workers process it at the same moment."""
        self.poller.poll_once()
        errors: list[BaseException] = []

        def work(step: Any) -> None:
            try:
                idle_since = time.monotonic()
                while time.monotonic() - idle_since < 1.0:
                    if step(self.settings, self.http):
                        idle_since = time.monotonic()
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        for step in (process_next_update, process_next_reply):
            threads = [threading.Thread(target=work, args=(step,)) for _ in range(WORKERS)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=120)
        self.assertEqual(errors, [])

    def last_buttons(self, user: int) -> list[str]:
        mine = [m for m in self.telegram.sent if m.get("chat_id") == user and m.get("reply_markup")]
        rows = mine[-1]["reply_markup"].get("inline_keyboard", [])
        return [button["callback_data"] for row in rows for button in row]

    def test_twelve_citizens_file_at_once_and_each_complaint_is_their_own(self) -> None:
        for user in USERS:
            self.telegram.push(text="/start", user=user)
        self.run_in_parallel()
        for user in USERS:
            self.telegram.tap("accept_en", user=user)
        self.run_in_parallel()
        for n, user in enumerate(USERS):
            self.telegram.push(text=f"Garbage pile number {n} near the bus stop has not been cleared", user=user)
        self.run_in_parallel()
        for user in USERS:
            self.telegram.push(location=PIN, user=user)
        self.run_in_parallel()

        for n, user in enumerate(USERS):
            confirm = next(b for b in self.last_buttons(user) if b.startswith("submit_grievance:"))
            self.telegram.tap(confirm, user=user)
            self.telegram.tap(confirm, user=user)  # Pressed twice.
            if n % 2:
                self.telegram.updates.append(dict(self.telegram.updates[-1]))  # Delivered twice.
        self.run_in_parallel()

        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(TelegramUpdate).where(
                TelegramUpdate.status != "processed")), 0)
            grievances = db.scalars(select(Grievance)).all()
            owner = {
                user: db.scalar(select(WhatsAppSession.citizen_id).where(
                    WhatsAppSession.phone_hmac == telegram_identity_digest(f"TG.{user}", self.settings)))
                for user in USERS
            }
        self.assertEqual(len(grievances), len(USERS))
        self.assertEqual(len({g.tracking_code for g in grievances}), len(USERS))
        self.assertEqual({g.citizen_id for g in grievances}, set(owner.values()))
        by_code = {g.tracking_code: g for g in grievances}

        for n, user in enumerate(USERS):
            texts = [str(m.get("text")) for m in self.telegram.sent if m.get("chat_id") == user]
            registered = [t for t in texts if t.startswith("Your complaint is registered")]
            self.assertEqual(len(registered), 1, user)
            code = re.search(r"CP-BLR-\d{4}-\d+", registered[0])
            assert code is not None
            self.assertEqual(by_code[code.group(0)].citizen_id, owner[user], "A reply went to the wrong person.")
            self.assertIn(f"number {n} ", by_code[code.group(0)].description)
            self.assertTrue(any("already registered" in t for t in texts), user)

        with TestClient(create_app(self.settings.model_copy(update={"telegram_bot_token": ""}))) as client:
            self.sign_in_officer(client)
            rows = client.get("/grievances/officer/my-grievances").raise_for_status().json()["grievances"]
        self.assertTrue(set(by_code) <= {row["tracking_code"] for row in rows})
