import os
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.auth.mfa import compute_totp, generate_totp_secret, verify_totp
from app.core.config import Settings
from app.db.base import build_engine
from app.factory import create_app
from workers.ai_worker import run_worker_healthcheck


class CoreInfrastructureTest(unittest.TestCase):
    def _build_test_client(self, temp_path: Path) -> tuple[TestClient, str]:
        db_url = f"sqlite:///{temp_path / 'infra_test.db'}"
        app = create_app(
            Settings(
                app_env="test",
                database_url=db_url,
                upload_dir=temp_path / "uploads",
                seed_demo_data=False,
            )
        )
        return TestClient(app), db_url

    def test_health_and_readiness_endpoints_and_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            client, db_url = self._build_test_client(Path(tmp))
            with client:
                health = client.get("/healthz", headers={"X-Request-ID": "req-test-123"})
                self.assertEqual(health.status_code, 200)
                self.assertEqual(health.json()["status"], "ok")
                self.assertEqual(health.headers.get("X-Request-ID"), "req-test-123")
                self.assertEqual(health.headers.get("X-Content-Type-Options"), "nosniff")
                self.assertEqual(health.headers.get("X-Frame-Options"), "DENY")

                ready = client.get("/readyz")
                self.assertEqual(ready.status_code, 200)
                self.assertEqual(ready.json()["database"], "ok")
                self.assertEqual(ready.json()["database_dialect"], "sqlite")
                self.assertEqual(ready.json()["ml_model"], "loaded")
            build_engine(db_url).dispose()

    def test_standardized_error_envelope_preserves_detail(self):
        with tempfile.TemporaryDirectory() as tmp:
            client, db_url = self._build_test_client(Path(tmp))
            with client:
                unauth = client.get("/grievances/track/999999")
                self.assertEqual(unauth.status_code, 401)
                self.assertEqual(unauth.json()["code"], "ERR_AUTH_REQUIRED")

                reg = client.post(
                    "/api/v1/auth/register",
                    json={
                        "name": "Envelope Tester",
                        "email": "envelope@example.com",
                        "phone": "9988776600",
                        "password": "NammaCivic!2026",
                    },
                )
                self.assertEqual(reg.status_code, 201)

                res = client.get("/grievances/track/999999")
                self.assertEqual(res.status_code, 404)
                body = res.json()
                self.assertIn("detail", body)
                self.assertEqual(body["code"], "ERR_NOT_FOUND")
                self.assertIn("request_id", body)
            build_engine(db_url).dispose()

    def test_production_settings_enforce_guardrails(self):
        with self.assertRaises(ValidationError):
            Settings(app_env="production", auth_secret="short", seed_demo_data=False)

        with self.assertRaises(ValidationError):
            Settings(
                app_env="production",
                auth_secret="dev-only-placeholder-should-never-pass-32",
                mfa_encryption_key="y" * 32,
                oidc_mode="external",
                oidc_issuer_url="https://idp.bengaluru.gov.in/realms/civicpulse",
                seed_demo_data=False,
                allowed_origins="https://civicpulse.bengaluru.gov.in",
            )

        with self.assertRaises(ValidationError):
            Settings(
                app_env="production",
                auth_secret="a" * 32,
                mfa_encryption_key="y" * 32,
                oidc_mode="external",
                oidc_issuer_url="https://idp.bengaluru.gov.in/realms/civicpulse",
                seed_demo_data=True,
                allowed_origins="https://civicpulse.bengaluru.gov.in",
            )

        with self.assertRaises(ValidationError):
            Settings(
                app_env="production",
                auth_secret="a" * 32,
                mfa_encryption_key="y" * 32,
                oidc_mode="embedded_dev",
                oidc_issuer_url="https://idp.bengaluru.gov.in/realms/civicpulse",
                seed_demo_data=False,
                allowed_origins="https://civicpulse.bengaluru.gov.in",
            )

        with self.assertRaises(ValidationError):
            Settings(
                app_env="production",
                auth_secret="a" * 32,
                mfa_encryption_key="y" * 32,
                oidc_mode="external",
                oidc_issuer_url="https://idp.bengaluru.gov.in/realms/civicpulse",
                seed_demo_data=False,
                allowed_origins="*",
            )

        production: dict[str, Any] = {
            "app_env": "production",
            "auth_secret": "X9k!qL2pR7vN4mZ8bW3tY6cH1jF5dK0s",
            "mfa_encryption_key": "M7n!pQ4wZ9xL2vK8rT3bY6cH1jF5dS0a",
            "oidc_mode": "external",
            "oidc_issuer_url": "https://idp.bengaluru.gov.in/realms/civicpulse",
            "seed_demo_data": False,
            "allowed_origins": "https://citizen.example.gov.in",
        }
        token = "7000000001:AAExampleTokenForOfflineTestsOnly0000000"
        with self.assertRaises(ValidationError):
            Settings(**production, telegram_bot_token=token, messaging_identity_key="")

        valid_prod = Settings(
            **production, telegram_bot_token=token, messaging_identity_key="Identity!Key!2026!" * 2,
        )
        self.assertEqual(valid_prod.allowed_origins_list, ["https://citizen.example.gov.in"])
        self.assertTrue(valid_prod.can_message("telegram"))
        self.assertFalse(valid_prod.can_message("whatsapp"))

    def test_old_identity_key_name_still_works_and_meta_settings_are_ignored(self):
        with patch.dict(os.environ, {
            "WHATSAPP_PHONE_HMAC_SALT": "existing-installation-key", "WHATSAPP_MODE": "cloud_api",
            "WHATSAPP_ACCESS_TOKEN": "retired",
        }):
            settings = Settings(app_env="test")
        self.assertEqual(settings.effective_identity_key(), "existing-installation-key")
        self.assertFalse([name for name in type(settings).model_fields if "whatsapp" in name])

    def test_totp_and_staff_seed_helper_smoke(self):
        secret = generate_totp_secret()
        code = compute_totp(secret)
        self.assertTrue(verify_totp(secret, code))
        self.assertFalse(verify_totp(secret, "000000" if code != "000000" else "111111"))

    def test_ai_worker_healthcheck(self):
        result = run_worker_healthcheck()
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["sample_category"], "water")
        self.assertEqual(result["sample_priority"], "Critical")


if __name__ == "__main__":
    unittest.main()
