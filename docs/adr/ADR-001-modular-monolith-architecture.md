# ADR-001: Modular Monolith Architecture with FastAPI

- **Status:** Accepted (Task 01)
- **Date:** 2026-12-10

## Context

The repository currently uses a single FastAPI application (`backend/main.py`) with routers and local ML modules. Scaling to CivicPulse Bengaluru adds RBAC, GBA 5-corporation/ward spatial lookup, SLA tracking, DPDP privacy flows, audit logging, and interoperability adapters.

## Decision

Retain a **FastAPI Modular Monolith** rather than splitting into separate microservices (Auth Service, Grievance Service, AI Service, Spatial Service). Organize domains cleanly under `backend/app/` modules (`core`, `db`, `auth`, `jurisdiction`, `grievances`, `ai`, `analytics`, `privacy`, `interop`) communicating via in-process interfaces and ACID database transactions.

## Consequences

- **Positive:** Atomic transactions between grievance state updates, SLA logs, notifications, and hash-chained `audit_logs`; zero distributed network latency or DevOps overhead; simple single-container/single-process deployment suitable for municipal pilots.
- **Negative / Mitigation:** CPU-bound ML model training remains an offline CLI job (`python -m ai.train_model`), while inference uses a lightweight cached linear pipeline (`< 5 ms` per request) so API event loops remain responsive.
