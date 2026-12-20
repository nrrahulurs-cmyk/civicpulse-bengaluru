# ADR-008: Canonical 10-State Workflow, SLA Escalation Matrix & Hash-Chained Audit Log

- **Status:** Accepted (Task 02)
- **Date:** 2026-12-10

## Context

Task 01 exposed status inconsistency between `track-grievance.html` (5 statuses including `Assigned` + `Rejected`) and `officer-dashboard.html` (omits `Assigned`), zero SLA deadline tracking, zero field verification or citizen reopen loop, and zero tamper-evident audit logging.

## Decision

1. Adopt a single canonical **10-state Grievance Finite State Machine** (`Submitted`, `Triaged`, `Assigned`, `Field Inspection`, `In Progress`, `Pending Verification`, `Resolved`, `Escalated`, `Reopened`, `Rejected`) enforced server-side in `app/grievances/state_machine.py`.
2. Compute `sla_due_at` at intake from configurable `sla_policies` (`category_code` × `priority`), pausing on `Pending Verification`/`Resolved`/`Rejected` and resuming on `Reopened`.
3. Record all auth, transition, AI override, and DPDP privacy actions in an append-only `audit_logs` table linked via SHA-256 `prev_hash` chaining, verifiable via `/api/v1/audit/verify`.

## Consequences

- **Positive:** Eliminates UI/backend status drift, enforces accountability against arbitrary rejections (`supervisor+` only with mandatory remarks), and provides verifiable audit evidence for procurement evaluation.
- **Negative / Mitigation:** Existing `grievance.db` statuses (`Submitted`, `In Progress`, `Resolved`, etc.) map cleanly 1:1 inside Task 03's Alembic migration.
