# Master Task Registry & Measurable Acceptance Criteria (27 Consolidated Tasks)

Legend: `[x]` Done | `[~]` In Progress | `[ ]` Pending

> **Channel change (TG-01, `ADR-014`):** Telegram replaced WhatsApp. Where a pending task below says WhatsApp, read Telegram. The simulator and Meta parts of Tasks 07, 12 and 26 no longer apply. Completed entries keep their original wording as a record.
> **Per-Task Gate:** Every task requires a Plan, Acceptance Criteria, Implementation, Terminal Verification, Browser Verification (where applicable), and a Walkthrough Artifact.

---

### TG-01 — Architecture and Telegram integration audit

- **[x]** Audit, decision matrix, WhatsApp and Meta removal, shared-logic test, regression baseline and updated documents.
- [Audit and plan](TG-01_AUDIT.md) · [Decision](adr/ADR-014-telegram-replaces-whatsapp.md) · [Verification](TEST_REPORT.md#tg-01-audit-and-whatsapp-removal-2026-12-14)

### Next steps from the audit

- **[x] TG-02** Security fixes ([verification](TEST_REPORT.md#tg-02-security-fixes-2026-12-14))
- **[~] TG-02B** Production Telegram infrastructure ([decision](adr/ADR-015-telegram-infrastructure.md), [verification](TEST_REPORT.md#tg-02b-telegram-infrastructure-2026-12-14)). Open: a message from a second Telegram account, and webhook mode on a public HTTPS host
- **[x] TG-03** Complaint rules, first part of Task 10 ([verification](TEST_REPORT.md#tg-03-complaint-rules-2026-12-14)). Automatic escalation is in TG-06
- **[x] TG-03B** Telegram conversation in Kannada and English: plain-language reporting, 9 commands, keyboards, edits, staff help, sourced helplines ([decision](adr/ADR-016-telegram-conversation.md), [verification](TEST_REPORT.md#tg-03b-telegram-conversation-2026-12-15)). Open: photos, voice and phone location pins on the real bot, and a Kannada speaker's review
- **[x] TG-04** Telegram registration engine: one complaint per confirmation even when pressed twice or delivered twice, nothing announced before it is saved, encrypted drafts, more evidence after filing, suggested priority, AI type marked for staff review, 12 users at once on PostgreSQL ([verification](TEST_REPORT.md#tg-04-telegram-registration-engine-2026-12-15)). Open: a photo added from a real phone, and a second real account
- **[~] TG-05** Multimodal Telegram intake, local recommendations, evidence security and incident grouping. The [test report](TEST_REPORT.md#tg-05-model-quality-follow-up) includes the Kannada IndicConformer pilot and public Bengaluru photo checks. A fresh handset walkthrough, production ClamAV, native-speaker review and [live free-tier verification](TEST_REPORT.md#tg-05-free-tier-ai-and-local-fallback) remain open.
- **[ ] TG-04B** Web and Telegram parity (Tasks 08, 21). Was TG-04 before 2026-12-15
- **[ ] TG-05B** Admin Portal screens (Task 23, part of 24). Was TG-05 before 2026-12-15
- **[~] TG-06** Bengaluru GIS, authorized assignment, SLA selection and transfers. [Routing walkthrough and provenance](BENGALURU_ROUTING.md). Live handset and municipal account acceptance remain open. Automatic escalation remains in Task 10.
- **[x] TG-07** Telegram integration in the existing Admin and Municipal grievance views. [Walkthrough and verification](TEST_REPORT.md#tg-07-telegram-in-the-existing-staff-portals). Verified in live Google Chrome via Antigravity browser agent across both Admin and scoped Municipal views, evidence viewer, routing, and cross-jurisdiction isolation (`126` backend tests + `143` subtests passing with PostgreSQL concurrency enabled).
- **[x] Task 11** DPDP Act 2023 Privacy Notice, Consent, Self-Service Export & Password-Confirmed Erasure (`backend/routers/privacy.py`, `tests/test_dpdp_privacy.py`): `/api/v1/privacy/{notice,consent,export,erase}` wired with RLS scoping, Telegram session/draft scrubbing, session revocation, audit-chain preservation, and verified alongside `GET /api/v1/audit/verify` & Pillow EXIF stripping (`150 passed, 143 subtests passed`, `ruff`/`mypy` `85` files clean).
- **[x] TG-08** Complete Telegram Grievance Lifecycle: connected municipal workflows, work orders, appeals & citizen escalation, explicit 1–5 satisfaction ratings (non-response never treated as satisfied), periodic SLA delay/escalation sweeps, granular notification preferences, outbox deduplication & free-tier pacing, graceful unreachable-chat handling (`403`/`400`), and anti-paid-broadcast/Stars guards. Verified via offline regression (`131` tests, `143` subtests, `TG04_LIVE=1`) and live end-to-end Telegram (`@CivicHelpBengaluruBot`, `CP-BLR-2026-00252`) + Chrome Admin/Municipal portal walkthrough ([verification](TEST_REPORT.md#tg-08-complete-telegram-grievance-lifecycle-2026-12-16)).
- **[x] TG-09** Government-Grade Production Deployment and Security: enforced `FREE_ONLY=true` hard mode (blocking external/cloud LLMs, paid Telegram broadcasts, and Telegram Stars), production Docker Compose overlay (`docker-compose.prod.yml`) with dedicated supervised `telegram-worker` (`backend/workers/telegram_worker_main.py`), OS supervisor templates (`infra/systemd/*`, `infra/launchd/*`) independent of Antigravity, deployment/rollback/secret-rotation/backup-restore scripts (`infra/scripts/*`), W3C `traceparent` tracing & sanitized error alerting (`app/core/monitoring.py`, `GET /api/v1/admin/monitoring/summary`), enhanced `/healthz` & `/readyz`, sensitive PII/financial redaction + bilingual privacy warning, prompt-injection sanitization + `<citizen_report>` XML fencing, webhook IP + per-sender Telegram flood rate limiting, and Indian regulatory/hosting review ([deployment guide](PRODUCTION_DEPLOYMENT.md), [security spec](SECURITY.md), [verification](TEST_REPORT.md#tg-09-government-grade-production-deployment-and-security-2026-12-16)). Verified with `141` tests + `143` subtests (`TG04_LIVE=1`), live PostgreSQL backup/restore parity drill, and `docker compose -f docker-compose.yml -f docker-compose.prod.yml config -q`. (Internal engineering tests are not official government certification; no paid services or public deployment executed without approval.)
- **[~] TG-10** CivicHelp Public Production Launch & Final Quality Audit — **Verdict: `PARTIAL PASS`** ([Full Audit Report](TG10_FINAL_QUALITY_AUDIT.md), [Citizen Manual](CITIZEN_USER_MANUAL.md), [Officer Training](OFFICER_TRAINING_MANUAL.md), [Pilot Proposal](GOVERNMENT_PILOT_PROPOSAL.md), [QR Code](assets/civichelp_telegram_qr.png)). Verified live end-to-end workflow (`CP-BLR-2026-00262`, `#262`) on `@CivicHelpBengaluruBot` + existing Admin/Municipal Portals, all `14` alternative/failure scenarios (`149` tests + `143` subtests, `TG04_LIVE=1`), HTTP latency (`p50=1.38ms`, `p95=3.26ms`), OpenCV-verified QR (`https://t.me/CivicHelpBengaluruBot`), and remediated Chrome WCAG accessibility (`B3`) + retired `app/whatsapp/` lint residue (`B5`: full `ruff check .` & `mypy` `84` files `0` errors; `0` unlabeled controls, `0` app console errors, `Escape` modal close verified). Only external/governance blockers `B1`, `B2`, `B4` (public HTTPS host, 2nd independent handset/account check, external OIDC/DPDP/STQC/CERT-In/GBA approvals) remain open.

[Scope and finish conditions](TG-01_AUDIT.md#8-implementation-plan)

### CH-01 and CH-02 — Production WhatsApp integration

- **Retired by TG-01.** Never went live. No Meta message was sent or received.

### CH-03 — Telegram channel (`ADR-013`)

- **[~]** Text, photo and location intake, confirmation, tracking, officer replies and status updates work against a fake Bot API. The real bot `@CivicHelpBengaluruBot` registered a text complaint with pasted coordinates on 2026-12-14. It appeared on the officer dashboard, and an officer reply and status update reached the real chat. A photo and an audio file with an automatic transcript also reached the dashboard (`CP-BLR-2026-00129`). Still open: a recorded voice note and a location pin from a phone.
- [Setup](TELEGRAM_SETUP.md) · [Verification](TEST_REPORT.md#ch-03-telegram-channel-2026-12-14)

### Phase 1 — Completed Foundation (Tasks 01–05 `[x]`)

- **[x] Task 01 — Exhaustive Repository Audit & Regression Baseline**
  - **Acceptance Criteria:** `docs/AUDIT_REPORT.md` complete; `pytest`, `ruff`, `mypy`, JS syntax, and Playwright baseline recorded.
- **[x] Task 02 — Comprehensive Architecture, Product Specs, Threat Model & ADRs (`ADR-001`–`008`)**
  - **Acceptance Criteria:** Zero contradictions across roles, states, category codes, and contracts.
- **[x] Task 03 — Monorepo Workspace, Modular FastAPI Core, Packaging, Docker, CI & `run.py` (`ADR-009`)**
  - **Acceptance Criteria:** `run.py --check`, `pytest`, `ruff`, `mypy`, `ai_worker health`, `tsc`, `eslint`, `prettier`, and `next build` passing.
- **[x] Task 04 — PostgreSQL 16 + PostGIS + pgvector Schema, Alembic `0001`–`0003`, RLS, Retention & Backup (`ADR-010`)**
  - **Acceptance Criteria:** Live PostgreSQL PostGIS/pgvector queries, `NOBYPASSRLS` isolation, zero-loss `grievance.db` migration, live `backup_pg.sh`/`restore_pg.sh`, and `/readyz` PostgreSQL runtime verified.
- **[x] Task 05 — Standards-Based OIDC Identity, Admin TOTP MFA, Officer Onboarding, Sessions, RBAC, Recovery & Zero Demo Credentials (`ADR-011`)**
  - **Acceptance Criteria:** Alembic `0004` on SQLite & PostgreSQL; `pytest` (`21/21` incl. OIDC Discovery/JWKS/PKCE/external-RP, TOTP MFA, `HttpOnly`/CSRF/refresh-reuse/lockout/recovery, approved onboarding, privilege-escalation, cross-citizen/ward/corp isolation, zero prod demo creds), `ruff`, `mypy` (`58` files), TS typecheck, Docker Compose, and Playwright E2E passing.

---

### Phase 2 — Local WhatsApp Simulator, Spatial Resolver, Workflow & Privacy (Tasks 07–11)

- **[x] Task 07 — Complete Local WhatsApp Simulator, Internal Messaging Adapter, Webhook Gateway & Conversation-Grievance Bridge**
  - **Plan & Scope:** Build provider-agnostic `MessagingAdapter` (`SimulatorMessagingAdapter` default `₹0` offline + `CloudApiMessagingAdapter` interface), Alembic `0005` (`whatsapp_sessions`, `whatsapp_messages`, `whatsapp_webhook_events`), `GET/POST /api/v1/webhooks/whatsapp` with constant-time `X-Hub-Signature-256` HMAC validation and `wa_message_id` idempotency, extracted shared `GrievanceService`, bilingual (`en`/`kn`) WhatsApp intake/track/reopen conversation engine (supporting `text`, `interactive` buttons & lists, `image`, `audio` voice notes, `document`, `location` mapped to Task 06 wards, and officer status pushes), chaos/reliability controls (duplicate replays, webhook retry `502->200->dup` bursts, delayed delivery progression, provider failures, interrupted conversations), and 3-pane browser WhatsApp Simulator UI (`/pages/whatsapp-simulator.html` & `/simulator/whatsapp`, disabled `404` and blocked at startup when `APP_ENV=production`).
  - **Acceptance Criteria:** Verified passing (`28/28` pytest incl. `test_whatsapp_simulator.py`, `ruff`, `mypy` `73` files, JS/TS/lint/build/format/docker checks, live PostgreSQL Alembic `0005` + PostGIS ward pin resolution, and headless Chromium Playwright E2E with `0` console/page errors and zero Meta API calls).

- **[ ] Task 08 — Server-Side Spatial Ward Endpoints (`/api/v1/geo/*`), Bengaluru Bounds Guard & Cached OSM/Nominatim Proxy**
  - **Scope:** Expose public rate-limited `POST /api/v1/geo/resolve-point` and `GET /api/v1/geo/reverse` leveraging Task 06/07 spatial resolver (`app/services/grievance_service.py` / `app/geo/spatial.py`), enforce Greater Bengaluru bounding box (`12.73–13.18°N`, `77.37–77.88°E` -> `400 ERR_OUT_OF_BENGALURU_BOUNDS`), and add backend-only cached/throttled Nominatim reverse-geocode proxy (`<= 1 req/s`, coordinate fallback, `₹0` paid map APIs).
  - **Acceptance Criteria:** Out-of-Bengaluru coordinates return `400 ERR_OUT_OF_BENGALURU_BOUNDS`; valid coords resolve ward/corporation via PostGIS/ray-casting; repeated `/api/v1/geo/reverse` calls hit backend cache.

- **[ ] Task 09 — Multi-Agency Auto-Routing & Open311 Interop Outbox (`dry_run`)**
  - **Scope:** Deterministic `(org_id, ward_id, category_code)` routing separating municipal corporation action from BWSSB/BESCOM/BDA parastatal advisories (`1533`/`1916`/`1912`/`1902`), Alembic migration adding `interop_outbox`, and GeoReport v2 endpoints (`/api/v1/interop/open311/*`) operating strictly in explicit `dry_run` mode.
  - **Acceptance Criteria:** All 9 categories route deterministically with helpline guidance; parastatal grievances create `status="dry_run"` `interop_outbox` records with zero fabricated external ticket numbers.

- **[ ] Task 10 — Canonical 10-State Grievance FSM, SLA Matrix & Escalation Sweeper**
  - **Scope:** Implement `GrievanceWorkflowService` + `grievance_status_history` + `grievance_feedback` enforcing all 10 canonical states, officer assignment, citizen 7-day `reopen` (`<= 2`x) & rating (`1–5`), rejection `>= 15`-char remark guard (`supervisor`+), SLA pause/resume clock, and idempotent `Escalated` sweeper.
  - **Acceptance Criteria:** Invalid FSM transitions return `400`; lower roles attempting `Rejected` fail `403`; time-simulated SLA tests prove pause/resume math and zero duplicate escalations on re-run.

- **[x] Task 11 — DPDP Act 2023 Consent/Export/Erasure, SHA-256 Audit Verifier & Pillow Media Hardening**
  - **Scope:** Implemented `/api/v1/privacy/notice` (bilingual EN/KN + DB `retention_policies`), `/api/v1/privacy/consent`, `/api/v1/privacy/export`, and password-confirmed `/api/v1/privacy/erase` (`routers/privacy.py`, scrubbing citizen PII & Telegram drafts/identities while keeping anonymized aggregates & SHA-256 `audit_events`), plus `/api/v1/audit/verify` hash-chain tamper detector and Pillow EXIF/GPS stripping on upload.
  - **Acceptance Criteria:** Verified via `tests/test_dpdp_privacy.py` and full `TG04_LIVE=1 pytest -q` (`150 passed, 143 subtests passed`), live `GET /api/v1/privacy/notice` (`dpdp-bengaluru-v2`), `ruff check .`, and `mypy app routers workers` (`85` files clean).

---

### Phase 3 — Live Meta Test Integration, Closure Proof Bridge & Keycloak Federation (Tasks 12–15)

- **[~] Task 12 — Meta Cloud API Live Test Adapter, Verified Webhook Secret Flow & Citizen Web/OTP Linking**
  - **Scope:** Live `CloudApiMessagingAdapter` Graph API `v22.0` dispatch (`text`, `interactive`, `location`, `hello_world` template), Graph media fetcher + SHA-256 verification, Fernet-encrypted `phone_encrypted` (`Alembic 0006`), `WHATSAPP_APP_SECRET` / fail-closed `cloud_api` env guards, `.env.example` & `docker-compose.yml` pass-throughs, free `cloudflared` tunnel runner (`infra/scripts/start_whatsapp_tunnel.sh`), Meta credential setup guide (removed in TG-01), `verify_whatsapp_cloud_api.py` CLI, and `test_whatsapp_cloud_api.py` (`3/3` mocked `httpx` tests).
  - **Evidence intake increment (2026-12-13):** Signed delivery queues media validation and local transcription, binds confirmation to the reviewed draft, and links confirmed evidence to the new or matching open grievance. The [verification report](TEST_REPORT.md#whatsapp-multimodal-evidence-intake-2026-12-13) covers the simulator, mocked Meta transport, and local Whisper.
  - **Remaining for Full `[x]` Completion:** Verify a handset-initiated status request via the live Cloudflare Tunnel on a Meta-confirmed fee-exempt account using your Meta App test credentials & authorized recipient, plus OTP Citizen Web <-> WhatsApp `citizen_id` linking.

- **[ ] Task 13 — Two-Way WhatsApp Closure Proof Dispatch, Interactive Satisfaction Rating & Automated Reminders**
  - **Tracking increment (2026-12-13):** Committed acknowledgments, authorized bilingual tracking, opted-in status updates, and officer-approved photo and summary sharing implemented under `FREE_ONLY`. The rating and reminder scope remains open.
  - **Scope:** Push scoped field-worker closure proof photo/summary links to resident WhatsApp thread with interactive `Verify Resolved` (`1–5` star list) vs `Reopen` flow, plus SLA reminder alerts.
  - **Acceptance Criteria:** Transitioning to `Pending Verification` / `Resolved` sends interactive rating/verify buttons; resident response updates `grievance_feedback` / `Reopened` cleanly.

- **[ ] Task 14 — WhatsApp Bilingual Intake Refinements, Media EXIF Cleanup & DPDP Consent Prompt**
  - **Scope:** Enforce explicit DPDP EN/KN consent version confirmation on first citizen intake and wire Pillow EXIF/GPS stripping into WhatsApp uploaded photos before persisting to `grievances` `attachments`.
  - **Acceptance Criteria:** Unconsented residents receive bilingual DPDP consent buttons before ticket creation; GPS coordinates are preserved cleanly in `Grievance` while EXIF tags on saved files equal `0`.

- **[ ] Task 15 — Keycloak `OIDC_MODE=external` Federation & Cross-Channel Identity Verification**
  - **Scope:** Verify `infra/oidc/civicpulse-realm.json` against live `docker compose --profile oidc` Keycloak instance (`OIDC_MODE=external`), confirming RS256 JWKS rotation, admin OTP MFA claim (`amr=["pwd","otp"]`), and citizen web/WhatsApp session unification.
  - **Acceptance Criteria:** External OIDC login, token refresh, MFA check, and session revocation pass against real Keycloak or documented reproducible compose verification without hardcoded secrets.

---

### Phase 4 — Hardware-Calibrated Local AI Engine on Apple M4 (`₹0` Paid AI APIs) (Tasks 16–19)

- **[ ] Task 16 — Calibrated Bilingual (`en` / `kn` / Kanglish) Classifier & `ai_overrides` Audit**
  - **Scope:** Expand EN/KN/Kanglish training corpus (`ai/train_model.py`), generate calibrated classifier + SHA-256 `model_card.json` (`>= 0.80` macro-F1), enforce `< 25 ms` cached singleton inference with attribution terms & `confidence < 0.65` review flag, and persist officer overrides in `ai_overrides`.
  - **Acceptance Criteria:** Held-out bilingual evaluation `>= 0.80` macro-F1; repeated `/api/v1/ai/classify` < `25 ms`; overrides persist immutable `ai_overrides` + `audit_events`.

- **[ ] Task 17 — Negation-Aware Priority Scorer & Local `pgvector` Duplicate Clustering**
  - **Scope:** Upgrade priority engine with word-boundary regexes + English/Kannada negation window (`no`, `not`, `without`, `ಇಲ್ಲ`, `ಅಲ್ಲ`), and implement `/api/v1/ai/duplicates` combining local TF-IDF / cached Ollama `nomic-embed-text` (`768`→`384` projected or migrated `pgvector` dimension) + PostGIS proximity (`₹0` external vector DB).
  - **Acceptance Criteria:** `"There is no live wire here"` does not score `Critical`; spatial+semantic duplicate detector flags matching open ward complaints cleanly.

- **[ ] Task 18 — Local Ollama (`gemma3:4b` / `llama3.2:1b`) Async Extractor & Officer Briefing Worker**
  - **Scope:** Integrate `workers/ai_worker.py` with local Apple M4 Ollama (`gemma3:4b` primary multimodal/Kannada-English, `llama3.2:1b` low-memory fallback — reusing already cached models cleanly with `0` paid APIs) for parsing messy citizen WhatsApp descriptions, optional scene captioning, and concise EN/KN officer summaries behind strict JSON schema guards (`advisory_only=true` + automatic fallback when Ollama is offline).
  - **Acceptance Criteria:** Prompt-injection tests fail to break JSON schema or mutate DB state; offline-Ollama fallback degrades cleanly to Task 16 classifier without errors; runs within M4 `16 GiB` RAM budget.

- **[ ] Task 19 — Local WhatsApp Voice-Note Transcription (`openai-whisper` + `ffmpeg`)**
  - **Scope:** Build async audio intake helper in `ai_worker` converting WhatsApp `.ogg`/`.opus` voice notes via `/opt/homebrew/bin/ffmpeg` and local `openai-whisper` (`tiny`/`base`) into reviewable draft complaint text for Kannada/English citizens (`₹0` paid speech APIs, non-blocking fallback if weights uncached offline).
  - **Acceptance Criteria:** Synthetic/sample audio fixture transcodes cleanly with `ffmpeg`, runs local `whisper` inference (or deterministic test harness hook when weight file absent), and links transcribed text cleanly as editable draft.
  - **Observed evidence intake increment (2026-12-13):** Verified human Kannada transcription and a simulated civic voice note classified as Roads through the local quantized Whisper Turbo checkpoint. The backend retains audio and prompts for text when transcription is unavailable.

---

### Phase 5 — Citizen Web Alt, Government Command Centre & Field Worker PWA (Tasks 20–25)

- **[~] Task 20 — CivicPulse Design System, Consolidated CSS & Bilingual (`en` / `kn`) i18n Framework**
  - [x] Admin and Municipal application shells and [browser checks](TEST_REPORT.md#staff-shell-verification-2026-12-16).
  - [x] Bengaluru Admin command centre and [browser checks](TEST_REPORT.md#bengaluru-admin-command-centre).
  - [x] Municipal Portal operations and [browser checks](TEST_REPORT.md#municipal-portal-operations).
  - [x] Grievance workspace and [browser checks](TEST_REPORT.md#grievance-workspace-and-telegram-location).
  - **Scope:** Build `tokens.css`, `base.css`, `components.css`, `portals.css`, remove legacy `professional.css` & inline `<style>` tags, and build `en`/`kn` dictionary parity (`1.75` Kannada line-height, WCAG AA `>= 4.5:1` contrast, `<html lang>` switcher).
  - **Acceptance Criteria:** `100%` EN/KN key parity automated test passes; zero inline `<style>` or horizontal overflow at `375px` & `1280px` in Playwright.
  - The visual foundation is implemented across the existing portals. Full interface dictionary parity remains open. [Playwright verification](TEST_REPORT.md#civicpulse-ai-design-foundation-2026-12-16)

- **[ ] Task 21 — Accessible Citizen Web Alternative (GIGW 3.0 / WCAG 2.1 AA + OSM Ward Map)**
  - **Scope:** Upgrade citizen web (`apps/citizen-web` / accessible portal modules) with skip-links, landmarks, explicit `<label for=>`, Leaflet + OSM open map & ward selector (`₹0` map API), WhatsApp ticket linkage view, DPDP export/erasure UI, and XSS-safe DOM builders (`0` `innerHTML` data sinks).
  - **Acceptance Criteria:** XSS `<img onerror=...>` injection renders as literal escaped text; Playwright accessibility & citizen workflow E2E pass with `0` console/404 errors.

- **[ ] Task 22 — Government Operations Workspace (Ward Officer, Dept Officer & Supervisor)**
  - **Scope:** Build role-adaptive queue workspace in `gov-web` for all 10 FSM states, ward/corporation/SLA filtering, `field_worker` dispatch, AI explanation & override justification modal, before/after proof comparison, and two-way WhatsApp status message dispatch.
  - **Dashboard increment (2026-12-13):** Verified the existing officer queue's automatic WhatsApp intake and scoped simulator replies. Live Meta remains gated by verified fee exemption. [Walkthrough](TEST_REPORT.md#whatsapp-dashboard-walkthrough-2026-12-13)
  - **Acceptance Criteria:** Playwright verifies Ward Officer triage/assign/override and Supervisor escalation/rejection (`>= 15`-char remark) flows cleanly with `0` console errors.

- **[ ] Task 23 — GBA Executive Command Centre, 5-Corporation Analytics & Onboarding/Scope Admin UI**
  - **Scope:** Build `/api/v1/analytics/*` (overview, 5-corp comparison, ward hotspots, SLA breaches, AI override metrics, formula-sanitized CSV/JSON export) strictly scoped by RBAC, plus `gov-web` Command Centre KPIs and UI for reviewing `officer_onboarding_requests`, managing `staff_scopes`, and TOTP MFA status.
  - **Acceptance Criteria:** Analytics totals match raw SQL ground truth; `citizen` & `field_worker` get `403`; CSV prefixes (`=`, `+`, `-`, `@`) sanitized; onboarding & analytics UI pass Playwright.

- **[ ] Task 24 — Statutory Auditor Console & Cryptographic Integrity UI**
  - **Scope:** Build read-only `auditor` / `gba_admin` workspace in `gov-web`: interactive SHA-256 `audit_events` hash-chain verification trigger (`/api/v1/audit/verify`), AI override ledger, retention policy status, and audit export download.
  - **Acceptance Criteria:** Playwright verifies audit chain verification & read-only enforcement (`auditor` sees `0` mutation buttons and gets `403` on any mutating endpoint).

- **[ ] Task 25 — Responsive Offline-Capable Field Worker PWA (Replacing Native Field Apps)**
  - **Scope:** Build `apps/field-pwa` (responsive `375px` mobile-first PWA + Web App Manifest + Service Worker app-shell cache + IndexedDB offline queue) enabling `field_worker`s to view assigned work orders offline, capture inspection notes & GPS/photo proof, strip EXIF on upload, and auto-sync when connectivity restores.
  - **Acceptance Criteria:** Playwright offline emulation queues inspection update + proof attachment into IndexedDB and automatically syncs cleanly (`Pending Verification`) upon reconnect (`0` console errors, `< 250 KB` compressed/minimal asset budget).

---

### Phase 6 — Full Cross-Channel Security Verification & Zero-Budget Deployment (Tasks 26–27)

- **[ ] Task 26 — Unified Cross-Channel Security, WhatsApp, PWA & Accessibility E2E Suite**
  - **Scope:** Consolidated regression harness running negative BOLA/IDOR, privilege-escalation, cross-citizen/ward/corp isolation, WhatsApp HMAC spoofing/idempotency, prompt-injection, EXIF/polyglot, audit tamper, WCAG 2.1 AA Playwright (`375px` & `1280px`), offline Field PWA sync, and WhatsApp Simulator -> Ward Officer -> Field PWA -> WhatsApp Closure E2E flow.
  - **Acceptance Criteria:** `100%` of security, unit, migration, live-PG, and Playwright E2E tests pass with `0` skipped assertions, `0` console/page errors, clean `ruff`, `mypy`, `eslint`, and `tsc`.

- **[ ] Task 27 — Self-Hosted Docker Production Package, Operations Runbooks & Pilot Evaluation Dossier**
  - **Scope:** Finalize non-root self-hosted Docker Compose (`postgres`+PostGIS+pgvector, `api`, `ai-worker`, `citizen-web`, `gov-web`, `field-pwa`, `nginx`, optional `keycloak`), backup/restore verification, `₹0`-budget operations & procurement evaluation runbooks (`README.md`, `docs/DEPLOYMENT_RUNBOOK.md`), and complete final verification sign-off across all 27 tasks.
  - **Acceptance Criteria:** `docker compose config -q`, production guard validation, backup/restore cycle, `run.py --check`, full test suite, builds, and Playwright verification pass after final edits with all 27 tasks `[x]`.
