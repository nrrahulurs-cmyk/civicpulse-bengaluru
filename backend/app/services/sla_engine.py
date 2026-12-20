"""SLA enforcement engine: detect significant delays, escalate overdue cases, and queue alerts."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_event
from app.core.config import Settings
from app.db.base import create_session_factory
from app.db.models import Grievance, Notification, SlaPolicy
from app.db.rls import apply_rls_context
from app.services.grievance_workflow import TRANSITIONS, record_status


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def run_sla_sweep(
    db: Session,
    *,
    settings: Settings,
    now: datetime | None = None,
) -> dict[str, int]:
    """Evaluate active grievances against configured SLA deadlines and queue deduplicated delay alerts."""
    from app.messaging.conversation import push_sla_delay_update

    current = _as_utc(now or datetime.now(UTC))
    apply_rls_context(db, role="system_migration")
    candidates = list(
        db.scalars(
            select(Grievance)
            .where(
                Grievance.status.notin_(("Resolved", "Rejected")),
                Grievance.sla_paused_at.is_(None),
                Grievance.sla_due_at.is_not(None),
                Grievance.sla_delay_notified_level < 2,
            )
            .order_by(Grievance.grievance_id)
            .limit(200)
        )
    )
    checked = 0
    l1_notified = 0
    l2_escalated = 0

    for row in candidates:
        checked += 1
        grievance = db.scalar(
            select(Grievance)
            .where(Grievance.grievance_id == row.grievance_id)
            .with_for_update(skip_locked=True)
        )
        if grievance is None or grievance.sla_due_at is None or grievance.sla_paused_at is not None:
            continue
        if grievance.status in ("Resolved", "Rejected"):
            continue

        created = _as_utc(grievance.created_at)
        due = _as_utc(grievance.sla_due_at)
        policy = db.get(SlaPolicy, grievance.sla_policy_id) if grievance.sla_policy_id else None
        if policy is not None:
            l1_at = min(created + timedelta(hours=policy.escalation_l1_hours), due)
            l2_at = max(created + timedelta(hours=policy.escalation_l2_hours), due)
        else:
            l1_at = due
            l2_at = due + max(due - created, timedelta(hours=24))

        target_level = 0
        if current >= l2_at and int(grievance.sla_delay_notified_level or 0) < 2:
            target_level = 2
        elif current >= l1_at and int(grievance.sla_delay_notified_level or 0) < 1:
            target_level = 1

        if target_level == 0:
            continue

        prev_status = grievance.status
        grievance.sla_delay_notified_level = target_level
        grievance.escalation_level = max(int(grievance.escalation_level or 0), target_level)
        grievance.escalated_at = grievance.escalated_at or current
        grievance.updated_at = current

        if target_level >= 2 and "Escalated" in TRANSITIONS.get(prev_status, ()):
            grievance.status = "Escalated"
            record_status(
                db,
                grievance,
                from_status=prev_status,
                actor_type="system",
                actor_id=None,
                at=current,
                remark="Automatic SLA escalation due to significant unresolved delay.",
            )

        db.add(
            Notification(
                recipient_type="citizen",
                citizen_id=grievance.citizen_id,
                grievance_id=grievance.grievance_id,
                channel="in_app",
                title_en=(
                    f"Grievance {grievance.tracking_code} escalated due to delay"
                    if target_level >= 2
                    else f"Delay update for grievance {grievance.tracking_code}"
                ),
                title_kn=(
                    f"ದೂರು {grievance.tracking_code} ವಿಳಂಬದ ಕಾರಣ ಮೇಲಧಿಕಾರಿಗೆ ಕಳುಹಿಸಲಾಗಿದೆ"
                    if target_level >= 2
                    else f"ದೂರು {grievance.tracking_code} ವಿಳಂಬ ಮಾಹಿತಿ"
                ),
                message_en=(
                    f"Grievance {grievance.tracking_code} passed its service deadline and has been escalated."
                    if target_level >= 2
                    else f"Grievance {grievance.tracking_code} is delayed past its expected target; supervisory review has been alerted."
                ),
                message_kn=(
                    f"ದೂರು {grievance.tracking_code} ಸೇವಾ ಅವಧಿಯನ್ನು ಮೀರಿದ್ದು ಮೇಲಧಿಕಾರಿಗೆ ಕಳುಹಿಸಲಾಗಿದೆ."
                    if target_level >= 2
                    else f"ದೂರು {grievance.tracking_code} ನಿಗದಿತ ಅವಧಿಗಿಂತ ವಿಳಂಬವಾಗಿದೆ; ಮೇಲ್ವಿಚಾರಕರ ಗಮನಕ್ಕೆ ತರಲಾಗಿದೆ."
                ),
                is_read=False,
                created_at=current,
            )
        )
        record_audit_event(
            db,
            event_type="SLA_ESCALATION_L2" if target_level >= 2 else "SLA_DELAY_ALERT_L1",
            actor_type="system",
            actor_id=None,
            actor_role="system",
            org_id=grievance.org_id,
            target_type="grievance",
            target_id=str(grievance.grievance_id),
            details={
                "tracking_code": grievance.tracking_code,
                "level": target_level,
                "from_status": prev_status,
                "to_status": grievance.status,
                "sla_due_at": due.isoformat(),
            },
        )
        push_sla_delay_update(db, grievance=grievance, level=target_level, settings=settings)
        if target_level >= 2:
            l2_escalated += 1
        else:
            l1_notified += 1

    db.flush()
    return {"checked": checked, "l1_notified": l1_notified, "l2_escalated": l2_escalated}


def run_sla_sweep_session(settings: Settings) -> dict[str, int]:
    """Run one transactional SLA sweep in the background worker."""
    with create_session_factory(settings.database_url)() as db:
        result = run_sla_sweep(db, settings=settings)
        db.commit()
        return result
