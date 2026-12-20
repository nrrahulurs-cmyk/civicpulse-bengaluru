"""TG-02: faked addresses, changed audit rows, browser security headers and public documentation."""

from __future__ import annotations

import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import psycopg
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_event, verify_audit_chain
from app.auth.passwords import hash_password
from app.auth.rate_limit import SlidingWindowRateLimiter, client_ip
from app.core.config import REPO_ROOT, Settings
from app.db.base import Base, build_engine, create_session_factory
from app.db.models import AuditEvent, Officer, Organization
from app.factory import create_app

PG_URL = os.getenv(
    "LIVE_PG_URL", "postgresql+psycopg://civicpulse:civicpulse_dev_change_me@127.0.0.1:5432/civicpulse"
)
FRONTEND = REPO_ROOT / "frontend"


def _pg_reachable() -> bool:
    try:
        with psycopg.connect(PG_URL.replace("+psycopg", ""), connect_timeout=2):
            return True
    except Exception:
        return False


def _record(session, number: int) -> AuditEvent:
    return record_audit_event(
        session, event_type="TEST", actor_type="officer", actor_id=number, actor_role="auditor",
        org_id=None, target_type="grievance", target_id=str(number), details={"number": number},
    )


class SecurityHardeningTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.url = f"sqlite:///{Path(self.temp.name) / 'security.db'}"

    def tearDown(self):
        build_engine(self.url).dispose()
        self.temp.cleanup()

    def settings(self, **changes) -> Settings:
        values = {
            "app_env": "test", "database_url": self.url, "upload_dir": Path(self.temp.name) / "uploads",
            "seed_demo_data": False, "telegram_bot_token": "", "trusted_proxies": "",
            "auth_secret": "SecuritySuiteAuthKey!2026!LongEnough", "mfa_encryption_key": "SecuritySuiteMfaKey!2026!LongEnough",
        }
        return Settings(**{**values, **changes})

    def test_a_faked_address_header_does_not_avoid_the_sign_in_limit(self):
        with TestClient(create_app(self.settings(auth_rate_limit_max=3))) as client:
            codes = [
                client.post(
                    "/api/v1/auth/login", json={"email": "nobody@example.org", "password": "Wrong!Pass2026"},
                    headers={"X-Forwarded-For": f"198.51.100.{number}"},
                ).status_code
                for number in range(4)
            ]
        self.assertEqual(codes, [401, 401, 401, 429])

    def test_only_a_trusted_proxy_can_report_the_callers_address(self):
        def address(peer: str, trusted: str, *headers: str) -> str:
            request = SimpleNamespace(
                client=SimpleNamespace(host=peer), headers=SimpleNamespace(getlist=lambda _name: list(headers)),
                app=SimpleNamespace(state=SimpleNamespace(settings=self.settings(trusted_proxies=trusted))),
            )
            return client_ip(request)  # type: ignore[arg-type]

        self.assertEqual(address("203.0.113.9", "10.0.0.2", "198.51.100.1"), "203.0.113.9")
        self.assertEqual(address("10.0.0.2", "", "198.51.100.1"), "10.0.0.2")
        # The caller wrote the first entry. The proxy added the second.
        self.assertEqual(address("10.0.0.2", "10.0.0.0/24", "198.51.100.1, 203.0.113.9"), "203.0.113.9")
        self.assertEqual(address("10.0.0.2", "10.0.0.2", "198.51.100.1", "203.0.113.9"), "203.0.113.9")
        self.assertEqual(address("10.0.0.2", "10.0.0.2", "not-an-address"), "10.0.0.2")
        self.assertEqual(address("10.0.0.2", "10.0.0.2"), "10.0.0.2")
        for wrong in ("0.0.0.0/0", "::/0", "proxy.example"):
            with self.assertRaises(ValidationError):
                self.settings(trusted_proxies=wrong)

    def test_the_limiter_forgets_idle_callers(self):
        limiter = SlidingWindowRateLimiter()
        for number in range(50):
            limiter.check(f"login:{number}", max_requests=3, window_seconds=60)
        for hits in limiter._buckets.values():
            hits[0] -= 120
        limiter._next_sweep = 0
        limiter.check("login:new", max_requests=3, window_seconds=60)
        self.assertEqual(list(limiter._buckets), ["login:new"])

    def test_a_changed_removed_or_inserted_audit_row_is_detected(self):
        Base.metadata.create_all(build_engine(self.url))
        factory = create_session_factory(self.url)
        with factory() as session:
            for number in range(1, 5):
                _record(session, number)  # several events in one transaction
            session.commit()
            self.assertEqual(verify_audit_chain(session)["checked"], 4)
            self.assertTrue(verify_audit_chain(session)["valid"])

            changes = {
                "details_json": '{"number": 99}', "actor_id": 99, "org_id": 1, "actor_type": "citizen",
                "request_id": "forged", "target_id": "99", "entry_hash": "0" * 64,
                "created_at": datetime(2020, 1, 1, tzinfo=UTC),
            }
            for column, value in changes.items():
                with self.subTest(column=column):
                    session.execute(
                        update(AuditEvent).where(AuditEvent.audit_id == 2).values({column: value})
                    )
                    result = verify_audit_chain(session)
                    self.assertFalse(result["valid"])
                    self.assertEqual(result["first_invalid_audit_id"], 2)
                    session.rollback()

            session.execute(text("DELETE FROM audit_events WHERE audit_id = 2"))
            self.assertEqual(verify_audit_chain(session)["first_invalid_audit_id"], 3)
            session.rollback()
            self.assertTrue(verify_audit_chain(session)["valid"])

    def test_the_audit_check_needs_a_city_wide_auditor(self):
        settings = self.settings()
        with TestClient(create_app(settings)) as client:
            password = "CheckAudit!Pass2026"
            with create_session_factory(self.url)() as session:
                orgs = {org.code: org.org_id for org in session.scalars(select(Organization))}
                for email, role, org in (
                    ("city@example.org", "auditor", "GBA"), ("ward@example.org", "ward_officer", "WEST"),
                ):
                    session.add(Officer(
                        name=email, email=email, password_hash=hash_password(password),
                        role_code=role, org_id=orgs[org], employee_code=email,
                    ))
                session.commit()
            self.assertEqual(client.get("/api/v1/audit/verify").status_code, 401)
            results = {}
            for email in ("city@example.org", "ward@example.org"):
                login = client.post("/api/v1/auth/staff-login", json={"email": email, "password": password})
                self.assertEqual(login.status_code, 200, login.text)
                results[email] = client.get("/api/v1/audit/verify")
                client.cookies.clear()
        self.assertEqual(results["city@example.org"].status_code, 200, results["city@example.org"].text)
        self.assertTrue(results["city@example.org"].json()["valid"])
        self.assertEqual(results["ward@example.org"].status_code, 403)

    def test_every_api_response_carries_security_headers(self):
        with TestClient(create_app(self.settings())) as client:
            response = client.get("/healthz", headers={"X-Request-ID": "x" * 200})
            upload = client.get("/uploads/grievances/none.png")
            self.assertEqual(client.get("/docs").status_code, 200)
        self.assertIn("default-src 'none'", response.headers["Content-Security-Policy"])
        self.assertIn("img-src 'self'", upload.headers["Content-Security-Policy"])
        self.assertNotIn("Strict-Transport-Security", response.headers)
        self.assertLessEqual(len(response.headers["X-Request-ID"]), 64)

    def test_staging_hides_the_api_documentation_and_requires_https(self):
        # Staging settings with the test database. Startup is skipped, so nothing is created.
        client = TestClient(create_app(self.settings(
            app_env="staging", auth_secret="q7R!vLm2#xTz9@KpWd4&hBn6^cYf8*Gs",
            mfa_encryption_key="t3N!wQe5#yUi7@OpAs9&dFg1^hJk4*Lz",
        )))
        for path in ("/docs", "/redoc", "/openapi.json"):
            self.assertEqual(client.get(path).status_code, 404, path)
        self.assertIn("max-age=", client.get("/healthz").headers["Strict-Transport-Security"])

    def test_portal_pages_run_only_their_own_script_files(self):
        pages = [FRONTEND / "index.html", *sorted((FRONTEND / "pages").glob("*.html"))]
        self.assertGreater(len(pages), 5)
        for page in pages:
            html = page.read_text(encoding="utf-8")
            with self.subTest(page=page.name):
                for attributes, body in re.findall(r"<script\b([^>]*)>(.*?)</script>", html, re.S | re.I):
                    source = re.search(r'src="([^"]+)"', attributes)
                    assert source is not None, "inline script"
                    self.assertFalse(body.strip())
                    self.assertFalse(source[1].startswith(("http", "//")))
                    self.assertTrue((page.parent / source[1]).resolve().is_file(), source[1])
                self.assertIsNone(re.search(r"<[^>]+\son[a-z]+\s*=", html, re.I))

    def test_the_local_page_server_sends_a_policy_and_hides_other_files(self):
        sys.path.insert(0, str(FRONTEND))
        try:
            from serve import build_server
        finally:
            sys.path.remove(str(FRONTEND))
        server = build_server("127.0.0.1", 0, 8001)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urllib.request.urlopen(f"{base}/pages/login.html", timeout=5) as page:  # noqa: S310
                policy = page.headers["Content-Security-Policy"]
            self.assertIn("script-src 'self';", policy)
            self.assertIn("frame-ancestors 'none'", policy)
            for hidden in ("/serve.py", "/pages/", "/js/", "/../.env", "/%2e%2e/.env"):
                with self.subTest(path=hidden), self.assertRaises(urllib.error.HTTPError) as error:
                    urllib.request.urlopen(base + hidden, timeout=5)  # noqa: S310
                self.assertEqual(error.exception.code, 404)
        finally:
            server.shutdown()
            server.server_close()

    @unittest.skipUnless(_pg_reachable(), "Live PostgreSQL server not reachable")
    def test_simultaneous_audit_events_do_not_fork_the_chain(self):
        schema = "tg02_audit_test"
        admin = build_engine(PG_URL)
        engine = admin.execution_options(schema_translate_map={None: schema})
        with admin.begin() as connection:
            connection.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
            connection.execute(text(f"CREATE SCHEMA {schema}"))
        try:
            Base.metadata.create_all(engine, tables=[Base.metadata.tables["audit_events"]])
            failures: list[Exception] = []
            start = threading.Barrier(8)

            def write(worker: int) -> None:
                try:
                    with Session(engine, autoflush=False) as session:
                        start.wait(timeout=10)
                        for number in range(5):
                            _record(session, worker * 10 + number)
                            session.commit()
                except Exception as error:
                    failures.append(error)

            threads = [threading.Thread(target=write, args=(worker,)) for worker in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=30)
            self.assertEqual(failures, [])
            with Session(engine) as session:
                result = verify_audit_chain(session)
            self.assertEqual((result["valid"], result["checked"]), (True, 40), result)
        finally:
            with admin.begin() as connection:
                connection.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
