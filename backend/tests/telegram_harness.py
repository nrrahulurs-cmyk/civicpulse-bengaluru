"""A fake Telegram Bot API and a ready database, shared by the messaging tests."""

from __future__ import annotations

import io
import json
import tempfile
import time
import unittest
import wave
from pathlib import Path
from typing import Any
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import httpx
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select

from app.auth.bootstrap import bootstrap_staff_account
from app.auth.mfa import compute_totp
from app.core.config import Settings
from app.db.base import Base, build_engine, create_session_factory
from app.db.models import Grievance
from app.factory import create_app
from app.messaging.outbox import process_next_reply
from app.telegram.inbox import process_next_update, reset_sender_rate_limiter
from app.telegram.worker import TelegramReceiver

TOKEN = "7000000001:AAExampleTokenForOfflineTestsOnly0000000"
USER = 900100200


def photo_bytes() -> bytes:
    image = Image.new("RGB", (64, 64), (90, 90, 90))
    exif = image.getexif()
    exif[0x010E] = "private location note"
    out = io.BytesIO()
    image.save(out, "JPEG", exif=exif)
    return out.getvalue()


def move(client: TestClient, grievance_id: int, *statuses: str, remark: str = "") -> dict[str, Any]:
    """Take a complaint through the given statuses as the signed-in officer, and return the last answer."""
    answer: dict[str, Any] = {}
    for name in statuses:
        answer = client.put(
            f"/grievances/officer/grievances/{grievance_id}/status", json={"status": name, "remark": remark},
        ).raise_for_status().json()
    return answer


def voice_bytes() -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as recording:
        recording.setnchannels(1)
        recording.setsampwidth(2)
        recording.setframerate(16000)
        recording.writeframes(bytes(32000))
    return out.getvalue()


class FakeTelegram:
    def __init__(self) -> None:
        self.updates: list[dict[str, Any]] = []
        self.sent: list[dict[str, Any]] = []
        self.calls: list[str] = []
        self.next_error: httpx.Response | Exception | None = None
        self.next_id = 1
        self.webhook: dict[str, Any] = {"url": ""}
        self.profile: dict[tuple[str, str], Any] = {}
        self.photos = 0
        self.bot_id = 7000000001
        self.files = {"voice": ("voice/file_2.wav", voice_bytes())}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith(f"/file/bot{TOKEN}/"):
            path = request.url.path.removeprefix(f"/file/bot{TOKEN}/")
            return httpx.Response(200, content=dict(self.files.values()).get(path) or photo_bytes())
        assert request.url.host == "api.telegram.org"
        method = request.url.path.removeprefix(f"/bot{TOKEN}/")
        self.calls.append(method)
        if method in ("sendMessage", "sendPhoto"):
            if self.next_error is not None:
                error, self.next_error = self.next_error, None
                if isinstance(error, Exception):
                    raise error
                return error
            self.sent.append(
                json.loads(request.content) if method == "sendMessage" else {"photo": request.content}
            )
            self.next_id += 1
            return self._ok({"message_id": self.next_id})
        if method == "getUpdates":
            if self.webhook["url"]:
                return httpx.Response(409, json={"ok": False, "error_code": 409})
            offset = json.loads(request.content).get("offset", 0)
            self.updates = [update for update in self.updates if update["update_id"] >= offset]
            return self._ok(self.updates)
        if method == "getMe":
            return self._ok({"id": self.bot_id, "is_bot": True, "first_name": "Test", "username": "civichelp_test_bot"})
        if method == "getFile":
            path, _ = self.files.get(json.loads(request.content)["file_id"], ("photos/file_1.jpg", b""))
            return self._ok({"file_path": path})
        if method == "setWebhook":
            self.webhook = json.loads(request.content)
        if method == "deleteWebhook":
            self.webhook = {"url": ""}
        if method == "getWebhookInfo":
            return self._ok({"url": self.webhook["url"], "pending_update_count": 0})
        if method == "getUserProfilePhotos":
            return self._ok({"total_count": self.photos, "photos": []})
        if method == "setMyProfilePhoto":
            assert b"attach://picture" in request.content and b"image/jpeg" in request.content
            self.photos += 1
        elif method.startswith(("getMy", "setMy")):
            body = json.loads(request.content)
            key = (method[5:], body.pop("language_code", ""))
            if method.startswith("setMy"):
                self.profile[key] = body["commands"] if "commands" in body else body
            else:
                return self._ok(self.profile.get(key, [] if key[0] == "Commands" else {}))
        return self._ok(True)

    @staticmethod
    def _ok(result: Any) -> httpx.Response:
        return httpx.Response(200, json={"ok": True, "result": result})

    def push(self, *, user: int = USER, chat: str = "private", **message: Any) -> int:
        self.next_id += 1
        update_id = 5000 + self.next_id
        self.updates.append({"update_id": update_id, "message": {
            "message_id": self.next_id, "date": int(time.time()),
            "chat": {"id": user, "type": chat}, "from": {"id": user, "is_bot": False, "first_name": "Asha"},
            **message,
        }})
        return update_id

    def tap(self, data: str, *, user: int = USER) -> None:
        self.next_id += 1
        self.updates.append({"update_id": 5000 + self.next_id, "callback_query": {
            "id": f"cb{self.next_id}", "from": {"id": user, "is_bot": False, "first_name": "Asha"},
            "message": {"message_id": 1, "chat": {"id": user, "type": "private"}}, "data": data,
        }})

    def buttons(self) -> list[str]:
        rows = self.sent[-1].get("reply_markup", {}).get("inline_keyboard", [])
        return [button["callback_data"] for row in rows for button in row]


class TelegramHarness(unittest.TestCase):
    def setUp(self) -> None:
        reset_sender_rate_limiter()
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        self.settings = Settings(
            app_env="test", database_url=f"sqlite:///{root / 'tg.db'}", upload_dir=root / "uploads",
            seed_demo_data=False, telegram_bot_token=TOKEN,
            messaging_identity_key="TelegramTestSalt!2026!StrongKeyForTests",
            auth_secret="TelegramAuthSecret!2026!LongKey", mfa_encryption_key="TelegramMfaSecret!2026!LongKey",
            whisper_enabled=False, local_llm_enabled=False, cloudflare_ai_enabled=False,
            telegram_user_rate_limit_max=100,
        )
        Base.metadata.create_all(build_engine(self.settings.database_url))
        # Start once without a token to seed wards, agencies and roles.
        with TestClient(create_app(self.settings.model_copy(update={"telegram_bot_token": ""}))):
            pass
        self.telegram = FakeTelegram()
        self.http = httpx.Client(transport=httpx.MockTransport(self.telegram))
        self.poller = TelegramReceiver(self.settings, self.http)
        self.sessions = create_session_factory(self.settings.database_url)

    def tearDown(self) -> None:
        self.http.close()
        build_engine(self.settings.database_url).dispose()
        self.temp_dir.cleanup()

    def run_bot(self) -> None:
        self.poller.poll_once()
        while process_next_update(self.settings, self.http):
            pass
        while process_next_reply(self.settings, self.http):
            pass

    def agree(self) -> None:
        self.telegram.push(text="/start")
        self.run_bot()
        self.assertIn("Telegram identity", self.telegram.sent[-1]["text"])
        self.assertEqual(self.telegram.buttons(), ["accept_kn", "accept_en", "privacy"])
        self.telegram.tap("accept_en")
        self.run_bot()

    def file_complaint(self) -> Grievance:
        self.agree()
        self.telegram.push(text="Large garbage pile near the bus stop has not been cleared for a week")
        self.run_bot()
        keyboard = self.telegram.sent[-1]["reply_markup"]["keyboard"]
        self.assertTrue(keyboard[0][0]["request_location"])
        self.telegram.push(
            photo=[{"file_id": "small", "width": 10, "height": 10}, {"file_id": "big", "width": 90, "height": 90}],
            caption="Photo of the garbage",
        )
        self.run_bot()
        self.telegram.push(location={"latitude": 12.9279, "longitude": 77.6271})
        self.run_bot()
        confirm = [data for data in self.telegram.buttons() if data.startswith("submit_grievance:")]
        self.assertEqual(len(confirm), 1, self.telegram.sent[-1])
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Grievance)), 0)
        self.telegram.tap(confirm[0])
        self.run_bot()
        with self.sessions() as db:
            grievance = db.scalar(select(Grievance))
            assert grievance is not None
            return grievance

    def sign_in_officer(self, client: TestClient) -> None:
        officer = {"email": "tg.admin@civicpulse.example", "password": "TgAdminStrong!2026"}
        with patch("app.auth.bootstrap.get_settings", return_value=self.settings):
            enrolled = bootstrap_staff_account(
                name="Telegram Admin", employee_code="TG-001",
                email=officer["email"], password=officer["password"],
            )
        challenge = client.post("/auth/officer-login", json=officer).json()["challenge_token"]
        token = client.post("/api/v1/auth/mfa/challenge", json={
            "challenge_token": challenge, "totp_code": compute_totp(parse_qs(urlparse(enrolled["otpauth_uri"]).query)["secret"][0]),
        }).json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
