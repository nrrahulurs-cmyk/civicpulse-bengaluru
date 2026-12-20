"""The one set of status and reopening rules. Every channel and portal follows it."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Assignment, Grievance, GrievanceStatusHistory

# "Under Review" is an older name for "Triaged". Old records keep it, and nothing moves into it.
# "Assigned" also needs an assigned officer. Work may start without one until assignment exists (TG-06).
TRANSITIONS: dict[str, tuple[str, ...]] = {
    "Submitted": ("Triaged", "Assigned", "Escalated"),
    "Under Review": ("Assigned", "Field Inspection", "In Progress", "Escalated", "Rejected"),
    "Triaged": ("Assigned", "Field Inspection", "In Progress", "Escalated", "Rejected"),
    "Assigned": ("Field Inspection", "In Progress", "Escalated"),
    "Field Inspection": ("In Progress", "Pending Verification", "Escalated"),
    "In Progress": ("Pending Verification", "Resolved", "Escalated"),
    "Pending Verification": ("Resolved", "In Progress"),
    "Escalated": ("Assigned", "In Progress", "Resolved", "Rejected"),
    # Only the citizen can reopen a resolved complaint.
    "Resolved": (),
    "Reopened": ("Triaged", "Escalated"),
    "Rejected": (),
}
STATUSES = frozenset(TRANSITIONS)

REOPEN_WINDOW = timedelta(days=7)
MAX_REOPENS = 2
MIN_REOPEN_REASON = 10
MIN_REJECTION_REASON = 15
MAX_REMARK = 500

_STATUS_KN = {
    "Submitted": "ಸಲ್ಲಿಸಲಾಗಿದೆ", "Under Review": "ಪರಿಶೀಲನೆಯಲ್ಲಿದೆ",
    "Triaged": "ಆದ್ಯತೆ ನಿರ್ಧರಿಸಲಾಗಿದೆ", "Assigned": "ನಿಯೋಜಿಸಲಾಗಿದೆ",
    "Field Inspection": "ಸ್ಥಳ ಪರಿಶೀಲನೆ", "In Progress": "ಕೆಲಸ ಪ್ರಗತಿಯಲ್ಲಿದೆ",
    "Pending Verification": "ದೃಢೀಕರಣ ಬಾಕಿ", "Resolved": "ಪರಿಹರಿಸಲಾಗಿದೆ",
    "Escalated": "ಮೇಲಧಿಕಾರಿಗೆ ಕಳುಹಿಸಲಾಗಿದೆ", "Reopened": "ಮತ್ತೆ ತೆರೆಯಲಾಗಿದೆ",
    "Rejected": "ತಿರಸ್ಕರಿಸಲಾಗಿದೆ",
}


class GrievanceServiceError(RuntimeError):
    """Domain error mapped cleanly to HTTP errors or conversational bot responses."""

    def __init__(self, status_code: int, detail: str, detail_kn: str = "") -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.detail_kn = detail_kn or detail


def status_label(status: str, lang: str) -> str:
    return _STATUS_KN.get(status, status) if lang == "kn" else status


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def has_assigned_officer(db: Session, grievance: Grievance) -> bool:
    return db.scalar(
        select(Assignment.assignment_id).where(
            Assignment.grievance_id == grievance.grievance_id, Assignment.is_active.is_(True)
        ).limit(1)
    ) is not None


def next_statuses(db: Session, grievance: Grievance) -> list[str]:
    """Statuses that can follow the current one, before the officer's own permissions are applied."""
    following = TRANSITIONS.get(grievance.status, ())
    return [name for name in following if name != "Assigned" or has_assigned_officer(db, grievance)]


def check_transition(db: Session, grievance: Grievance, new_status: str, remark: str) -> None:
    current = grievance.status
    if new_status not in TRANSITIONS.get(current, ()):
        raise GrievanceServiceError(400, f"A complaint cannot move from '{current}' to '{new_status}'.")
    if new_status == "Assigned" and not has_assigned_officer(db, grievance):
        raise GrievanceServiceError(400, "Assign an officer before using this status.")
    if new_status == "Rejected" and len(remark) < MIN_REJECTION_REASON:
        raise GrievanceServiceError(
            400, f"Give the citizen a reason of at least {MIN_REJECTION_REASON} characters when rejecting."
        )
    if len(remark) > MAX_REMARK:
        raise GrievanceServiceError(400, f"Keep the note under {MAX_REMARK} characters.")


def reopen_until(grievance: Grievance) -> datetime | None:
    """The last moment a citizen may reopen this complaint, if it can be reopened at all."""
    if grievance.status != "Resolved" or int(grievance.reopen_count or 0) >= MAX_REOPENS:
        return None
    return _as_utc(grievance.resolved_at or grievance.updated_at) + REOPEN_WINDOW


def can_reopen(grievance: Grievance) -> bool:
    until = reopen_until(grievance)
    return until is not None and datetime.now(UTC) <= until


def check_reopen(grievance: Grievance) -> None:
    if grievance.status != "Resolved":
        raise GrievanceServiceError(
            400,
            f"Only a resolved complaint can be reopened. This one is '{grievance.status}'.",
            f"ಪರಿಹರಿಸಿದ ದೂರನ್ನು ಮಾತ್ರ ಪುನಃ ತೆರೆಯಬಹುದು. ಈ ದೂರಿನ ಸ್ಥಿತಿ: {status_label(grievance.status, 'kn')}.",
        )
    if int(grievance.reopen_count or 0) >= MAX_REOPENS:
        raise GrievanceServiceError(
            400,
            f"This complaint was already reopened {MAX_REOPENS} times. Please file a new complaint.",
            f"ಈ ದೂರನ್ನು ಈಗಾಗಲೇ {MAX_REOPENS} ಬಾರಿ ಪುನಃ ತೆರೆಯಲಾಗಿದೆ. ದಯವಿಟ್ಟು ಹೊಸ ದೂರು ಸಲ್ಲಿಸಿ.",
        )
    if not can_reopen(grievance):
        raise GrievanceServiceError(
            400,
            f"A complaint can be reopened within {REOPEN_WINDOW.days} days of being resolved. "
            "Please file a new complaint.",
            f"ಪರಿಹರಿಸಿದ {REOPEN_WINDOW.days} ದಿನಗಳ ಒಳಗೆ ಮಾತ್ರ ದೂರನ್ನು ಪುನಃ ತೆರೆಯಬಹುದು. ದಯವಿಟ್ಟು ಹೊಸ ದೂರು ಸಲ್ಲಿಸಿ.",
        )


def clean_reopen_reason(reason: str) -> str:
    cleaned = reason.strip()
    if not MIN_REOPEN_REASON <= len(cleaned) <= MAX_REMARK:
        raise GrievanceServiceError(
            400,
            f"Please give a reason of {MIN_REOPEN_REASON} to {MAX_REMARK} characters.",
            f"ದಯವಿಟ್ಟು {MIN_REOPEN_REASON} ರಿಂದ {MAX_REMARK} ಅಕ್ಷರಗಳ ಕಾರಣ ನೀಡಿ.",
        )
    return cleaned


def record_status(
    db: Session, grievance: Grievance, *, from_status: str | None, actor_type: str, actor_id: int | None,
    at: datetime, remark: str = "",
) -> None:
    db.add(
        GrievanceStatusHistory(
            grievance_id=grievance.grievance_id, org_id=grievance.org_id, citizen_id=grievance.citizen_id,
            from_status=from_status, to_status=grievance.status, changed_by_type=actor_type,
            changed_by_id=actor_id, remark=remark or None, created_at=at,
        )
    )


def status_history(db: Session, grievance: Grievance) -> list[dict[str, Any]]:
    """Every recorded status, oldest first. It names the role that made a change, never the person."""
    entries: list[dict[str, Any]] = [
        {
            "status": row.to_status, "status_kn": status_label(row.to_status, "kn"),
            "changed_by": row.changed_by_type, "remark": row.remark, "at": _as_utc(row.created_at).isoformat(),
        }
        for row in db.scalars(
            select(GrievanceStatusHistory)
            .where(GrievanceStatusHistory.grievance_id == grievance.grievance_id)
            .order_by(GrievanceStatusHistory.history_id)
        )
    ]
    if not entries or entries[-1]["status"] != grievance.status:
        # Older records may have reached this status before history was kept, so its time is unknown.
        entries.append({
            "status": grievance.status, "status_kn": status_label(grievance.status, "kn"),
            "changed_by": None, "remark": None, "at": None,
        })
    return entries
