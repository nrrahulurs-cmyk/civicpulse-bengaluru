"""TG-08: Complete Telegram grievance lifecycle, work orders, SLA engine, appeals, ratings & outbox controls."""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta

import httpx
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select
from telegram_harness import USER, TelegramHarness, move

from app.auth.passwords import hash_password
from app.db.models import (
    Appeal,
    Grievance,
    Officer,
    Organization,
    SlaPolicy,
    StaffScope,
    Ward,
    WhatsAppMessage,
    WhatsAppSession,
)
from app.factory import create_app
from app.messaging.adapter import OutboundReplySpec
from app.messaging.outbox import OUTBOX_RATE_LIMITER, process_next_reply, queue_reply
from app.services.sla_engine import run_sla_sweep
from app.telegram.client import call as telegram_call

PIN = {"latitude": 12.9279, "longitude": 77.6271}


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (24, 120, 200)).save(buf, "PNG")
    return buf.getvalue()


class Tg08LifecycleTest(TelegramHarness):
    def portal(self) -> TestClient:
        return TestClient(create_app(self.settings.model_copy(update={"telegram_bot_token": ""})))

    def live_queue_portal(self) -> TestClient:
        # Keeps settings.telegram_bot_token set so routes queue replies into the outbox while tests control delivery.
        app = create_app(self.settings)
        app.state.telegram_http_client = self.http
        return TestClient(app)

    def say(self, text: str, *, user: int = USER) -> str:
        self.telegram.push(text=text, user=user)
        self.run_bot()
        return str(self.telegram.sent[-1].get("text", "") or self.telegram.sent[-1].get("caption", ""))

    def drain_outbox(self, *, enforce_rate_limit: bool = False) -> int:
        count = 0
        while process_next_reply(self.settings, self.http, enforce_rate_limit=enforce_rate_limit):
            count += 1
        return count

    def _seed_scoped_officers(self, grievance: Grievance) -> tuple[int, int]:
        """Seed one eligible officer in the grievance's ward/org and one cross-corp outsider."""
        now = datetime.now(UTC)
        with self.sessions() as db:
            admin = db.scalars(select(Officer).where(Officer.role_code == "gba_admin")).first()
            assert admin is not None
            ward = db.get(Ward, grievance.ward_id) if grievance.ward_id else None
            assert ward is not None
            corp = db.get(Organization, ward.org_id)
            other = db.scalar(
                select(Organization).where(Organization.code == "WEST", Organization.org_id != ward.org_id)
            )
            assert corp is not None and other is not None
            other_ward = db.scalar(select(Ward).where(Ward.org_id == other.org_id).limit(1))
            assert other_ward is not None

            local_off = Officer(
                org_id=corp.org_id,
                jurisdiction_id=ward.jurisdiction_id,
                ward_id=ward.ward_id,
                role_code="ward_officer",
                employee_code="TG08-LOCAL-1",
                name="TG08 Local Ward Officer",
                email="tg08.local@civicpulse.example",
                password_hash=hash_password("Tg08Local!2026"),
                is_active=True,
                is_demo=False,
                approved_by_officer_id=admin.officer_id,
                approved_at=now,
            )
            outsider = Officer(
                org_id=other.org_id,
                jurisdiction_id=other_ward.jurisdiction_id,
                ward_id=other_ward.ward_id,
                role_code="ward_officer",
                employee_code="TG08-WEST-1",
                name="TG08 West Officer",
                email="tg08.west@civicpulse.example",
                password_hash=hash_password("Tg08West!2026"),
                is_active=True,
                is_demo=False,
                approved_by_officer_id=admin.officer_id,
                approved_at=now,
            )
            db.add_all([local_off, outsider])
            db.flush()
            db.add_all(
                [
                    StaffScope(
                        officer_id=local_off.officer_id,
                        role_code="ward_officer",
                        org_id=corp.org_id,
                        jurisdiction_id=ward.jurisdiction_id,
                        ward_id=ward.ward_id,
                        is_active=True,
                        granted_by_officer_id=admin.officer_id,
                    ),
                    StaffScope(
                        officer_id=outsider.officer_id,
                        role_code="ward_officer",
                        org_id=other.org_id,
                        jurisdiction_id=other_ward.jurisdiction_id,
                        ward_id=other_ward.ward_id,
                        is_active=True,
                        granted_by_officer_id=admin.officer_id,
                    ),
                ]
            )
            db.commit()
            return local_off.officer_id, outsider.officer_id

    def test_complete_complaint_to_resolution_lifecycle_and_permissions(self) -> None:
        grievance = self.file_complaint()
        gid = grievance.grievance_id
        code = grievance.tracking_code
        self.say("start updates")

        # 1. Natural language tracking, reference lookup, list all, additional evidence, escalation.
        self.assertIn(code, self.say("What happened to my complaint?"))
        self.assertIn(code, self.say(code))
        self.assertIn("1 in all", self.say("show my complaints"))
        self.assertIn(f"track_grv:{gid}", self.telegram.buttons())

        self.telegram.tap(f"start_escalate:{gid}")
        self.run_bot()
        esc_reply = self.say("No action taken for several days and water is still pooling.")
        self.assertIn("escalated", esc_reply.lower())

        with self.sessions() as db:
            row = db.get(Grievance, gid)
            assert row is not None
            self.assertEqual(row.status, "Escalated")
            self.assertGreaterEqual(row.escalation_level, 1)
            esc_appeal = db.scalars(
                select(Appeal).where(Appeal.grievance_id == gid, Appeal.appeal_type == "escalation")
            ).one()
            esc_appeal_id = esc_appeal.appeal_id

        # 2. Officer routing assignment, work order lifecycle, appeal review, resolution photo & isolation.
        with self.live_queue_portal() as client:
            self.sign_in_officer(client)
            local_officer_id, _outsider_id = self._seed_scoped_officers(grievance)
            with self.sessions() as db:
                row = db.get(Grievance, gid)
                assert row is not None
                ward = db.get(Ward, row.ward_id)
                assert ward is not None
                corp = db.get(Organization, ward.org_id)
                assert corp is not None
                old_org, ward_id, corp_code = row.org_id, ward.ward_id, corp.code

            # Assign via routing correction -> queues automatic assignment update.
            routed = client.post(
                f"/grievances/officer/grievances/{gid}/routing",
                json={
                    "expected_org_id": old_org,
                    "ward_id": ward_id,
                    "organization_code": corp_code,
                    "officer_id": local_officer_id,
                    "reason": "Assigning escalated ward complaint to local officer.",
                },
            )
            self.assertEqual(routed.status_code, 200, routed.text)
            self.drain_outbox()
            self.assertTrue(any("assigned to" in str(m.get("text", "")).lower() for m in self.telegram.sent))

            # Review escalation appeal -> queues appeal outcome notification.
            reviewed = client.post(
                f"/grievances/officer/appeals/{esc_appeal_id}/review",
                json={"status": "upheld", "resolution_notes": "Supervisory team assigned urgent repair crew."},
            )
            self.assertEqual(reviewed.status_code, 200, reviewed.text)
            self.drain_outbox()
            self.assertTrue(
                any("Supervisory team assigned urgent repair crew." in str(m.get("text", "")) for m in self.telegram.sent)
            )

            # Sign in as the authorized Municipal ward_officer (who holds work_order:manage) to execute field work order & resolution.
            client.cookies.clear()
            local_auth = client.post(
                "/auth/officer-login",
                json={"email": "tg08.local@civicpulse.example", "password": "Tg08Local!2026"},
            ).raise_for_status().json()
            client.cookies.clear()
            client.headers["Authorization"] = f"Bearer {local_auth['access_token']}"

            # Dispatch and complete work order -> updates grievance & notifies citizen.
            wo = client.post(
                f"/grievances/officer/grievances/{gid}/work-orders",
                json={
                    "assigned_field_officer_id": local_officer_id,
                    "title": "Clear waste and sanitize lane",
                    "instructions": "Deploy compacting truck and disinfect the corner.",
                },
            )
            self.assertEqual(wo.status_code, 201, wo.text)
            wo_id = wo.json()["work_order_id"]
            wo_prog = client.put(
                f"/grievances/officer/work-orders/{wo_id}",
                json={"status": "in_progress", "completion_notes": "Crew arrived on site."},
            )
            self.assertEqual(wo_prog.status_code, 200, wo_prog.text)
            wo_done = client.put(
                f"/grievances/officer/work-orders/{wo_id}",
                json={"status": "completed", "completion_notes": "Area cleared and washed."},
            )
            self.assertEqual(wo_done.status_code, 200, wo_done.text)
            self.drain_outbox()
            self.assertTrue(any("Clear waste and sanitize lane" in str(m.get("text", "")) for m in self.telegram.sent))

            # Resolve & approve resolution photo -> citizen gets rating buttons & photo; unrated stays None!
            move(client, gid, "Resolved")
            photo = client.post(
                f"/grievances/officer/grievances/{gid}/resolution-evidence",
                files={"photo": ("done.png", _png_bytes(), "image/png")},
                data={"summary_en": "Cleared completely.", "summary_kn": "ಸಂಪೂರ್ಣವಾಗಿ ಸ್ವಚ್ಛಗೊಳಿಸಲಾಗಿದೆ."},
            )
            self.assertEqual(photo.status_code, 201, photo.text)
            self.drain_outbox()

            # Non-response must NEVER mark satisfaction_rating as satisfied!
            # Transferred Appeal must also remain visible to the assigned municipal officer under org RLS.
            detail_before_rating = client.get(f"/grievances/officer/grievances/{gid}").raise_for_status().json()
            self.assertIsNone(detail_before_rating["grievance"]["satisfaction_rating"])
            self.assertEqual(len(detail_before_rating["work_orders"]), 1)
            board = client.get("/grievances/officer/work-board").raise_for_status().json()["orders"]
            owned = next(item for item in board if item["id"] == wo_id)
            self.assertEqual(owned["case_id"], gid)
            self.assertEqual(owned["status"], "completed")
            self.assertNotIn("instructions", owned)
            self.assertEqual(len(detail_before_rating["appeals"]), 1)
            self.assertEqual(detail_before_rating["appeals"][0]["appeal_id"], esc_appeal_id)

            # Cross-jurisdiction officer MUST receive HTTP 403 on work orders, appeals & replies.
            client.cookies.clear()
            west = client.post(
                "/auth/officer-login",
                json={"email": "tg08.west@civicpulse.example", "password": "Tg08West!2026"},
            ).raise_for_status().json()
            client.cookies.clear()
            client.headers["Authorization"] = f"Bearer {west['access_token']}"
            west_orders = client.get("/grievances/officer/work-board").raise_for_status().json()["orders"]
            self.assertNotIn(wo_id, [item["id"] for item in west_orders])
            self.assertEqual(
                client.post(
                    f"/grievances/officer/grievances/{gid}/work-orders",
                    json={"assigned_field_officer_id": local_officer_id, "title": "Bad", "instructions": "Unauthorized."},
                ).status_code,
                403,
            )
            self.assertEqual(
                client.put(f"/grievances/officer/work-orders/{wo_id}", json={"status": "cancelled"}).status_code,
                403,
            )
            self.assertEqual(
                client.post(
                    f"/grievances/officer/appeals/{esc_appeal_id}/review",
                    json={"status": "dismissed", "resolution_notes": "Cross-jurisdiction attempt."},
                ).status_code,
                403,
            )

        # 3. Citizen explicitly rates resolution 4/5 with comment.
        self.telegram.tap(f"rate_grv:{gid}:4")
        self.run_bot()
        self.assertIn("4/5", self.say("Good cleanup, arrived on time."))
        with self.sessions() as db:
            rated = db.get(Grievance, gid)
            assert rated is not None
            self.assertEqual(rated.satisfaction_rating, 4)
            self.assertEqual(rated.satisfaction_comment, "Good cleanup, arrived on time.")

    def test_rejection_appeal_and_upheld_outcome_reopens_complaint(self) -> None:
        grievance = self.file_complaint()
        gid = grievance.grievance_id
        self.say("start updates")
        with self.live_queue_portal() as client:
            self.sign_in_officer(client)
            admin_auth = client.headers["Authorization"]
            move(client, gid, "Triaged")
            rej = client.put(
                f"/grievances/officer/grievances/{gid}/status",
                json={"status": "Rejected", "remark": "Outside civic boundary per initial check."},
            )
            self.assertEqual(rej.status_code, 200, rej.text)
            self.drain_outbox()

        self.telegram.tap(f"start_appeal:{gid}")
        self.run_bot()
        submitted = self.say("This road is inside Koramangala Ward 28, please inspect again.")
        self.assertIn("appeal", submitted.lower())

        with self.sessions() as db:
            appeal = db.scalars(
                select(Appeal).where(Appeal.grievance_id == gid, Appeal.appeal_type == "rejection_review")
            ).one()
            appeal_id = appeal.appeal_id

        with self.live_queue_portal() as client:
            client.headers["Authorization"] = admin_auth
            upheld = client.post(
                f"/grievances/officer/appeals/{appeal_id}/review",
                json={"status": "upheld", "resolution_notes": "Verified Ward 28 boundary; complaint reopened."},
            )
            self.assertEqual(upheld.status_code, 200, upheld.text)
            self.assertEqual(upheld.json()["grievance_status"], "Reopened")
            self.drain_outbox()
            self.assertTrue(
                any("Verified Ward 28 boundary; complaint reopened." in str(m.get("text", "")) for m in self.telegram.sent)
            )

    def test_sla_engine_delay_and_escalation_with_dedup_and_preferences(self) -> None:
        grievance = self.file_complaint()
        gid = grievance.grievance_id
        self.say("start updates")
        base_now = datetime.now(UTC)

        with self.sessions() as db:
            row = db.get(Grievance, gid)
            assert row is not None
            policy = SlaPolicy(
                org_id=row.org_id,
                category_code=row.category_code,
                priority=row.priority,
                sla_hours=24,
                escalation_l1_hours=12,
                escalation_l2_hours=36,
                is_demo_baseline=False,
            )
            db.add(policy)
            db.flush()
            row.sla_policy_id = policy.sla_policy_id
            row.created_at = base_now - timedelta(hours=15)
            row.sla_due_at = base_now + timedelta(hours=9)
            db.commit()

            # L1 delay sweep triggers once and deduplicates on second run.
            first = run_sla_sweep(db, settings=self.settings, now=base_now)
            second = run_sla_sweep(db, settings=self.settings, now=base_now)
            db.commit()
            self.assertEqual(first["l1_notified"], 1)
            self.assertEqual(second["l1_notified"], 0)

        self.drain_outbox()
        self.assertTrue(any("delayed past its expected target" in str(m.get("text", "")) for m in self.telegram.sent))

        # Citizen disables delay alerts via notification preferences -> L2 escalates DB status without spamming Telegram.
        self.say("/notifications")
        self.telegram.tap("pref_toggle:delay_alerts")
        self.run_bot()
        sent_before = len(self.telegram.sent)

        with self.sessions() as db:
            l2 = run_sla_sweep(db, settings=self.settings, now=base_now + timedelta(hours=25))
            db.commit()
            self.assertEqual(l2["l2_escalated"], 1)
            row = db.get(Grievance, gid)
            assert row is not None
            self.assertEqual(row.status, "Escalated")
            self.assertEqual(row.escalation_level, 2)

        self.drain_outbox()
        self.assertEqual(len(self.telegram.sent), sent_before)

    def test_outbox_dedup_rate_limiting_and_unreachable_chat_recovery(self) -> None:
        grievance = self.file_complaint()
        gid = grievance.grievance_id
        self.say("start updates")
        OUTBOX_RATE_LIMITER.reset()

        with self.sessions() as db:
            session = db.scalars(select(WhatsAppSession).where(WhatsAppSession.channel == "telegram")).one()
            r1 = queue_reply(
                db,
                session,
                OutboundReplySpec("text", "First deduplicated notice", grievance_id=gid),
                requires_updates_opt_in=True,
                dedup_key="tg08:dedup:1",
                notification_category="status_updates",
            )
            r2 = queue_reply(
                db,
                session,
                OutboundReplySpec("text", "Duplicate should be ignored", grievance_id=gid),
                requires_updates_opt_in=True,
                dedup_key="tg08:dedup:1",
                notification_category="status_updates",
            )
            self.assertEqual(r1.message_id, r2.message_id)
            queue_reply(
                db,
                session,
                OutboundReplySpec("text", "Second paced notice", grievance_id=gid),
                requires_updates_opt_in=True,
                dedup_key="tg08:dedup:2",
                notification_category="status_updates",
            )
            db.commit()

        # With rate limiter enabled, first message sends immediately; second is deferred (~1s per-chat limit).
        self.assertTrue(process_next_reply(self.settings, self.http, enforce_rate_limit=True))
        self.assertFalse(process_next_reply(self.settings, self.http, enforce_rate_limit=True))

        # Simulate blocked bot (HTTP 403) -> marks session unreachable and fails pending proactive alerts cleanly.
        def blocked_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(403, json={"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked by the user"})

        with httpx.Client(transport=httpx.MockTransport(blocked_handler)) as blocked_http:
            with self.sessions() as db:
                session = db.scalars(select(WhatsAppSession).where(WhatsAppSession.channel == "telegram")).one()
                queued_msg = db.scalar(
                    select(WhatsAppMessage).where(WhatsAppMessage.notification_dedup_key == "tg08:dedup:2")
                )
                assert queued_msg is not None
                queued_msg.dispatch_ready_at = None
                queue_reply(
                    db,
                    session,
                    OutboundReplySpec("text", "Third update should fail gracefully once blocked", grievance_id=gid),
                    requires_updates_opt_in=True,
                    dedup_key="tg08:dedup:3",
                    notification_category="status_updates",
                )
                db.commit()
            self.assertTrue(process_next_reply(self.settings, blocked_http, enforce_rate_limit=False))

        with self.sessions() as db:
            session = db.scalars(select(WhatsAppSession).where(WhatsAppSession.channel == "telegram")).one()
            self.assertEqual(session.bot_unreachable_reason, "blocked_by_user")
            self.assertIsNotNone(session.bot_unreachable_at)
            third = db.scalar(
                select(WhatsAppMessage).where(WhatsAppMessage.notification_dedup_key == "tg08:dedup:3")
            )
            assert third is not None
            self.assertEqual(third.delivery_status, "failed")

        # Officer conversation view exposes clear unreachable notice & blocks reply while blocked.
        with self.live_queue_portal() as client:
            self.sign_in_officer(client)
            conv = client.get(f"/grievances/officer/grievances/{gid}/conversation").raise_for_status().json()
            self.assertFalse(conv["can_reply"])
            self.assertEqual(conv["bot_unreachable_reason"], "blocked_by_user")
            self.assertIn("blocked", (conv["reply_block"] or "").lower())

        # When citizen unblocks and messages again, unreachable flag clears automatically.
        self.say("status")
        with self.sessions() as db:
            session = db.scalars(select(WhatsAppSession).where(WhatsAppSession.channel == "telegram")).one()
            self.assertIsNone(session.bot_unreachable_reason)

    def test_paid_telegram_broadcasts_and_stars_are_strictly_forbidden(self) -> None:
        with self.assertRaises(ValueError):
            telegram_call(self.http, self.settings, "sendInvoice", {"chat_id": USER})
        with self.assertRaises(ValueError):
            telegram_call(self.http, self.settings, "sendPaidMedia", {"chat_id": USER})
        with self.assertRaises(ValueError):
            telegram_call(
                self.http,
                self.settings,
                "sendMessage",
                {"chat_id": USER, "text": "Free only", "allow_paid_broadcast": True},
            )
        # Verify zero outbound HTTP requests were issued for forbidden calls.
        self.assertEqual(len(self.telegram.sent), 0)
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Grievance)), 0)
