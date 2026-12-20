# ADR-010: PostgreSQL 16 + PostGIS + pgvector with Normalized Governance Schema & Row-Level Security

- **Status:** Accepted (Task 04) — Supersedes SQLite dev choice in `ADR-002` while retaining dialect-portable ORM types for offline CI/testing
- **Date:** 2026-12-11

## Context

Task 04 requires replacing the single-file SQLite prototype database with a government-grade relational, spatial, and vector-capable store supporting:
- Normalized schemas for organizations, jurisdictions, wards, citizens, officers, permissions, grievances, attachments, assignments, work orders, SLA policies, appeals, notifications, assets, AI evaluations, audit events, and retention policies.
- Spatial queries (PostGIS `SRID 4326`) and semantic grievance similarity (pgvector `Vector(384)`).
- Multi-tenant cross-organization isolation enforced inside the database via PostgreSQL Row-Level Security (RLS).

## Decision

1. **Primary Database Target:** **PostgreSQL 16** with **PostGIS** (`postgis`) and **pgvector** (`vector`) extensions, connected via SQLAlchemy 2.0 + `psycopg` (v3) and managed via **Alembic** migrations.
2. **Dialect-Adaptive Custom Types:** Define `GeoPointType`, `GeoPolygonType`, and `EmbeddingVectorType` (`TypeDecorator`) compiling to native `Geometry(..., srid=4326)` and `Vector(384)` on PostgreSQL while degrading cleanly to validated JSON/Text columns on SQLite when testing offline without a running PostgreSQL server.
3. **Database-Enforced Multi-Org Isolation (RLS):** Enable `ROW LEVEL SECURITY` (`FORCE ROW LEVEL SECURITY`) on tenant/org-scoped tables (`grievances`, `assignments`, `work_orders`, `appeals`, `assets`, `ai_evaluations`, `attachments`) driven by per-transaction `SET LOCAL app.current_org_id`, `app.current_user_id`, and `app.current_role`.
4. **Backup & Retention:** Provide `pg_dump` / `pg_restore` verified backup/restore scripts (`infra/scripts/`) and declarative `retention_policies` rows aligned with DPDP Act 2023.

## Consequences

- **Positive:** Defense-in-depth organization isolation (DB RLS backs up FastAPI RBAC), native spatial ward containment & near-duplicate vector search, and repeatable Alembic upgrades/rollbacks.
- **Host Environment Note:** Where a host lacks a running PostgreSQL daemon (such as Task 04 host blocker `B-04`), Alembic DDL & data-preservation tests execute against SQLite while live PostgreSQL extension, RLS, and `pg_dump` checks remain gated until PostgreSQL is started.
