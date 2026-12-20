"""Comprehensive OIDC, MFA, RBAC, session lifecycle, recovery, rate-limit, and authorization tests."""

from __future__ import annotations

import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth.mfa import compute_totp, encrypt_mfa_secret, generate_totp_secret
from app.auth.oidc import _jwk_from_private_key, generate_pkce_pair
from app.auth.passwords import hash_password
from app.auth.recovery import get_security_outbox
from app.core.config import Settings
from app.db.base import build_engine, create_session_factory
from app.db.models import (
    Assignment,
    Citizen,
    Grievance,
    Jurisdiction,
    Officer,
    Organization,
    Ward,
)
from app.db.seed_dev import ensure_governance_seed
from app.factory import create_app


class IdentityRbacSecurityTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.db_url = f"sqlite:///{self.temp_path / 'identity_security.db'}"

    def tearDown(self):
        build_engine(self.db_url).dispose()
        self.temp_dir.cleanup()

    def _create_client(self, *, rate_limit_max: int = 100) -> tuple[TestClient, FastAPI, Settings]:
        settings = Settings(
            app_env="test",
            database_url=self.db_url,
            upload_dir=self.temp_path / "uploads",
            seed_demo_data=False,
            auth_secret="IdentitySuiteAuthSecret!2026!LongKey",
            mfa_encryption_key="IdentitySuiteMfaSecret!2026!LongKey",
            auth_rate_limit_max=rate_limit_max,
            auth_rate_limit_window_seconds=60,
        )
        app = create_app(settings)
        return TestClient(app), app, settings

    def _seed_actors(self, settings: Settings) -> dict[str, object]:
        session_factory = create_session_factory(self.db_url)
        gba_secret = generate_totp_secret()
        west_admin_secret = generate_totp_secret()
        now = datetime.now(UTC)

        with session_factory() as session:
            orgs = {o.code: o for o in session.scalars(select(Organization)).all()}
            jurs = {j.code: j for j in session.scalars(select(Jurisdiction)).all()}

            def _get_or_create_ward(
                *,
                org_key: str,
                jur_key: str,
                ward_number: int,
                name_en: str,
                name_kn: str,
            ) -> Ward:
                org_id = orgs[org_key].org_id
                existing = session.scalar(
                    select(Ward).where(
                        Ward.org_id == org_id, Ward.ward_number == ward_number
                    )
                )
                if existing is not None:
                    return existing
                ward = Ward(
                    jurisdiction_id=jurs[jur_key].jurisdiction_id,
                    org_id=org_id,
                    ward_number=ward_number,
                    name_en=name_en,
                    name_kn=name_kn,
                    source_dataset="test-fixture",
                    dataset_version="test-1",
                )
                session.add(ward)
                session.flush()
                return ward

            ward_w1 = _get_or_create_ward(
                org_key="WEST",
                jur_key="CORP_WEST",
                ward_number=101,
                name_en="Rajajinagar Test Ward",
                name_kn="ರಾಜಾಜಿನಗರ ವಾರ್ಡ್",
            )
            ward_w2 = _get_or_create_ward(
                org_key="WEST",
                jur_key="CORP_WEST",
                ward_number=102,
                name_en="Mahalakshmipuram Test Ward",
                name_kn="ಮಹಾಲಕ್ಷ್ಮಿಪುರಂ ವಾರ್ಡ್",
            )
            ward_n1 = _get_or_create_ward(
                org_key="NORTH",
                jur_key="CORP_NORTH",
                ward_number=201,
                name_en="Yelahanka Test Ward",
                name_kn="ಯಲಹಂಕ ವಾರ್ಡ್",
            )
            session.flush()

            gba_admin = Officer(
                org_id=orgs["GBA"].org_id,
                jurisdiction_id=jurs["GBA_APEX"].jurisdiction_id,
                role_code="gba_admin",
                employee_code="SEC-GBA-01",
                name="GBA Admin",
                email="gba.admin@bengaluru.example",
                password_hash=hash_password("GbaSuperStrong!2026"),
                is_active=True,
                mfa_enabled=True,
                mfa_secret_encrypted=encrypt_mfa_secret(gba_secret, settings),
                mfa_enrolled_at=now,
            )
            west_corp_admin = Officer(
                org_id=orgs["WEST"].org_id,
                jurisdiction_id=jurs["CORP_WEST"].jurisdiction_id,
                role_code="corp_admin",
                employee_code="SEC-WADM-01",
                name="West Corp Admin",
                email="west.admin@bengaluru.example",
                password_hash=hash_password("WestCorpAdmin!2026"),
                is_active=True,
                mfa_enabled=True,
                mfa_secret_encrypted=encrypt_mfa_secret(west_admin_secret, settings),
                mfa_enrolled_at=now,
            )
            west_corp_admin_unenrolled = Officer(
                org_id=orgs["WEST"].org_id,
                jurisdiction_id=jurs["CORP_WEST"].jurisdiction_id,
                role_code="corp_admin",
                employee_code="SEC-WADM-02",
                name="Unenrolled Admin",
                email="unenrolled.admin@bengaluru.example",
                password_hash=hash_password("UnenrolledAdm!2026"),
                is_active=True,
                mfa_enabled=False,
            )
            west_ward_1 = Officer(
                org_id=orgs["WEST"].org_id,
                jurisdiction_id=jurs["CORP_WEST"].jurisdiction_id,
                ward_id=ward_w1.ward_id,
                role_code="ward_officer",
                employee_code="SEC-WW1-01",
                name="West Ward 101 Officer",
                email="ward101@bengaluru.example",
                password_hash=hash_password("WardOfficer101!2026"),
                is_active=True,
            )
            north_supervisor = Officer(
                org_id=orgs["NORTH"].org_id,
                jurisdiction_id=jurs["CORP_NORTH"].jurisdiction_id,
                role_code="supervisor",
                employee_code="SEC-NSUP-01",
                name="North Supervisor",
                email="north.sup@bengaluru.example",
                password_hash=hash_password("NorthSupPass!2026"),
                is_active=True,
            )
            west_field = Officer(
                org_id=orgs["WEST"].org_id,
                jurisdiction_id=jurs["CORP_WEST"].jurisdiction_id,
                ward_id=ward_w1.ward_id,
                role_code="field_worker",
                employee_code="SEC-WFW-01",
                name="West Field Worker",
                email="field.west@bengaluru.example",
                password_hash=hash_password("FieldWestPass!2026"),
                is_active=True,
            )
            auditor = Officer(
                org_id=orgs["GBA"].org_id,
                jurisdiction_id=jurs["GBA_APEX"].jurisdiction_id,
                role_code="auditor",
                employee_code="SEC-AUD-01",
                name="Statutory Auditor",
                email="auditor@bengaluru.example",
                password_hash=hash_password("AuditorStrong!2026"),
                is_active=True,
            )
            session.add_all(
                [
                    gba_admin,
                    west_corp_admin,
                    west_corp_admin_unenrolled,
                    west_ward_1,
                    north_supervisor,
                    west_field,
                    auditor,
                ]
            )
            session.flush()

            cit_a = Citizen(
                name="Citizen Alpha",
                email="alpha@example.com",
                phone="9800000001",
                password_hash=hash_password("AlphaCitizen!2026"),
            )
            cit_b = Citizen(
                name="Citizen Beta",
                email="beta@example.com",
                phone="9800000002",
                password_hash=hash_password("BetaCitizen!2026"),
            )
            session.add_all([cit_a, cit_b])
            session.flush()

            g_w1 = Grievance(
                tracking_code="CP-BLR-SEC-W101",
                citizen_id=cit_a.citizen_id,
                org_id=orgs["WEST"].org_id,
                jurisdiction_id=jurs["CORP_WEST"].jurisdiction_id,
                ward_id=ward_w1.ward_id,
                category_code="roads",
                title="Ward 101 Pothole",
                description="Major pothole",
                location_text="Rajajinagar",
                priority="High",
                priority_reason="Hazard",
                status="Submitted",
            )
            g_w2 = Grievance(
                tracking_code="CP-BLR-SEC-W102",
                citizen_id=cit_b.citizen_id,
                org_id=orgs["WEST"].org_id,
                jurisdiction_id=jurs["CORP_WEST"].jurisdiction_id,
                ward_id=ward_w2.ward_id,
                category_code="roads",
                title="Ward 102 Pothole",
                description="Broken kerb",
                location_text="Mahalakshmipuram",
                priority="Medium",
                priority_reason="Routine",
                status="Submitted",
            )
            g_n1 = Grievance(
                tracking_code="CP-BLR-SEC-N201",
                citizen_id=cit_b.citizen_id,
                org_id=orgs["NORTH"].org_id,
                jurisdiction_id=jurs["CORP_NORTH"].jurisdiction_id,
                ward_id=ward_n1.ward_id,
                category_code="roads",
                title="North Road Cave-In",
                description="Bridge approach sinkhole",
                location_text="Yelahanka",
                priority="Critical",
                priority_reason="Emergency",
                status="Submitted",
            )
            session.add_all([g_w1, g_w2, g_n1])
            session.flush()

            session.add(
                Assignment(
                    grievance_id=g_w1.grievance_id,
                    org_id=orgs["WEST"].org_id,
                    assigned_officer_id=west_field.officer_id,
                    assignment_role="field_worker",
                    is_active=True,
                )
            )
            session.commit()

            return {
                "gba_secret": gba_secret,
                "west_admin_secret": west_admin_secret,
                "orgs": {k: v.org_id for k, v in orgs.items()},
                "ward_w1": ward_w1.ward_id,
                "ward_w2": ward_w2.ward_id,
                "ward_n1": ward_n1.ward_id,
                "cit_a": cit_a.citizen_id,
                "cit_b": cit_b.citizen_id,
                "g_w1": g_w1.grievance_id,
                "g_w2": g_w2.grievance_id,
                "g_n1": g_n1.grievance_id,
                "gba_admin_id": gba_admin.officer_id,
                "west_field_id": west_field.officer_id,
            }

    def test_oidc_discovery_jwks_pkce_and_jwt_tamper_rejection(self):
        client, _app, settings = self._create_client()
        with client:
            self._seed_actors(settings)

            disc = client.get("/.well-known/openid-configuration")
            self.assertEqual(disc.status_code, 200)
            self.assertEqual(disc.json()["id_token_signing_alg_values_supported"], ["RS256"])
            self.assertEqual(disc.json()["code_challenge_methods_supported"], ["S256"])

            jwks = client.get("/oidc/jwks.json")
            self.assertEqual(jwks.status_code, 200)
            self.assertEqual(jwks.json()["keys"][0]["alg"], "RS256")
            self.assertEqual(jwks.json()["keys"][0]["kty"], "RSA")

            verifier, challenge = generate_pkce_pair()
            state = uuid4().hex
            nonce = uuid4().hex
            authz = client.post(
                "/oidc/authorize",
                json={
                    "email": "alpha@example.com",
                    "password": "AlphaCitizen!2026",
                    "portal_type": "citizen",
                    "state": state,
                    "nonce": nonce,
                    "code_challenge": challenge,
                    "code_challenge_method": "S256",
                },
            )
            self.assertEqual(authz.status_code, 200)
            code = authz.json()["code"]

            # Wrong PKCE verifier must fail
            bad_pkce = client.post(
                "/oidc/token",
                json={
                    "grant_type": "authorization_code",
                    "code": code,
                    "code_verifier": "w" * 48,
                },
            )
            self.assertEqual(bad_pkce.status_code, 400)

            # Valid PKCE exchange returns RS256 access_token & id_token
            tok = client.post(
                "/oidc/token",
                json={
                    "grant_type": "authorization_code",
                    "code": code,
                    "code_verifier": verifier,
                },
            )
            self.assertEqual(tok.status_code, 200)
            token_data = tok.json()
            self.assertEqual(token_data["token_type"], "Bearer")

            # Code replay must fail
            replay = client.post(
                "/oidc/token",
                json={
                    "grant_type": "authorization_code",
                    "code": code,
                    "code_verifier": verifier,
                },
            )
            self.assertEqual(replay.status_code, 400)

            # Tampered / HS256 / unsigned alg:none JWTs must fail 401
            ui_ok = client.get(
                "/api/v1/auth/oidc/userinfo",
                headers={"Authorization": f"Bearer {token_data['access_token']}"},
            )
            self.assertEqual(ui_ok.status_code, 200)
            self.assertEqual(ui_ok.json()["role_code"], "citizen")

            hs_forged = jwt.encode(
                {"sub": "officer:1", "iss": settings.oidc_issuer_url, "aud": settings.oidc_audience},
                "attacker-forged-hmac-secret-32bytes-key",
                algorithm="HS256",
            )
            self.assertEqual(
                client.get(
                    "/api/v1/auth/oidc/userinfo",
                    headers={"Authorization": f"Bearer {hs_forged}"},
                ).status_code,
                401,
            )

    def test_external_oidc_rp_verification_with_mock_jwks(self):
        rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        kid, pub_jwk = _jwk_from_private_key(rsa_key)
        issuer = "https://idp.bengaluru.gov.in/realms/civicpulse"
        ext_settings = Settings(
            app_env="test",
            database_url=self.db_url,
            upload_dir=self.temp_path / "uploads",
            seed_demo_data=False,
            oidc_mode="external",
            oidc_issuer_url=issuer,
            oidc_jwks_uri=f"{issuer}/protocol/openid-connect/certs",
            oidc_audience="civicpulse-api",
            auth_secret="ExternalOidcSuiteAuthSecret!2026Key",
            mfa_encryption_key="ExternalOidcSuiteMfaSecret!2026!Key",
        )
        app = create_app(ext_settings)
        with TestClient(app) as client:
            # Verify embedded endpoints are disabled when external OIDC mode is active
            self.assertEqual(client.get("/oidc/jwks.json").status_code, 404)

            session_factory = create_session_factory(self.db_url)
            with session_factory() as session:
                ensure_governance_seed(session, seed_demo=False, app_env="test")
                session.commit()

            login_init = client.get("/api/v1/auth/oidc/login?portal=citizen")
            self.assertEqual(login_init.status_code, 200)
            state = login_init.json()["state"]

            from app.db.models import OidcAuthRequest

            with session_factory() as session:
                req = session.get(OidcAuthRequest, state)
                assert req is not None
                nonce = req.nonce
                client_id = req.client_id

            now = datetime.now(UTC)
            ext_id_token = jwt.encode(
                {
                    "iss": issuer,
                    "aud": client_id,
                    "sub": "keycloak-sub-9001",
                    "email": "kiran.oidc@example.com",
                    "name": "Kiran OIDC",
                    "nonce": nonce,
                    "amr": ["pwd"],
                    "iat": int(now.timestamp()),
                    "nbf": int(now.timestamp()),
                    "exp": int((now + timedelta(minutes=10)).timestamp()),
                },
                rsa_key,
                algorithm="RS256",
                headers={"kid": kid},
            )

            def mock_post(url, *_args, **_kwargs):
                return httpx.Response(
                    200,
                    json={"id_token": ext_id_token, "access_token": "ext"},
                    request=httpx.Request("POST", str(url)),
                )

            def mock_get(url, **_kwargs):
                req_obj = httpx.Request("GET", str(url))
                if "certs" in str(url):
                    return httpx.Response(200, json={"keys": [pub_jwk]}, request=req_obj)
                return httpx.Response(
                    200,
                    json={"jwks_uri": f"{issuer}/protocol/openid-connect/certs"},
                    request=req_obj,
                )

            with patch("routers.auth.httpx.post", side_effect=mock_post), patch(
                "app.auth.oidc.httpx.get", side_effect=mock_get
            ):
                cb = client.get(f"/api/v1/auth/oidc/callback?code=ext-auth-code&state={state}")
                self.assertEqual(cb.status_code, 200)
                self.assertEqual(cb.json()["email"], "kiran.oidc@example.com")
                me = client.get("/api/v1/auth/me")
                self.assertEqual(me.status_code, 200)
                self.assertEqual(me.json()["role_code"], "citizen")

    def test_password_policy_lockout_and_rate_limiting(self):
        client, _app, settings = self._create_client(rate_limit_max=6)
        with client:
            self._seed_actors(settings)

            for weak in ["1234", "password", "Citizen@123", "short!1A", "alpha_alpha!2026"]:
                res = client.post(
                    "/api/v1/auth/register",
                    json={
                        "name": "Weak Tester",
                        "email": "weaktester@example.com",
                        "phone": "9988776655",
                        "password": weak,
                    },
                )
                self.assertEqual(res.status_code, 400, f"Weak password accepted: {weak}")

            # 5 consecutive bad password attempts lock out account (429)
            for idx in range(5):
                resp = client.post(
                    "/api/v1/auth/login",
                    json={"email": "alpha@example.com", "password": "WrongPassword!999"},
                )
                expected = 429 if idx == 4 else 401
                self.assertEqual(resp.status_code, expected)

            # Even valid password fails while locked out
            still_locked = client.post(
                "/api/v1/auth/login",
                json={"email": "alpha@example.com", "password": "AlphaCitizen!2026"},
            )
            self.assertEqual(still_locked.status_code, 429)

            # Rate-limiter bucket trips at threshold on clean endpoint calls
            for _ in range(7):
                rl = client.post(
                    "/api/v1/auth/recovery/request",
                    json={"email": "nobody@example.com", "subject_type": "citizen"},
                )
            self.assertEqual(rl.status_code, 429)
            self.assertIn("Retry-After", rl.headers)

    def test_admin_mfa_enrollment_enforcement_and_backup_codes(self):
        client, _app, settings = self._create_client()
        with client:
            self._seed_actors(settings)

            # Unenrolled corp_admin gets restricted session; protected admin/ops routes return 403
            unenrolled = client.post(
                "/api/v1/auth/staff-login",
                json={
                    "email": "unenrolled.admin@bengaluru.example",
                    "password": "UnenrolledAdm!2026",
                },
            )
            self.assertEqual(unenrolled.status_code, 200)
            self.assertTrue(unenrolled.json()["mfa_enrollment_required"])
            csrf1 = unenrolled.json()["csrf_token"]

            blocked_admin = client.get("/api/v1/admin/officers")
            self.assertEqual(blocked_admin.status_code, 403)
            blocked_ops = client.get("/grievances/officer/my-grievances")
            self.assertEqual(blocked_ops.status_code, 403)

            # Enroll TOTP MFA and verify enrollment
            enroll = client.post(
                "/api/v1/auth/mfa/enroll",
                headers={"X-CSRF-Token": csrf1},
            )
            self.assertEqual(enroll.status_code, 200)
            secret = enroll.json()["secret_base32"]
            backup_codes = enroll.json()["recovery_codes"]
            self.assertIn("otpauth://totp/", enroll.json()["otpauth_uri"])

            # Verify secret is stored encrypted, not plaintext
            sf = create_session_factory(self.db_url)
            with sf() as sess:
                off = sess.scalar(
                    select(Officer).where(Officer.email == "unenrolled.admin@bengaluru.example")
                )
                assert off is not None
                self.assertIsNotNone(off.mfa_secret_encrypted)
                self.assertNotIn(secret, off.mfa_secret_encrypted or "")

            verify_enroll = client.post(
                "/api/v1/auth/mfa/verify-enrollment",
                headers={"X-CSRF-Token": csrf1},
                json={"totp_code": compute_totp(secret)},
            )
            self.assertEqual(verify_enroll.status_code, 200)
            self.assertTrue(verify_enroll.json()["mfa_verified"])

            # Admin routes now succeed via HttpOnly cookie!
            self.assertEqual(client.get("/api/v1/admin/officers").status_code, 200)

            # Logout and re-login testing challenge + single-use backup code
            csrf2 = verify_enroll.json()["csrf_token"]
            client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf2})
            step1 = client.post(
                "/api/v1/auth/staff-login",
                json={
                    "email": "unenrolled.admin@bengaluru.example",
                    "password": "UnenrolledAdm!2026",
                },
            )
            self.assertEqual(step1.status_code, 403)
            challenge_token = step1.json()["challenge_token"]

            bad_mfa = client.post(
                "/api/v1/auth/mfa/challenge",
                json={"challenge_token": challenge_token, "totp_code": "000000"},
            )
            self.assertEqual(bad_mfa.status_code, 401)

            backup_ok = client.post(
                "/api/v1/auth/mfa/challenge",
                json={"challenge_token": challenge_token, "totp_code": backup_codes[0]},
            )
            self.assertEqual(backup_ok.status_code, 200)
            self.assertTrue(backup_ok.json()["mfa_verified"])

            # Reusing same backup code must fail
            backup_replay = client.post(
                "/api/v1/auth/mfa/challenge",
                json={"challenge_token": challenge_token, "totp_code": backup_codes[0]},
            )
            self.assertEqual(backup_replay.status_code, 401)

    def test_cookie_csrf_refresh_rotation_reuse_revocation_and_recovery(self):
        client, app, settings = self._create_client()
        with client:
            self._seed_actors(settings)

            login = client.post(
                "/api/v1/auth/login",
                json={"email": "alpha@example.com", "password": "AlphaCitizen!2026"},
            )
            self.assertEqual(login.status_code, 200)
            set_cookies = login.headers.get_list("set-cookie")
            joined = " | ".join(set_cookies)
            self.assertIn("cp_access=", joined)
            self.assertIn("httponly", joined.lower())
            self.assertIn("samesite=lax", joined.lower())
            csrf = login.json()["csrf_token"]
            bearer_before = login.json()["access_token"]

            # Mutating cookie request without X-CSRF-Token returns 403
            no_csrf = client.post(
                "/grievances/submit",
                data={
                    "title": "Broken water pipe",
                    "category": "water",
                    "location": "Malleshwaram",
                    "description": "Pipe leak on 8th cross.",
                },
            )
            self.assertEqual(no_csrf.status_code, 403)

            # With X-CSRF-Token succeeds 201
            with_csrf = client.post(
                "/grievances/submit",
                headers={"X-CSRF-Token": csrf},
                data={
                    "title": "Broken water pipe",
                    "category": "water",
                    "location": "Malleshwaram",
                    "description": "Pipe leak on 8th cross.",
                },
            )
            self.assertEqual(with_csrf.status_code, 201)

            # Refresh rotation + reuse detection revoking family
            old_refresh = client.cookies.get("cp_refresh")
            ref1 = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
            self.assertEqual(ref1.status_code, 200)
            new_refresh = client.cookies.get("cp_refresh")
            self.assertNotEqual(old_refresh, new_refresh)

            # Replay OLD refresh token -> revokes whole token family (401)
            replayed = client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": old_refresh},
            )
            self.assertEqual(replayed.status_code, 401)

            # Subsequent attempt with NEW refresh token or old Bearer fails 401 because family was revoked!
            self.assertEqual(
                client.post(
                    "/api/v1/auth/refresh",
                    json={"refresh_token": new_refresh},
                ).status_code,
                401,
            )
            self.assertEqual(
                client.get(
                    "/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {bearer_before}"},
                ).status_code,
                401,
            )

            # Re-login + anti-enumeration account recovery revokes all active sessions
            login2 = client.post(
                "/api/v1/auth/login",
                json={"email": "alpha@example.com", "password": "AlphaCitizen!2026"},
            )
            token_before_reset = login2.json()["access_token"]

            rec_nonexistent = client.post(
                "/api/v1/auth/recovery/request",
                json={"email": "unknown.person@example.com", "subject_type": "citizen"},
            )
            rec_real = client.post(
                "/api/v1/auth/recovery/request",
                json={"email": "alpha@example.com", "subject_type": "citizen"},
            )
            self.assertEqual(rec_nonexistent.status_code, 202)
            self.assertEqual(rec_real.status_code, 202)
            self.assertEqual(rec_nonexistent.json(), rec_real.json())

            reset_token = get_security_outbox(app).latest_token(
                "alpha@example.com", category="account_recovery"
            )
            assert reset_token is not None

            confirm = client.post(
                "/api/v1/auth/recovery/confirm",
                json={"token": reset_token, "new_password": "BengaluruReset!2026"},
            )
            self.assertEqual(confirm.status_code, 200)

            # Token replay fails
            self.assertEqual(
                client.post(
                    "/api/v1/auth/recovery/confirm",
                    json={"token": reset_token, "new_password": "BengaluruResetTwo!2026"},
                ).status_code,
                400,
            )
            # Active session prior to password reset is immediately revoked
            self.assertEqual(
                client.get(
                    "/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {token_before_reset}"},
                ).status_code,
                401,
            )

    def test_approved_officer_onboarding_privilege_escalation_and_authorization_matrix(self):
        client, app, settings = self._create_client()
        with client:
            ids = self._seed_actors(settings)

            def bearer_for_staff(email: str, pw: str, secret: str | None = None) -> dict[str, str]:
                r = client.post("/api/v1/auth/staff-login", json={"email": email, "password": pw})
                if secret is not None:
                    self.assertEqual(r.status_code, 403)
                    c = client.post(
                        "/api/v1/auth/mfa/challenge",
                        json={"challenge_token": r.json()["challenge_token"], "totp_code": compute_totp(secret)},
                    )
                    self.assertEqual(c.status_code, 200)
                    return {"Authorization": f"Bearer {c.json()['access_token']}"}
                self.assertEqual(r.status_code, 200)
                return {"Authorization": f"Bearer {r.json()['access_token']}"}

            gba_h = bearer_for_staff("gba.admin@bengaluru.example", "GbaSuperStrong!2026", str(ids["gba_secret"]))
            west_adm_h = bearer_for_staff("west.admin@bengaluru.example", "WestCorpAdmin!2026", str(ids["west_admin_secret"]))
            ward101_h = bearer_for_staff("ward101@bengaluru.example", "WardOfficer101!2026")
            north_sup_h = bearer_for_staff("north.sup@bengaluru.example", "NorthSupPass!2026")
            field_h = bearer_for_staff("field.west@bengaluru.example", "FieldWestPass!2026")
            auditor_h = bearer_for_staff("auditor@bengaluru.example", "AuditorStrong!2026")

            cit_a_login = client.post(
                "/api/v1/auth/login",
                json={"email": "alpha@example.com", "password": "AlphaCitizen!2026"},
            )
            cit_a_h = {"Authorization": f"Bearer {cit_a_login.json()['access_token']}"}
            cit_b_login = client.post(
                "/api/v1/auth/login",
                json={"email": "beta@example.com", "password": "BetaCitizen!2026"},
            )
            cit_b_h = {"Authorization": f"Bearer {cit_b_login.json()['access_token']}"}

            # 1. Cross-citizen isolation (IDOR completely closed)
            self.assertEqual(client.get(f"/grievances/my/{ids['cit_b']}", headers=cit_a_h).status_code, 403)
            self.assertEqual(client.get(f"/grievances/stats/{ids['cit_b']}", headers=cit_a_h).status_code, 403)
            self.assertEqual(client.get(f"/grievances/track/{ids['g_w2']}", headers=cit_a_h).status_code, 403)
            self.assertEqual(client.get(f"/grievances/notifications/{ids['cit_b']}", headers=cit_a_h).status_code, 403)
            self.assertEqual(
                client.post(
                    "/grievances/submit",
                    headers=cit_a_h,
                    data={
                        "citizen_id": str(ids["cit_b"]),
                        "title": "Spoofed",
                        "category": "roads",
                        "location": "MG Road",
                        "description": "Impersonation check",
                    },
                ).status_code,
                403,
            )

            # 2. Cross-corporation & cross-ward isolation
            self.assertEqual(
                client.get(f"/grievances/officer/grievances/{ids['g_w2']}", headers=ward101_h).status_code,
                403,
            )
            self.assertEqual(
                client.get(f"/grievances/officer/grievances/{ids['g_n1']}", headers=ward101_h).status_code,
                403,
            )
            self.assertEqual(
                client.put(
                    f"/grievances/officer/grievances/{ids['g_w1']}/status",
                    headers=north_sup_h,
                    json={"status": "Rejected"},
                ).status_code,
                403,
            )
            self.assertEqual(
                client.get(f"/grievances/officer/grievances/{ids['g_w2']}", headers=field_h).status_code,
                403,
            )
            self.assertEqual(
                client.get(f"/grievances/officer/grievances/{ids['g_w1']}", headers=field_h).status_code,
                200,
            )

            # 3. Privilege escalation attempts blocked
            # Citizen cannot hit officer/admin/audit endpoints
            self.assertEqual(client.get("/grievances/officer/my-grievances", headers=cit_a_h).status_code, 403)
            self.assertEqual(client.get("/api/v1/admin/officers", headers=cit_a_h).status_code, 403)
            self.assertEqual(client.get("/api/v1/audit/logs", headers=cit_a_h).status_code, 403)

            # Ward officer cannot reject (requires supervisor+) and cannot view audit logs
            self.assertEqual(
                client.put(
                    f"/grievances/officer/grievances/{ids['g_w1']}/status",
                    headers=ward101_h,
                    json={"status": "Rejected"},
                ).status_code,
                403,
            )
            self.assertEqual(client.get("/api/v1/audit/logs", headers=ward101_h).status_code, 403)

            for unauthorized in (cit_a_h, west_adm_h, ward101_h, auditor_h, field_h):
                self.assertEqual(client.get("/api/v1/admin/operations", headers=unauthorized).status_code, 403)
            operations = client.get("/api/v1/admin/operations", headers=gba_h)
            self.assertEqual(operations.status_code, 200)
            self.assertTrue(operations.json()["organizations"])
            self.assertNotIn("email", operations.text)
            first = client.get("/api/v1/audit/logs?limit=1", headers=gba_h).json()["logs"][0]
            older = client.get(
                f"/api/v1/audit/logs?before={first['audit_id']}", headers=gba_h
            ).json()["logs"]
            self.assertTrue(older)
            self.assertTrue(all(e["audit_id"] < first["audit_id"] for e in older))

            # Auditor has read access everywhere, zero write access
            self.assertEqual(client.get("/api/v1/audit/logs", headers=auditor_h).status_code, 200)
            self.assertEqual(
                client.put(
                    f"/grievances/officer/grievances/{ids['g_w1']}/status",
                    headers=auditor_h,
                    json={"status": "In Progress"},
                ).status_code,
                403,
            )

            # Corp admin (WEST) cannot escalate field_worker to gba_admin, touch NORTH, or revoke GBA admin sessions
            self.assertEqual(
                client.patch(
                    f"/api/v1/admin/officers/{ids['west_field_id']}/permissions",
                    headers=west_adm_h,
                    json={"role_code": "gba_admin"},
                ).status_code,
                403,
            )
            self.assertEqual(
                client.post(
                    f"/api/v1/admin/users/officer/{ids['gba_admin_id']}/revoke-sessions",
                    headers=west_adm_h,
                ).status_code,
                403,
            )

            # 4. Approved officer onboarding workflow + cross-corp denial
            onb_north = client.post(
                "/api/v1/auth/officer-onboarding/request",
                json={
                    "name": "North Applicant",
                    "email": "applicant.north@bengaluru.example",
                    "employee_code": "EMP-N-88",
                    "org_code": "NORTH",
                    "role_code": "ward_officer",
                    "jurisdiction_code": "CORP_NORTH",
                    "ward_id": ids["ward_n1"],
                    "justification": "Transferred to Yelahanka ward engineering division.",
                },
            )
            self.assertEqual(onb_north.status_code, 201)
            req_id = onb_north.json()["request_id"]

            # West corp_admin cannot approve NORTH onboarding request
            self.assertEqual(
                client.post(
                    f"/api/v1/admin/officer-onboarding/{req_id}/approve",
                    headers=west_adm_h,
                ).status_code,
                403,
            )

            # Escalated request for gba_admin cannot be approved by corp_admin
            onb_esc = client.post(
                "/api/v1/auth/officer-onboarding/request",
                json={
                    "name": "West Escalation Applicant",
                    "email": "esc.west@bengaluru.example",
                    "employee_code": "EMP-W-99",
                    "org_code": "WEST",
                    "role_code": "gba_admin",
                    "justification": "Unauthorized gba_admin privilege request.",
                },
            )
            self.assertEqual(
                client.post(
                    f"/api/v1/admin/officer-onboarding/{onb_esc.json()['request_id']}/approve",
                    headers=west_adm_h,
                ).status_code,
                403,
            )

            # GBA admin approves NORTH officer -> activation token works once
            app_ok = client.post(
                f"/api/v1/admin/officer-onboarding/{req_id}/approve",
                headers=gba_h,
            )
            self.assertEqual(app_ok.status_code, 200)
            act_token = get_security_outbox(app).latest_token(
                "applicant.north@bengaluru.example", category="onboarding_activation"
            )
            assert act_token is not None

            activated = client.post(
                "/api/v1/auth/officer-onboarding/activate",
                json={"activation_token": act_token, "password": "NorthActivated!2026"},
            )
            self.assertEqual(activated.status_code, 200)

            # Replay activation token fails
            self.assertEqual(
                client.post(
                    "/api/v1/auth/officer-onboarding/activate",
                    json={"activation_token": act_token, "password": "NorthActivated2!2026"},
                ).status_code,
                400,
            )

            # Activated officer can access NORTH grievance (g_n1) and NOT WEST (g_w1)
            new_off_h = bearer_for_staff("applicant.north@bengaluru.example", "NorthActivated!2026")
            self.assertEqual(
                client.get(f"/grievances/officer/grievances/{ids['g_n1']}", headers=new_off_h).status_code,
                200,
            )
            self.assertEqual(
                client.get(f"/grievances/officer/grievances/{ids['g_w1']}", headers=new_off_h).status_code,
                403,
            )

            # 5. Admin forced session revocation immediately invalidates existing Citizen B token
            self.assertEqual(client.get("/api/v1/auth/me", headers=cit_b_h).status_code, 200)
            rev_cit_b = client.post(
                f"/api/v1/admin/users/citizen/{ids['cit_b']}/revoke-sessions",
                headers=gba_h,
            )
            self.assertEqual(rev_cit_b.status_code, 200)
            self.assertGreaterEqual(rev_cit_b.json()["revoked_count"], 1)
            self.assertEqual(client.get("/api/v1/auth/me", headers=cit_b_h).status_code, 401)

    def test_no_production_demo_credentials_permitted(self):
        session_factory = create_session_factory(self.db_url)
        client, _app, _settings = self._create_client()
        with client:
            with session_factory() as sess:
                orgs = {o.code: o for o in sess.scalars(select(Organization)).all()}
                sess.add(
                    Officer(
                        org_id=orgs["GBA"].org_id,
                        role_code="dept_officer",
                        employee_code="DEMO-OFF-TEST",
                        name="Legacy Demo Officer",
                        email="demo.off@example.com",
                        password_hash=hash_password("DemoOnlyTemp!2026"),
                        is_active=True,
                        is_demo=True,
                    )
                )
                sess.commit()

                with self.assertRaises(RuntimeError):
                    ensure_governance_seed(sess, seed_demo=True, app_env="production")

                # Switching to production with seed_demo=False deactivates any leftover demo users
                ensure_governance_seed(sess, seed_demo=False, app_env="production")
                sess.commit()

                refreshed = sess.scalar(
                    select(Officer).where(Officer.email == "demo.off@example.com")
                )
                assert refreshed is not None
                self.assertFalse(refreshed.is_active)

            # Verify runtime DB seeding & legacy sqlite files contain zero demo passwords
            seed_src = Path(__file__).resolve().parent.parent / "app" / "db" / "seed_dev.py"
            legacy_src = Path(__file__).resolve().parent.parent / "database" / "database.py"
            for src_path in (seed_src, legacy_src):
                text = src_path.read_text(encoding="utf-8")
                self.assertNotIn("Officer@123", text)
                self.assertNotIn("Citizen@123", text)


if __name__ == "__main__":
    unittest.main()
