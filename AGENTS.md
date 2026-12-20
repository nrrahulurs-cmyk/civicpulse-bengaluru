# AGENTS.md — CivicPulse Bengaluru Engineering Constitution

This repository implements **CivicPulse Bengaluru**, a Bengaluru-exclusive civic governance, grievance resolution, and municipal intelligence platform built with a **strict ₹0 additional development budget** on self-hosted open-source infrastructure and locally hosted AI models.

---

## 1. Non-Negotiable Product & Engineering Guardrails

1. **Preserve Completed Work (Tasks 01–05):**
   - Do **not** restart or rebuild completed Tasks 01–05 (Monorepo/FastAPI/PostgreSQL 16+PostGIS+pgvector/Alembic `0001`–`0004`/RLS/OIDC PKCE+RS256 JWKS/Admin TOTP MFA/Approved Officer Onboarding/8-Role RBAC/`staff_scopes`/HttpOnly Cookie+CSRF Sessions/Account Recovery/Rate Limiting/Zero Prod Demo Credentials).
   - Inspect existing files, schemas, migrations, and tests before modifying any code.
2. **Telegram and Web Citizen Channels & ₹0 Budget Discipline (`ADR-014`):**
   - Citizens use the official **Telegram Bot API** or the **Citizen Portal**. They must **not** need to install a project app.
   - Every channel creates and changes complaints only through `app/services/grievance_service.py` and the same database. Never copy complaint rules into a channel.
   - WhatsApp is retired. Keep its old records readable. Never add unofficial messaging automation.
   - **Native citizen Android/iOS & native field mobile development (`apps/mobile`) is cancelled.** Retain the **accessible Citizen Web alternative** (`apps/citizen-web` / `frontend/`), **Government Command Centre** (`apps/gov-web` / `frontend/`), and build a **responsive, offline-capable Field Worker PWA** instead of native field apps.
   - **Zero Paid Services:** Never use paid AI APIs, paid map APIs, paid cloud databases, or hosted PaaS services. Never execute potentially billable operations.
3. **Locally Hosted AI Grounded in Hardware (`Apple M4, 16 GiB RAM`):**
   - Fast deterministic triage/classification runs in-process via `scikit-learn` (`< 25 ms`).
   - Generative / vision / semantic embedding / voice-note processing runs locally via Ollama (`gemma3:4b`, `llama3.2:1b`, `nomic-embed-text`) and local `openai-whisper` + `ffmpeg`, staying strictly advisory (`advisory_only: true`), inspectable, and subject to human officer review.
4. **No Fabricated Data or Integrations:**
   - Never fabricate GBA or City Corporation ward polygons, officer rosters, SLAs, external tickets, test outputs, or statistics.
   - Keep external parastatal/government adapters (BWSSB, BESCOM, BDA, Sakala/Open311) in explicit `dry_run` mode unless authorized credentials are configured.
5. **Security, Privacy & Bilingual Accessibility:**
   - Enforce authentication (`401`) and 8-role RBAC + jurisdiction/ward/ownership scoping (`403`) on every protected endpoint and media path.
   - Save each Telegram update before acknowledging it, and process it once. Never log the bot token or request URLs that contain it. Never change `MESSAGING_IDENTITY_KEY` on an installation with conversations.
   - Never commit secrets, store tokens in `localStorage`, interpolate untrusted text into `innerHTML`, or retain GPS EXIF metadata on citizen uploads.
   - Kannada (`kn`) and English (`en`) are equal first-class languages targeting GIGW 3.0, WCAG 2.1 AA, and India DPDP Act 2023 alignment.
6. **Gated Execution Over Tasks 06–27:**
   - Work strictly **one task at a time** from the consolidated `docs/TASKS.md` (**Tasks 01–27**).
   - Every task requires: **(1) Implementation Plan**, **(2) Acceptance Criteria**, **(3) Clean Implementation**, **(4) Terminal Verification** (`pytest`, `ruff`, `mypy`, JS/TS checks as applicable), **(5) Browser Verification** where applicable, and **(6) a Walkthrough Artifact** + updates to `docs/PROGRESS.md`, `docs/TASKS.md`, and `docs/TEST_REPORT.md` using only directly observed results.

---

## 2. Repository Structure

```text
smart-grievance-public-management-system/
├── AGENTS.md                        # Repository rules & contributor constitution
├── package.json                     # NPM workspaces
├── docker-compose.yml               # Local/pilot self-hosted stack (+ optional Keycloak & Ollama)
├── run.py                           # Unified local startup & config validator
├── apps/
│   ├── citizen-web/                 # Accessible Citizen Web Alternative (Next.js + TS)
│   ├── gov-web/                     # Government Command Centre & Ops Console (Next.js + TS)
│   └── field-pwa/                   # [Planned Task 25] Responsive Offline Field Worker PWA
├── packages/
│   ├── contracts/                   # Shared TS domain contracts (@civicpulse/contracts)
│   └── design-tokens/               # Shared civic WCAG AA tokens (@civicpulse/design-tokens)
├── infra/
│   ├── docker/                      # Postgres+PostGIS+pgvector, Backend & Web Dockerfiles, Nginx
│   ├── oidc/                        # Keycloak civicpulse-realm.json reference export
│   └── scripts/                     # Verified pg_dump/pg_restore backup scripts
├── docs/                            # Realigned specs, ADRs (ADR-001..015), Tasks 01–27
├── backend/
│   ├── alembic/                     # Alembic revisions 0001..0018
│   ├── app/
│   │   ├── auth/                    # OIDC RS256 JWKS/PKCE, MFA, RBAC, Sessions, Recovery, Lockout
│   │   ├── core/                    # Config, structured logging, middleware, error envelopes
│   │   ├── db/                      # SQLAlchemy 2.0 ORM, PostGIS/pgvector types, RLS, seeders
│   │   ├── services/                # Shared grievance service for every channel
│   │   ├── messaging/               # Conversation, outbox, evidence, speech and identity
│   │   ├── telegram/                # Telegram client, inbox, webhook, workers and branding
│   │   ├── media/                   # File validation and EXIF removal
│   │   └── jurisdiction/            # Verified GBA, corporation, ward and agency data
│   ├── workers/                     # AI & SLA background workers (`workers.ai_worker`)
│   ├── routers/                     # FastAPI HTTP routers (`auth`, `admin`, `grievances`, `officer_messaging`, `classification`)
│   └── tests/                       # Backend, security, migration, live PG & channel suites
└── frontend/                        # Preserved accessible legacy portal (port 5500)
```

---

## 3. Quality Gate Commands

```bash
cd backend && python3 -m pytest -v
cd backend && python3 -m ruff check .
cd backend && python3 -m mypy .
node --check frontend/js/app.js && node --check frontend/js/officer-dashboard.js
python3 run.py --check
npm run typecheck && npm run lint && npm run build:web
```
