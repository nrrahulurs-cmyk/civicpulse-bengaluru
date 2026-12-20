"""Hash-chained, append-only audit events, and the check that finds changed ones."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.logging import request_id_ctx
from app.db.models import AuditEvent

GENESIS_HASH = "0" * 64
# Every writer takes this PostgreSQL lock until its transaction ends, so the chain cannot fork.
_CHAIN_LOCK_ID = 7_304_026_001

_FIELDS_LEGACY_IMPORT = ("event_type", "actor_role", "details_json", "prev_hash")
_FIELDS_V1 = ("event_type", "actor_role", "target_type", "target_id", "details_json", "prev_hash")
_FIELDS_V2 = (*_FIELDS_V1, "actor_type", "actor_id", "org_id", "request_id")


def _digest(event: AuditEvent, fields: tuple[str, ...]) -> str:
    created_at = event.created_at
    created_at = created_at.replace(tzinfo=UTC) if created_at.tzinfo is None else created_at.astimezone(UTC)
    content = {name: getattr(event, name) for name in fields}
    content["created_at"] = created_at.isoformat()
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record_audit_event(
    db: Session,
    *,
    event_type: str,
    actor_type: str,
    actor_id: int | None,
    actor_role: str,
    org_id: int | None,
    target_type: str,
    target_id: str,
    details: dict[str, Any],
) -> AuditEvent:
    """Append a SHA-256 hash-chained audit event within the active DB transaction."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": _CHAIN_LOCK_ID})
    prev_hash = db.scalar(
        select(AuditEvent.entry_hash).order_by(AuditEvent.audit_id.desc()).limit(1)
    )
    event = AuditEvent(
        event_type=event_type,
        actor_type=actor_type,
        actor_id=actor_id,
        actor_role=actor_role,
        org_id=org_id,
        target_type=target_type,
        target_id=str(target_id),
        details_json=json.dumps(details, sort_keys=True, default=str),
        prev_hash=prev_hash or GENESIS_HASH,
        request_id=request_id_ctx.get() or "api",
        created_at=datetime.now(UTC),
    )
    event.entry_hash = _digest(event, _FIELDS_V2)
    db.add(event)
    # Sessions do not autoflush. Without this, a second event in the same transaction would fork the chain.
    db.flush()
    return event


def verify_audit_chain(db: Session) -> dict[str, Any]:
    """Recompute every hash and link, and report the first event that does not match."""
    expected_prev = GENESIS_HASH
    checked = 0
    for event in db.scalars(
        select(AuditEvent).order_by(AuditEvent.audit_id).execution_options(yield_per=500)
    ):
        problem = ""
        if event.prev_hash != expected_prev:
            problem = "An event before this one was removed, added or changed."
        elif event.entry_hash not in _accepted_hashes(event):
            problem = "This event was changed after it was recorded."
        if problem:
            return {
                "valid": False, "checked": checked, "first_invalid_audit_id": event.audit_id, "problem": problem,
            }
        expected_prev = event.entry_hash
        checked += 1
    return {"valid": True, "checked": checked, "first_invalid_audit_id": None, "problem": None}


def _accepted_hashes(event: AuditEvent) -> set[str]:
    # Events recorded before TG-02 covered fewer fields. Their hashes are kept as they were.
    hashes = {_digest(event, _FIELDS_V2), _digest(event, _FIELDS_V1)}
    if event.event_type == "LEGACY_SQLITE_MIGRATION":
        hashes.add(_digest(event, _FIELDS_LEGACY_IMPORT))
    return hashes
