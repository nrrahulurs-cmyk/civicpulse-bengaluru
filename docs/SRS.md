# Software Requirements Specification (SRS) — CivicPulse Bengaluru

> **Version:** 4.0 (Telegram messaging, TG-01, 2026-12-14). Requirements are targets. Section 2.2 marks what is verified  
> **Standards Alignment:** Telegram Bot API, OIDC 1.0 / PKCE, RFC 6238 TOTP, GIGW 3.0, WCAG 2.1 AA, OWASP ASVS L2, India DPDP Act 2023

---

## 1. Preserved Security & Identity Requirements (Implemented in Tasks 01–05)

- **FR-AUTH-01 (Verified Task 05):** Citizens & staff authenticate via standards-based OIDC (`RS256` JWKS, PKCE `S256`, Keycloak realm `infra/oidc/civicpulse-realm.json` in `external` mode for production), backed by `HttpOnly`/`SameSite=Lax` cookies (`cp_access`, `cp_refresh`), `X-CSRF-Token`, refresh rotation family-reuse revocation, `bcrypt` cost `>= 12`, `>= 10`-char complexity, 5-strike 15-min lockout, sliding-window rate limits, anti-enumeration recovery, and zero production demo credentials.
- **FR-AUTH-02 (Verified Task 05):** Staff onboarding requires administrative approval (`officer_onboarding_requests`), administrators (`gba_admin`, `corp_admin`) require verified TOTP MFA (`amr=["pwd","otp"]`), and `staff_scopes` + PostgreSQL RLS enforce 8-role jurisdiction/ward isolation on every protected resource and upload path.

---

## 2. New & Realigned Functional Requirements (Tasks 06–27)

### 2.1 Workspace Scope & Bengaluru Jurisdictions (`MON`, `JUR`, `GEO`, `INT`)
- **FR-MON-01:** Retire native mobile Expo app (`apps/mobile`) cleanly; replace with Citizen Web (`citizen-web` / `frontend/`), Government Command Centre (`gov-web`), and responsive offline-capable **Field Worker PWA** (`field-pwa`).
- **FR-JUR-01:** Serve verified GBA apex + 5 City Corporations (`WEST`=112, `NORTH`=72, `SOUTH`=72, `CENTRAL`=63, `EAST`=50 = `369` wards) and Bengaluru agencies (`GBA_CORP`, `BWSSB`, `BESCOM`, `BDA`, `BTP`, `KSPCB`, `Sakala`) via `GET /api/v1/jurisdictions/*` with SHA-256 `manifest.json` verification.
- **FR-GEO-01:** Resolve `(latitude, longitude)` within Greater Bengaluru bounds (`12.73°N–13.18°N`, `77.37°E–77.88°E`) via local polygons (`spatial.py` / PostGIS) and backend-cached OSM Nominatim proxy (`<= 1 req/s`, coordinate fallback).
- **FR-INT-01:** Enqueue parastatal/Open311 referrals in `interop_outbox` with explicit `INTEROP_MODE=dry_run` until authorized agency APIs exist.

### 2.2 Telegram Channel (`TG`)

| ID | Requirement | State |
| :--- | :--- | :--- |
| **FR-TG-01** | Receive messages by long polling or by webhook, never both, with the token from `TELEGRAM_BOT_TOKEN`. An empty token turns the channel off. | Polling: verified, real bot. Webhook: verified by test |
| **FR-TG-02** | Save each update before acknowledging it, and process it once, even after a crash or a repeated delivery. | Verified by test and real bot |
| **FR-TG-03** | Create complaints only through the shared grievance service, in the same tables as the web portal. | Verified by test and real bot |
| **FR-TG-04** | Accept only private chats, and process nothing before the bilingual privacy notice is accepted. | Verified by test and real bot |
| **FR-TG-05** | Register a complaint only with details, a location inside exactly one ward, and confirmation of the latest summary. | Verified by test and real bot |
| **FR-TG-06** | Accept photo, video, voice, document and location evidence. Validate content and remove photo location data. | Verified by test. Real bot: photo, audio file, coordinates |
| **FR-TG-07** | Add new evidence to the citizen's matching open complaint instead of creating a duplicate. | Verified by test |
| **FR-TG-08** | Answer tracking questions only for the citizen's own complaints. | Verified by test |
| **FR-TG-09** | Send status updates only to citizens who opted in. STOP turns them off. | Verified by test |
| **FR-TG-10** | Deliver officer replies once and in order. Never repeat a send whose result is unknown. | Verified by test and real bot |
| **FR-TG-11** | Store the Telegram user ID encrypted with a keyed hash for lookup. Never show it to officers. | Verified by test |
| **FR-TG-12** | Support English and Kannada in every reply. | Verified by test. Spoken Kannada on the real bot is open |
| **FR-TG-13** | Keep retired WhatsApp records readable, with replies refused. | Verified by test |
| **FR-TG-14** | Limit reopening to resolved complaints, 7 days and 2 times, on every channel. | Verified by test and browser (`TG-03`) |
| **FR-TG-15** | Understand plain Kannada and English for reporting, tracking, help, cancel, back and language, besides the 9 commands. | Verified by test and real bot (`TG-03B`) |
| **FR-TG-16** | Answer in the citizen's language until they choose one, then keep their choice. Show Kannada first to new users. | Verified by test and real bot |
| **FR-TG-17** | Let the citizen edit details, location and type before submitting, go back, cancel or start over, and keep a report through side questions. | Verified by test. Real bot: edit details, back, cancel, start over |
| **FR-TG-18** | Pass a citizen's message to the staff of their complaint, mark it on the dashboard, and deliver the officer's answer with a way to reply. | Verified by test and real bot |
| **FR-TG-20** | File one complaint per confirmed summary, however often it is confirmed or delivered, and never announce it before it is saved. | Verified by test, PostgreSQL with 12 users, and real bot (`TG-04`) |
| **FR-TG-21** | Show the office and a suggested priority before confirmation, and mark unsure AI types for staff. | Verified by test and real bot |
| **FR-TG-22** | Let a citizen add photos, videos or voice notes to their own open complaint. | Verified by test. Real bot: the button and refusal of text; a real photo is open |
| **FR-TG-23** | Keep unfinished reports encrypted, and accept a private chat only when it is the sender's own. | Verified by test and live database |
| **FR-TG-19** | Give 112 and the fitting helpline before anything else when a message describes danger. Give only numbers with a recorded official source. | Verified by test and real bot |
| **FR-TG-15** | Ask for a 1 to 5 rating after a resolution. | Not built (Task 13) |

### 2.3 Hardware-Calibrated Local AI Engine (`AI`)
- **FR-AI-01 (Fast Classifier):** Cached singleton `scikit-learn` TF-IDF (`en`/`kn`/Kanglish) runs `< 25 ms` p95 with `>= 0.80` macro-F1, token attributions, confidence `< 0.60` review flag (as implemented), `model_card.json` SHA-256 check, and `ai_overrides` audit persistence.
- **FR-AI-02 (Negation & Duplicates):** Word-boundary regexes + EN/KN negation window avoid false Critical alerts (`"no live wire"`); local TF-IDF / `nomic-embed-text` (`Ollama`) + `pgvector` surfaces nearby open duplicate candidates.
- **FR-AI-03 (Local Ollama Async Advisory):** Background `workers/ai_worker.py` integrates with local Ollama (`gemma3:4b` primary, `llama3.2:1b` fallback) on Apple M4 (`16 GiB` RAM) strictly for advisory intake structuring, officer timeline summarization, and image description (`advisory_only: true`, schema-validated, non-blocking when Ollama is offline).
- **FR-AI-04 (Local Voice Transcription):** `workers/ai_worker.py` and the message worker transcribe Telegram voice notes locally via `whisper.cpp` + `ffmpeg` into editable review transcripts (`₹0` paid STT APIs).

### 2.4 Grievance Ops, Compliance & Frontend/PWA (`GRV`, `PRIV`, `PWA`)
- **FR-GRV-01..04:** Canonical 10-state FSM, SLA pause/resume + escalation sweeper, Pillow image `verify()` + full EXIF/GPS stripping (`415` on polyglots), `audit_events` cryptographic chain verifier (`/api/v1/audit/verify`), and DPDP export/erasure (`/api/v1/privacy/*`).
- **FR-PWA-01 (Field Worker PWA):** Responsive (`375px`) offline-capable PWA with Web App Manifest, Service Worker app-shell cache, IndexedDB offline inspection/proof draft queue, and background sync upon reconnect (replacing native mobile apps).

---

## 3. Non-Functional & Hardware/Budget Guardrails

| Requirement ID | Target | Verification |
| :--- | :--- | :--- |
| **NFR-BUDGET-01** | `₹0` additional external API, SaaS, cloud DB, PaaS, or app-store cost; zero paid keys in `.env.example` or `Settings` | Config/dependency audit (`requirements.txt`, `package.json`) |
| **NFR-HW-M4-01** | Peak local AI footprint fits comfortably within Apple M4 **16 GiB RAM** and existing disk budget (reuse cached `gemma3:4b`, `llama3.2:1b`, `nomic-embed-text`, avoid multi-model simultaneous residency > 8 GiB / multi-GB downloads while disk < 5 GiB free) | Ollama config + worker memory check |
| **NFR-SEC-03** | No public messaging endpoint; the bot token is never logged or stored outside environment settings; zero public upload leaks | Security integration suite (`pytest`) |
| **NFR-A11Y-02** | GIGW 3.0 & WCAG 2.1 AA across Citizen Web, Command Centre, and Field Worker PWA (`100%` EN/KN key parity, `0` console/XSS errors) | Playwright E2E + accessibility audit |
