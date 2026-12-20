# ADR-002: Relational Storage with SQLAlchemy 2.0, Alembic, and SQLite-to-PostgreSQL Portability

- **Status:** Accepted (Task 01)
- **Date:** 2026-12-10

## Context

The current `backend/database/database.py` executes raw `sqlite3` DDL strings (`CREATE TABLE IF NOT EXISTS`) with no schema versioning or migration rollback path. Production civic deployments typically require PostgreSQL, while local pilot demos benefit from zero-setup SQLite.

## Decision

Adopt **SQLAlchemy 2.0** (core/ORM) with **Alembic** migrations supporting **SQLite** in local/development (`DATABASE_URL=sqlite:///...`) and **PostgreSQL 16+** in staging/production without vendor lock-in. Keep all spatial ward boundary lookups compatible with pure Python + JSON/GeoJSON polygons so SQLite dev environments work identically without requiring PostGIS locally.

## Consequences

- **Positive:** Repeatable schema evolution, strict preservation of existing data through tested migrations, parameterized queries by default, and clean path to PostgreSQL/PostGIS in government infrastructure.
- **Negative / Mitigation:** Requires adding `alembic` and `sqlalchemy` dependencies (SQLAlchemy 2.0.41 is already installed) and maintaining dual-dialect migration compatibility (tested via SQLite in CI).
