# CivicPulse Bengaluru

Bengaluru-exclusive civic governance, grievance resolution, and municipal intelligence platform built for the **Greater Bengaluru Authority (GBA)**, five City Corporations (**West, North, South, Central, East**), and Bengaluru civic agencies.

> **Note:** CivicPulse Bengaluru is an independent civic engineering transformation intended for pilot and procurement readiness evaluation. It does not claim official government approval or certification.

## Monorepo Layout

```text
├── apps/
│   ├── citizen-web/         # Next.js + TypeScript Citizen Web portal (accessible alternative)
│   └── gov-web/             # Next.js + TypeScript Government & GBA Command Centre
├── packages/
│   ├── contracts/           # Shared TypeScript domain contracts & Bengaluru constants
│   └── design-tokens/       # WCAG 2.1 AA civic design tokens (CSS + TypeScript)
├── backend/
│   ├── app/                 # FastAPI modules: sign-in, shared grievance service, messaging, Telegram, wards
│   ├── workers/             # AI batch & model training worker (`workers.ai_worker`)
│   ├── ai/                  # TF-IDF + LogisticRegression classifier & priority engine
│   ├── database/            # SQLite connection & environment-gated dev seeding
│   ├── routers/             # HTTP routers (`auth`, `admin`, `grievances`, `officer_messaging`, `classification`)
│   └── tests/               # Pytest unit & integration tests
├── frontend/                # Preserved legacy citizen/officer web portal (port 5500)
├── infra/docker/            # Non-root backend/web Dockerfiles & Nginx proxy config
├── docs/                    # PRD, SRS, HLD, LLD, ERD, API contracts, Threat Model, ADRs
├── docker-compose.yml       # Multi-service containerized stack
└── run.py                   # One-command local startup & config validator
```

## Quick Start (One Command)

1. Copy `.env.example` to `.env` if custom values are needed:
   ```bash
   cp .env.example .env
   ```
2. Validate environment & start local servers (`127.0.0.1:8001` API + `127.0.0.1:5500` Web):
   ```bash
   python3 run.py
   ```
   Include Next.js portals (`127.0.0.1:3000` and `127.0.0.1:3001`) via:
   ```bash
   python3 run.py --with-next
   ```

## Local Endpoints & Demo Accounts (Development Only)

- **Backend API & Docs (development only):** `http://127.0.0.1:8001/docs` (`/healthz`, `/readyz`)
- **Legacy Citizen Portal:** `http://127.0.0.1:5500/pages/login.html` (register via portal or sign in via OIDC PKCE)
- **Legacy Officer Portal:** `http://127.0.0.1:5500/pages/officer-login.html` (provisioned via approved officer onboarding or `python3 -m app.auth.bootstrap`)
- **Next.js Citizen Web / Gov Web:** `http://127.0.0.1:3000` / `http://127.0.0.1:3001`

## Telegram

Citizens can report problems through a free Telegram bot. Follow [the setup guide](docs/TELEGRAM_SETUP.md). The current state of the whole system is in the [TG-01 audit](docs/TG-01_AUDIT.md).

## Quality Gates

```bash
make test       # Backend pytest suite
make lint       # Ruff (Python), ESLint (TS/TSX), node --check (legacy JS)
make typecheck  # Mypy (Python) + TypeScript strict checks across workspaces
make build      # Next.js production builds for citizen-web and gov-web
make check      # Validate environment config & AI worker health
```
