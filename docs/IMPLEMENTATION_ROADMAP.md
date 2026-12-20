# Implementation Roadmap — CivicPulse Bengaluru (Consolidated 27 Tasks)

> **Version:** 4.0 (TG-01, 2026-12-14: Telegram replaces WhatsApp)  
> **Completed:** Tasks 01–07, TG-01, TG-02, TG-03 and TG-03B (Telegram conversation) and TG-04 (Telegram registration). TG-02B (Telegram infrastructure) is built, with two real-world checks open | **Next:** TG-05 (multimodal intelligence)

---

## Next steps from the TG-01 audit

```mermaid
flowchart LR
    T1[TG-01 Audit<br/>done] --> T2[TG-02 Security fixes<br/>done] --> T3[TG-03 Complaint rules<br/>done] --> T3B[TG-03B Telegram conversation<br/>done]
    T3B --> T4[TG-04 Telegram registration<br/>done] --> T5[TG-05 Multimodal intelligence]
    T5 --> T4B[TG-04B Web and Telegram parity] --> T5B[TG-05B Admin Portal]
    T5B --> T6[TG-06 Assignment and deadlines] --> T7[TG-07 Privacy] --> T8[TG-08 Production]
```

Scope, evidence and finish conditions are in the [audit](TG-01_AUDIT.md#8-implementation-plan). The steps group tasks that already exist below. They do not replace them.

---

## Original phases (Tasks 01–27)

| Phase | Tasks | Strategic Focus | Milestone Gate |
| :--- | :--- | :--- | :--- |
| **Phase 1: Audit, Blueprint, Monorepo, PostgreSQL & OIDC Identity** *(Complete)* | **Tasks 01–05 `[x]`** | Repo audit (`AUDIT_REPORT.md`), specs/ADRs (`ADR-001`–`011`), monorepo + Docker/CI + `run.py`, PostgreSQL 16+PostGIS+pgvector (`0001`–`0004`, `NOBYPASSRLS` RLS, zero-loss migration, backup/restore), OIDC RS256 JWKS/PKCE + Keycloak realm + Admin TOTP MFA + Approved Onboarding + `HttpOnly`/CSRF/Refresh-Reuse Sessions + 8-Role RBAC + Recovery + Lockout + Zero Prod Demo Creds | All 21 backend/security/live-PG tests, `ruff`, `mypy` (58 files), TypeScript, `next build`, Docker Compose, and Playwright cookie/CSRF/MFA E2E passing |
| **Phase 2: Realigned Scope, GBA Jurisdictions, Workflow & Privacy** | **Tasks 06–10** | Archive `apps/mobile` (`ADR-012`), verified GBA + 5-Corporation + 369-Ward + Agency registry, spatial PiP resolver & OSM/Nominatim cache (`$0`), municipal vs parastatal Open311 `dry_run` routing, 10-state FSM + SLA escalation sweeper, DPDP Act 2023 + `/audit/verify` + Pillow EXIF removal | Jurisdictions, geo bounds, FSM, SLA escalation, DPDP erasure, audit tamper check & Pillow 415/EXIF verified |
| **Phase 3: Messaging Channel** | **Tasks 11–15** | Telegram bot with EN/KN intake, tracking, proof and reopening (built, `ADR-014`), citizen account linking, rating, live Keycloak `OIDC_MODE=external` federation verification | End-to-end bilingual citizen grievance intake, proof dispatch & closure confirmation in Telegram + Keycloak external OIDC verified |
| **Phase 4: Hardware-Calibrated Local AI Engine (Apple M4)** | **Tasks 16–19** | Bilingual `en`/`kn`/Kanglish calibrated `scikit-learn` classifier (`>= 0.80` F1, `< 25 ms`), negation-aware priority + `pgvector` duplicates, local Ollama (`gemma3:4b`/`llama3.2:1b`/`nomic-embed-text`) advisory extractor/summarizer, local `openai-whisper` + `ffmpeg` voice transcription (`$0`) | Verified offline AI accuracy, zero external API calls, graceful fallback if Ollama unavailable |
| **Phase 5: Citizen Web Alt, Command Centre & Field Worker PWA** | **Tasks 20–25** | Design system tokens & 100%-key-parity EN/KN i18n, accessible Citizen Web alternative (`apps/citizen-web` / `frontend/`), Government Operations Queue + GBA 5-Corp Analytics Command Centre + Auditor Verification Console (`apps/gov-web`), responsive offline-capable **Field Worker PWA** (`Service Worker` + `IndexedDB`) replacing native apps | `0` XSS/console/a11y errors, WCAG 2.1 AA across all portals, offline Field PWA proof sync working |
| **Phase 6: Full E2E Security Suite & Self-Hosted Deployment** | **Tasks 26–27** | Exhaustive cross-channel security/Telegram/PWA/Playwright E2E suite, final self-hosted Docker Compose stack, operations & procurement evaluation runbooks, complete verification sign-off across all 27 tasks | `100%` automated tests, static checks, builds, and Walkthroughs green with zero fabricated claims |

---

## Execution Rules
- Tasks execute strictly **one at a time** in the order above.
- Every task produces: **Plan**, **Acceptance Criteria**, **Clean Implementation**, **Terminal Verification**, **Browser Verification** (where applicable), and a **Walkthrough Artifact** alongside updated `docs/TASKS.md`, `docs/PROGRESS.md`, and `docs/TEST_REPORT.md`.
- Strictly **₹0 additional budget**: never invoke billable cloud APIs, paid maps, paid LLMs, or app-store deployments.
