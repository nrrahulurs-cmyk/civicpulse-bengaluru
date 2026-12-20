# ADR-009: Incremental Monorepo Migration to TypeScript, Next.js & React Native/Expo

- **Status:** Accepted (Task 03) — Supersedes `ADR-005`
- **Date:** 2026-12-11

## Context

Following the Task 01 audit and Task 02 specification, Task 03 calls for establishing a unified, production-ready monorepo covering Citizen Web, Government Web, Mobile (field workers & citizens), FastAPI Backend, AI Workers, Shared Contracts, and Design Tokens—while preserving existing functionality and avoiding premature microservices or big-bang rewrites.

## Decision

1. **NPM Workspaces + Modular Python Backend Monorepo:**
   - `packages/contracts` (`@civicpulse/contracts`): Shared strict TypeScript domain types (`UserRole`, `CorporationCode`, `GrievanceStatus`, `HealthResponse`, `ApiErrorEnvelope`, verified `BENGALURU_CORPORATIONS` ward counts).
   - `packages/design-tokens` (`@civicpulse/design-tokens`): Shared WCAG 2.1 AA contrast-verified civic color, spacing, and bilingual English/Kannada typography tokens exported as CSS variables and TypeScript constants.
   - `apps/citizen-web` & `apps/gov-web`: Incremental **Next.js 15 + React 18.3 + TypeScript** applications separating public citizen blast radius from internal government operations while consuming shared contracts and design tokens.
   - `apps/mobile`: **React Native / Expo SDK 52 + TypeScript** workspace targeting field workers and citizens needing offline photo/GPS capture.
   - `backend/`: Modular FastAPI monolith (`app/core`, `app/api`, `app/factory.py`) paired with `workers/ai_worker.py`, retaining full compatibility with `ai/`, `database/`, and `routers/` during incremental migrations.
   - `frontend/`: Legacy static HTML/CSS/JS portal **preserved intact** and served on port `5500` until page-by-page parity is achieved in Phase 5.
2. **React 18.3 Alignment:** Align on `react@18.3.1` across Next.js 15 and React Native 0.76 / Expo 52 to eliminate workspace peer-dependency duplication.

## Consequences

- **Positive:** Single source of truth for domain contracts and accessible tokens across web + mobile; zero downtime for existing citizen/officer flows; clean separation between public and government web origins.
- **Negative / Mitigation:** Both legacy `frontend/` and Next.js shells coexist until Phase 5 migration completes; documented clearly in `README.md` and `run.py` (`--with-next`).
