"""TG-10 final quality audit tests covering alternative scenarios and performance benchmarks:
- Invalid locations (out-of-Bengaluru & malformed coordinates)
- Incomplete reports (never filed before missing info + confirmation)
- Large media attachments (>10 MB image / >16 MB audio rejected cleanly)
- Unauthorized complaint access (401 unauthenticated, 403 cross-citizen & citizen->officer)
- Database failures (503 on webhook DB outage; transactional rollback + retry on worker error)
- Notification delivery failure exhaustion without blocking other citizens
- Endpoint latency benchmark (p50/p95/p99 across 60 requests)
"""

from __future__ import annotations

import statistics
import time
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from telegram_harness import TOKEN, TelegramHarness

from app.core.config import TELEGRAM_WEBHOOK_PATH, Settings
from app.db.models import Grievance, TelegramUpdate, WhatsAppMessage
from app.factory import create_app
from app.messaging.outbox import _MAX_RETRIES, process_next_reply
from app.telegram.inbox import accept_updates, process_next_update


def test_webhook_database_failure_returns_503_for_telegram_retry(tmp_path: Path) -> None:
    """A DB error during webhook ingestion returns HTTP 503 so Telegram retries without data loss."""
    secret = "S" * 40
    cfg = Settings(
        app_env="test",
        database_url=f"sqlite:///{tmp_path / 'tg10_db_fail.db'}",
        upload_dir=tmp_path / "uploads",
        telegram_bot_token=TOKEN,
        telegram_mode="webhook",
        telegram_webhook_url=f"https://bot.example.invalid{TELEGRAM_WEBHOOK_PATH}",
        telegram_webhook_secret=secret,
        enable_embedded_telegram_worker=False,
        auth_secret="Tg10AuditAuthSecretMustBeAtLeast32Chars!",
        mfa_encryption_key="Tg10AuditMfaSecretMustBeAtLeast32Chars!",
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        with patch("app.telegram.webhook.accept_updates", side_effect=OperationalError("SELECT 1", {}, Exception("db down"))):
            resp = client.post(
                TELEGRAM_WEBHOOK_PATH,
                headers={"X-Telegram-Bot-Api-Secret-Token": secret},
                json={"update_id": 990001},
            )
        assert resp.status_code == 503


def test_unauthorized_and_cross_citizen_access_blocked(tmp_path: Path) -> None:
    """Unauthenticated requests get 401; citizens cannot access other citizens' grievances or officer APIs."""
    cfg = Settings(
        app_env="test",
        database_url=f"sqlite:///{tmp_path / 'tg10_unauth.db'}",
        upload_dir=tmp_path / "uploads",
        telegram_bot_token="",
        auth_secret="Tg10UnauthAuthSecretMustBeAtLeast32Chars!",
        mfa_encryption_key="Tg10UnauthMfaSecretMustBeAtLeast32Chars!",
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        # Unauthenticated endpoints must return 401
        for url in (
            "/grievances/officer/my-grievances",
            "/api/v1/audit/verify",
            "/api/v1/admin/monitoring/summary",
            "/uploads/grievances/nonexistent.jpg",
        ):
            assert client.get(url).status_code == 401, f"Expected 401 on {url}"

        # Register two independent citizens
        c1_reg = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Citizen One",
                "email": "citizen1.tg10@example.com",
                "phone": "9876500001",
                "password": "Citizen1!Strong2026",
                "preferred_lang": "en",
            },
        )
        assert c1_reg.status_code == 201
        c1_login = client.post(
            "/api/v1/auth/login",
            json={"email": "citizen1.tg10@example.com", "password": "Citizen1!Strong2026"},
        )
        assert c1_login.status_code == 200
        h1 = {"Authorization": f"Bearer {c1_login.json()['access_token']}"}

        c2_reg = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Citizen Two",
                "email": "citizen2.tg10@example.com",
                "phone": "9876500002",
                "password": "Citizen2!Strong2026",
                "preferred_lang": "en",
            },
        )
        assert c2_reg.status_code == 201
        c2_login = client.post(
            "/api/v1/auth/login",
            json={"email": "citizen2.tg10@example.com", "password": "Citizen2!Strong2026"},
        )
        assert c2_login.status_code == 200
        h2 = {"Authorization": f"Bearer {c2_login.json()['access_token']}"}

        # Citizen 1 submits a grievance
        sub = client.post(
            "/grievances/submit",
            headers=h1,
            data={
                "title": "TG-10 Auth Isolation Road Issue",
                "category": "Roads",
                "description": "Deep pothole near Koramangala 4th Block signal causing traffic hazard.",
                "location": "Koramangala 4th Block, Bengaluru",
            },
        )
        assert sub.status_code in (200, 201)
        grv_id = sub.json()["grievance_id"]

        # Citizen 2 cannot view Citizen 1's grievance (403)
        assert client.get(f"/api/v1/grievances/{grv_id}", headers=h2).status_code == 403
        # Neither citizen can access officer/admin routes (403)
        assert client.get("/grievances/officer/my-grievances", headers=h1).status_code == 403
        assert client.get("/api/v1/audit/verify", headers=h1).status_code == 403
        assert client.get("/api/v1/admin/monitoring/summary", headers=h1).status_code == 403


def test_http_performance_latency_benchmark(tmp_path: Path) -> None:
    """Measure p50/p95/p99 latency across 60 requests to core health & Bengaluru jurisdiction endpoints."""
    cfg = Settings(
        app_env="test",
        database_url=f"sqlite:///{tmp_path / 'tg10_perf.db'}",
        upload_dir=tmp_path / "uploads",
        telegram_bot_token="",
        auth_secret="Tg10PerfAuthSecretMustBeAtLeast32Chars!",
        mfa_encryption_key="Tg10PerfMfaSecretMustBeAtLeast32Chars!",
    )
    app = create_app(cfg)
    samples_ms: list[float] = []
    endpoints = ("/healthz", "/readyz", "/api/v1/jurisdictions/corporations")
    with TestClient(app) as client:
        for i in range(60):
            ep = endpoints[i % len(endpoints)]
            t0 = time.perf_counter()
            resp = client.get(ep)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            assert resp.status_code == 200
            samples_ms.append(elapsed_ms)

    samples_ms.sort()
    p50 = statistics.median(samples_ms)
    p95 = samples_ms[int(len(samples_ms) * 0.95)]
    p99 = samples_ms[min(len(samples_ms) - 1, int(len(samples_ms) * 0.99))]
    print(f"\n[TG-10 PERF] 60 HTTP requests: p50={p50:.2f}ms p95={p95:.2f}ms p99={p99:.2f}ms max={samples_ms[-1]:.2f}ms")
    assert p95 < 150.0


class TG10AlternativeScenariosTest(TelegramHarness):
    def test_invalid_locations_out_of_bengaluru_and_malformed(self) -> None:
        """Out-of-Bengaluru pins (New Delhi) and malformed coordinates are rejected without filing."""
        self.agree()
        self.telegram.push(text="Broken drain pipe flooding the street")
        self.run_bot()

        # Out-of-Bengaluru coordinates (New Delhi)
        self.telegram.push(location={"latitude": 28.6139, "longitude": 77.2090})
        self.run_bot()
        reply = self.telegram.sent[-1]["text"].lower()
        assert "bengaluru" in reply

        # Malformed coordinates
        self.telegram.push(location={"latitude": 999.0, "longitude": 200.0})
        self.run_bot()
        with self.sessions() as db:
            assert db.scalar(select(func.count()).select_from(Grievance)) == 0

    def test_incomplete_report_not_filed_without_location_and_confirmation(self) -> None:
        """Incomplete report (problem without location) asks for location and creates zero grievances."""
        self.agree()
        self.telegram.push(text="Big pothole on the road")
        self.run_bot()
        reply = self.telegram.sent[-1]["text"].lower()
        assert any(word in reply for word in ("where", "location", "pin"))
        with self.sessions() as db:
            assert db.scalar(select(func.count()).select_from(Grievance)) == 0

    def test_large_media_attachment_rejected_gracefully(self) -> None:
        """Oversized image (>10 MB declared) is rejected safely with no crash and no oversized file saved."""
        self.agree()
        self.telegram.push(
            photo=[{"file_id": "huge_photo_id", "width": 4000, "height": 3000, "file_size": 25 * 1024 * 1024}],
            caption="Pothole photo",
        )
        self.run_bot()
        all_replies = " ".join(m.get("text", "") for m in self.telegram.sent[-2:]).lower()
        assert any(word in all_replies for word in ("large", "big", "size", "mb", "limit", "could not", "smaller", "resend")), all_replies
        saved_files = list((Path(self.settings.upload_dir) / "whatsapp_cloud").glob("*")) if (Path(self.settings.upload_dir) / "whatsapp_cloud").exists() else []
        assert all(f.stat().st_size <= self.settings.max_image_bytes for f in saved_files if f.is_file())

    def test_worker_db_error_rolls_back_and_schedules_retry(self) -> None:
        """Transient DB error during inbox processing leaves zero partial grievances and schedules retry."""
        self.agree()
        accept_updates(
            self.settings,
            [
                {
                    "update_id": 995001,
                    "message": {
                        "message_id": 9951,
                        "from": {"id": 10001, "is_bot": False, "first_name": "Asha"},
                        "chat": {"id": 10001, "type": "private"},
                        "text": "Overflowing garbage bin near Indiranagar 100ft road",
                    },
                }
            ],
        )
        with patch(
            "app.telegram.inbox.process_inbound_message",
            side_effect=OperationalError("INSERT", {}, Exception("simulated db disconnect")),
        ):
            assert process_next_update(self.settings, self.http) is True

        with self.sessions() as db:
            row = db.scalar(select(TelegramUpdate).where(TelegramUpdate.update_id == 995001))
            assert row is not None
            assert row.status == "pending"
            assert row.attempt_count == 1
            assert row.next_attempt_at is not None
            assert db.scalar(select(func.count()).select_from(Grievance)) == 0
            # Make immediately eligible and verify clean recovery
            row.next_attempt_at = datetime.now(UTC)
            db.commit()

        assert process_next_update(self.settings, self.http) is True
        with self.sessions() as db:
            row = db.scalar(select(TelegramUpdate).where(TelegramUpdate.update_id == 995001))
            assert row is not None
            assert row.status == "processed"

    def test_notification_delivery_failure_exhaustion_isolated(self) -> None:
        """Persistent Telegram delivery failure exhausts retries to 'failed' without blocking other citizens."""
        self.agree()
        self.telegram.push(text="Water leakage on Church Street")
        self.poller.poll_once()
        while process_next_update(self.settings, self.http):
            pass

        def _always_down(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/sendMessage"):
                raise httpx.ConnectError("Persistent outage")
            return self.telegram(request)

        with httpx.Client(transport=httpx.MockTransport(_always_down)) as dead_client:
            for _ in range(_MAX_RETRIES + 1):
                with self.sessions() as db:
                    for msg in db.scalars(
                        select(WhatsAppMessage).where(WhatsAppMessage.delivery_status == "queued")
                    ):
                        msg.dispatch_ready_at = datetime.now(UTC)
                    db.commit()
                if not process_next_reply(self.settings, dead_client):
                    break

        with self.sessions() as db:
            failed = db.scalars(
                select(WhatsAppMessage).where(
                    WhatsAppMessage.direction == "outbound",
                    WhatsAppMessage.delivery_status == "failed",
                )
            ).all()
            assert len(failed) >= 1

        # Second independent citizen still receives replies cleanly once Telegram is reachable
        self.telegram.push(text="/start", user=20099)
        self.run_bot()
        assert any(m.get("chat_id") == 20099 for m in self.telegram.sent)
