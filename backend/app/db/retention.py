"""Data retention schedules and DPDP Act 2023 automated retention sweep."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TypedDict

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Attachment, Notification, RetentionPolicy, UserSession


class RetentionPolicySeed(TypedDict):
    table_name: str
    retention_days: int
    action: str
    legal_basis: str


DEFAULT_RETENTION_POLICIES: list[RetentionPolicySeed] = [
    {
        "table_name": "user_sessions",
        "retention_days": 30,
        "action": "purge",
        "legal_basis": "Security hygiene: purge revoked/expired authentication sessions after 30 days",
    },
    {
        "table_name": "notifications",
        "retention_days": 365,
        "action": "purge",
        "legal_basis": "DPDP data minimization: retain read citizen notifications for 12 months",
    },
    {
        "table_name": "attachments",
        "retention_days": 1825,
        "action": "archive",
        "legal_basis": "Municipal grievance audit retention: 5 years after resolution",
    },
    {
        "table_name": "audit_events",
        "retention_days": 2555,
        "action": "archive",
        "legal_basis": "Statutory civic audit integrity: immutable 7-year retention",
    },
]


def ensure_retention_policies(session: Session) -> None:
    """Idempotently seed baseline retention schedules."""
    for item in DEFAULT_RETENTION_POLICIES:
        existing = session.scalar(
            select(RetentionPolicy).where(RetentionPolicy.table_name == item["table_name"])
        )
        if not existing:
            session.add(
                RetentionPolicy(
                    table_name=item["table_name"],
                    retention_days=item["retention_days"],
                    action=item["action"],
                    legal_basis=item["legal_basis"],
                )
            )


def run_retention_sweep(session: Session, *, now: datetime | None = None) -> dict[str, int]:
    """Purge expired sessions and read notifications past their configured retention window."""
    current = now or datetime.now(UTC)
    policies = {
        p.table_name: p
        for p in session.scalars(select(RetentionPolicy).where(RetentionPolicy.is_active.is_(True)))
    }

    purged_sessions = 0
    if "user_sessions" in policies:
        cutoff = current - timedelta(days=policies["user_sessions"].retention_days)
        res = session.execute(delete(UserSession).where(UserSession.expires_at < cutoff))
        purged_sessions = int(res.rowcount or 0)

    purged_notifications = 0
    if "notifications" in policies:
        cutoff = current - timedelta(days=policies["notifications"].retention_days)
        res = session.execute(
            delete(Notification).where(
                Notification.is_read.is_(True),
                Notification.created_at < cutoff,
            )
        )
        purged_notifications = int(res.rowcount or 0)

    expired_attachments = len(
        list(
            session.scalars(
                select(Attachment).where(
                    Attachment.retention_until.is_not(None),
                    Attachment.retention_until < current,
                )
            )
        )
    )

    return {
        "purged_sessions": purged_sessions,
        "purged_notifications": purged_notifications,
        "attachments_due_for_archive": expired_attachments,
    }
