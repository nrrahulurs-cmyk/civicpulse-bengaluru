"""DPDP Act 2023 self-service privacy notice, consent, JSON export, and password-confirmed erasure tests."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth.audit import verify_audit_chain
from app.core.config import Settings
from app.db.base import create_session_factory
from app.db.models import Citizen, Grievance, WhatsAppMessage, WhatsAppSession
from app.factory import create_app


def test_dpdp_privacy_notice_consent_export_and_erasure_end_to_end(tmp_path: Path) -> None:
    """Verify public bilingual notice, consent recording, JSON export, password-checked erasure, and audit chain."""
    db_url = f"sqlite:///{tmp_path / 'dpdp_privacy.db'}"
    cfg = Settings(
        app_env="test",
        database_url=db_url,
        upload_dir=tmp_path / "uploads",
        telegram_bot_token="",
        free_only=True,
        auth_secret="DpdpPrivacyTestAuthSecretAtLeast32Chars!!",
        mfa_encryption_key="DpdpPrivacyTestMfaSecretAtLeast32Chars!!",
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        # 1. Public bilingual privacy notice
        notice = client.get("/api/v1/privacy/notice")
        assert notice.status_code == 200
        n_body = notice.json()
        assert n_body["policy_version"] == "dpdp-bengaluru-v2"
        assert "Aadhaar" in n_body["notice_en"]
        assert "ಆಧಾರ್" in n_body["notice_kn"]
        assert n_body["data_minimization"]["automatic_redaction"] is True

        # Unauthenticated export/erase blocked (401)
        assert client.get("/api/v1/privacy/export").status_code == 401
        assert client.post("/api/v1/privacy/erase", json={"password": "x", "confirm_erase": True}).status_code == 401

        # 2. Register & login citizen
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Priya Citizen",
                "email": "priya.dpdp@example.com",
                "phone": "9845012345",
                "password": "Priya!Strong2026",
                "preferred_lang": "kn",
            },
        )
        assert reg.status_code == 201
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "priya.dpdp@example.com", "password": "Priya!Strong2026"},
        )
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        citizen_id = login.json()["user_id"]

        # 3. Record explicit consent
        consent = client.post(
            "/api/v1/privacy/consent",
            headers=headers,
            json={"policy_version": "dpdp-bengaluru-v2", "purpose": "civic_grievance_redressal", "accepted": True},
        )
        assert consent.status_code == 200
        assert consent.json()["consent_version"] == "dpdp-bengaluru-v2"

        # Submit one grievance so export & post-erasure aggregate retention are tested
        sub = client.post(
            "/grievances/submit",
            headers=headers,
            data={
                "title": "DPDP Export Test Pothole",
                "category": "Roads",
                "location": "Jayanagar 4th Block, Bengaluru",
                "description": "Large pothole outside Jayanagar bus stand.",
            },
        )
        assert sub.status_code == 201
        grv_id = sub.json()["grievance_id"]

        # Seed a linked Telegram session + message so export & erasure scrub paths are exercised
        with create_session_factory(db_url)() as db:
            sess = WhatsAppSession(
                channel="telegram",
                phone_hmac="dpdp_test_digest_" + ("a" * 47),
                masked_phone="Telegram user",
                phone_encrypted="enc_secret_value",
                citizen_id=citizen_id,
                preferred_lang="kn",
                status_updates_opted_in=True,
                draft_json='{"secret": "draft"}',
            )
            db.add(sess)
            db.flush()
            db.add(
                WhatsAppMessage(
                    session_id=sess.session_id,
                    grievance_id=grv_id,
                    wa_message_id="dpdp_msg_1",
                    direction="inbound",
                    message_type="text",
                    body_text="Redacted text",
                    original_text="Original draft text",
                    delivery_status="received",
                    is_simulated=False,
                )
            )
            db.commit()
            sess_id = sess.session_id

        # 4. Self-service JSON export
        exp = client.get("/api/v1/privacy/export", headers=headers)
        assert exp.status_code == 200
        e_body = exp.json()
        assert e_body["citizen_profile"]["email"] == "priya.dpdp@example.com"
        assert e_body["citizen_profile"]["consent_version"] == "dpdp-bengaluru-v2"
        assert "password_hash" not in e_body["citizen_profile"]
        assert len(e_body["grievances"]) == 1
        assert e_body["grievances"][0]["grievance_id"] == grv_id
        assert len(e_body["messaging_sessions"]) == 1
        assert e_body["messaging_sessions"][0]["masked_phone"] == "Telegram user"

        # 5. Erasure rejects wrong password (403) and missing confirm (400)
        assert client.post(
            "/api/v1/privacy/erase",
            headers=headers,
            json={"password": "Priya!Strong2026", "confirm_erase": False},
        ).status_code == 400
        assert client.post(
            "/api/v1/privacy/erase",
            headers=headers,
            json={"password": "WrongPassword!99", "confirm_erase": True},
        ).status_code == 403

        # 6. Confirmed erasure scrubs PII, revokes sessions, preserves aggregate grievance & audit chain
        erased = client.post(
            "/api/v1/privacy/erase",
            headers=headers,
            json={"password": "Priya!Strong2026", "confirm_erase": True},
        )
        assert erased.status_code == 200
        assert erased.json()["status"] == "erased"

        # Old token must no longer work
        assert client.get("/api/v1/privacy/export", headers=headers).status_code in (401, 403, 404)

        # Verify DB state & intact SHA-256 audit chain
        with create_session_factory(db_url)() as db:
            row = db.get(Citizen, citizen_id)
            assert row is not None
            assert row.is_erased is True
            assert row.is_active is False
            assert row.email is None
            assert row.phone is None
            assert "Priya" not in row.name
            # Aggregate civic grievance record remains for municipal accounting
            assert db.scalar(select(Grievance).where(Grievance.grievance_id == grv_id)) is not None
            scrubbed_sess = db.get(WhatsAppSession, sess_id)
            assert scrubbed_sess is not None
            assert scrubbed_sess.phone_encrypted is None
            assert scrubbed_sess.masked_phone == "erased"
            assert scrubbed_sess.status_updates_opted_in is False
            assert scrubbed_sess.bot_unreachable_reason == "account_erased"
            assert verify_audit_chain(db)["valid"] is True
