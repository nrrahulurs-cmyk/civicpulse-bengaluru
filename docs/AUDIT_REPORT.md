# Task 01 — Exhaustive Repository Audit Report

**Platform:** Smart Public Grievance Management System → **CivicPulse Bengaluru**  
**Audit Date:** 2026-12-10  
**Scope:** Complete inspection of all frontend, backend, database, AI/ML, configuration, and test files; live execution of servers (`127.0.0.1:8001` & `127.0.0.1:5500`); API contract verification; end-to-end workflow reproduction; accessibility & security baseline checks.  
**Rule Adherence:** Zero major rewrites performed during Task 01. All findings below are supported by direct file inspection and executed test/Playwright output.

---

## 1. Reverse-Engineered Application Architecture & Current Workflows

### 1.1 Repository Layout & Origin
The upstream GitHub repository (`Sanjanagp14/smart-grievance-public-management-system`) originally contained flattened frontend/backend files with missing FastAPI source (`main.py` present only as `main.cpython-313.pyc`, `routers/*` absent). During local bootstrap prior to Task 01, files were organized into `frontend/` and `backend/`, and minimal functional FastAPI routers + SQLite adapter were reconstructed to restore execution parity with all frontend `fetch()` contracts.

### 1.2 Verified API Contract Map (Current State)

| Method & Endpoint | Request Payload / Params | Current Auth | Response Shape | Consumer |
| :--- | :--- | :--- | :--- | :--- |
| `GET /` | None | None | `{"message": "..."}` | Health check |
| `POST /auth/register` | `{name, email, phone, password}` | None | `201 {message, citizen_id, name, email}` | `app.js:193` |
| `POST /auth/login` | `{email, password}` | None | `{citizen_id, name, email, phone, access_token, token_type}` | `app.js:434` |
| `POST /auth/officer-login` | `{email, password}` | None | `{officer_id, name, email, department_id, department_name, is_admin, access_token, token_type}` | `officer-login.html:118` |
| `POST /ai/classify` | `{complaint_text}` | None | `{predicted_category, category_name, confidence, confidence_percentage, needs_review, classification_method, model_version}` | `app.js:680, 780` |
| `POST /grievances/submit` | Multipart FormData (`citizen_id, title, category, location, description, image?`) | None (trusts `citizen_id`) | `201 {message, grievance_id, priority, priority_reason, category, ai_category, status, image_path}` | `app.js:837` |
| `GET /grievances/my/{citizen_id}` | Path `citizen_id` | **None (IDOR)** | `{grievances: [...]}` | `app.js:979, 1681` |
| `GET /grievances/stats/{citizen_id}` | Path `citizen_id` | **None (IDOR)** | `{total_grievances, pending, resolved, notifications}` | `app.js:1449` |
| `GET /grievances/track/{grievance_id}` | Path `grievance_id` | **None (IDOR)** | Flat grievance object (`grievance_id, citizen_id, ...`) | `app.js:2191` |
| `GET /grievances/notifications/{citizen_id}` | Path `citizen_id` | **None (IDOR)** | `{notifications: [...]}` | `app.js:2688, 3296` |
| `PUT /grievances/notifications/read/{notification_id}` | Path `notification_id` | **None (IDOR)** | `{message, notification_id}` | `app.js:3052` |
| `GET /grievances/officer/my-grievances` | Bearer JWT/HMAC | Officer Bearer | `{department_id, department_name, statistics, grievances}` | `officer-dashboard.js:219` |
| `GET /grievances/officer/grievances/{grievance_id}` | Bearer JWT/HMAC | Officer Bearer | `{grievance: {...}}` | `officer-dashboard.js:291` |
| `PUT /grievances/officer/grievances/{grievance_id}/status` | `{status}` + Bearer | Officer Bearer | `{message, grievance_id, status}` | `officer-dashboard.js:472` |
| `GET /uploads/{path}` | Static file mount | None | Raw image bytes | `app.js:16` |

---

## 2. File-by-File Findings: Security, Architecture, Bugs & Technical Debt

### 2.1 Critical & High Security Risks
1. **Unauthenticated Citizen Routes / Broken Object Level Authorization (IDOR) — CRITICAL**
   - **Evidence:** `backend/routers/grievances.py` routes `/grievances/my/{citizen_id}`, `/grievances/stats/{citizen_id}`, `/grievances/track/{grievance_id}`, `/grievances/notifications/{citizen_id}`, `/grievances/notifications/read/{notification_id}`, and `POST /grievances/submit` accept arbitrary `citizen_id` / `grievance_id` with zero auth dependency. Verified via `TestClient`: all 4 `GET` routes returned HTTP `200` with zero `Authorization` header. `app.js:2249-2255` performs ownership checking solely in browser JavaScript.
2. **Stored DOM XSS in Citizen Portal — HIGH**
   - **Evidence:** `frontend/js/app.js` interpolates database-backed fields directly into `innerHTML` without HTML escaping at lines `848` (submit message), `1117` (`my-grievances` cards), `1829` (`dashboard` recent cards), `2828` (`notifications` cards), and `32`/`36` (`grievanceImageHTML`). Only `officer-dashboard.js:33-40` defines `escapeHTML()`.
3. **Session Token Exposure in `localStorage` — HIGH**
   - **Evidence:** `app.js` reads/writes `citizen` JSON (including `access_token`) in `localStorage` at 10 call sites (`476, 564, 624, 765, 939, 1403, 1633, 2101, 2646, 3260`); `officer-dashboard.js` at 6 call sites (`46, 57, 65, 233, 305, 492`); inline scripts in `dashboard.html:649`, `officer-login.html:141`, and `officer-dashboard.html:362`.
4. **Unstripped Photo EXIF Metadata & Suffix-Only Upload Check — HIGH**
   - **Evidence:** `backend/routers/grievances.py:30-50` (`_save_uploaded_image`) checks only `Path(original_name).suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}`. It does not inspect magic bytes/image decoding via Pillow or strip smartphone EXIF GPS/camera metadata before exposing photos at `/uploads/`.
5. **Weak Password Policy, Missing Brute-Force Defense & Stateless Tokens — MEDIUM**
   - **Evidence:** `backend/routers/auth.py:42` allows 4-character passwords (`len(password) < 4`); zero rate limiting or lockout on `/auth/login` and `/auth/officer-login`; `backend/routers/security.py:67-95` issues stateless 24-hour HMAC tokens without server-side revocation (`jti`/session table).
6. **Hardcoded Demo Credentials & Auto-Seeding — MEDIUM**
   - **Evidence:** `backend/database/database.py:29-41` hardcodes `"Officer@123"` and `"Citizen@123"` in `SEED_OFFICERS` / `SEED_CITIZENS` and seeds unconditionally during `main.py` lifespan without an environment guard.
7. **Permissive Wildcard CORS & Unpinned External CDN / Third-Party Geocoding — MEDIUM**
   - **Evidence:** `backend/main.py:22-28` sets `allow_origins=["*"]` with `allow_credentials=True`; `submit-grievance.html:363-365` loads `https://cdn.jsdelivr.net/npm/exifr/dist/lite.umd.js` without SRI (`integrity`); `app.js:3852, 4564` and `submit-grievance.html:648` call `nominatim.openstreetmap.org` directly from citizen browsers.

### 2.2 Broken Features, Console Errors & UX Defects (Observed Live)
1. **Unconditional JS Console Error on 7 of 8 Citizen/Officer Pages — BUG**
   - **Evidence:** `frontend/js/app.js:741-745` executes `[titleInput, descriptionInput].forEach(...)` unconditionally on every page. Playwright verified `"AI input field was not found."` logged **twice** in browser console on `login.html`, `register.html`, `dashboard.html`, `my-grievances.html`, `track-grievance.html`, `notifications.html`, and `officer-dashboard.html` (plus `404` on `/favicon.ico`).
2. **Dead `"Contact Support"` Button — BROKEN FEATURE**
   - **Evidence:** `frontend/pages/dashboard.html:594-599` renders `<button class="info-banner-button" type="button">Contact Support</button>`. No JS listener binds to it; Playwright click kept URL at `dashboard.html` with zero feedback.
3. **Broken Quick-Action Navigation to `track-grievance.html` — BROKEN FLOW**
   - **Evidence:** `dashboard.html:387` links `"Track Status"` directly to `track-grievance.html` (without `?id=`). `app.js:2155-2179` immediately displays `"No grievance ID was provided."` with no search input or grievance selector.
4. **Triple-Duplicated EXIF/Nominatim Logic & Escaped URL Typo — TECH DEBT**
   - **Evidence:** `app.js` (4,971 lines total, **3,200 blank lines**) defines `grievanceImage.addEventListener("change")` twice (`3434`, `4092`), `convertCoordinatesToAddress` twice (`3834`, `4514` with `https\://` escaped colons), and `removeImageButton` click listener twice (`4026`, `4734`), while `submit-grievance.html:470-790` defines a third copy inline!
5. **Redundant Double `/ai/classify` Call & Ignored `needs_review` Flag — INEFFICIENCY**
   - **Evidence:** Typing triggers debounced `POST /ai/classify` (`app.js:680`), storing `detectedCategory`, but submit handler (`app.js:780`) ignores it, calls `/ai/classify` a second time, and never surfaces `needs_review` or `confidence_percentage`.
6. **Status Filter Mismatch & Missing Auth Redirects — BUG**
   - **Evidence:** `track-grievance.html:302` includes status `"Assigned"`, whereas `officer-dashboard.html:304-311` and `officer-dashboard.js:318-323` omit `"Assigned"` from filters and update options. Citizen pages (`dashboard.html`, `my-grievances.html`, `notifications.html`, `submit-grievance.html`) do not redirect unauthenticated visitors to `login.html`.
7. **Orphaned & Inconsistent Styling — TECH DEBT**
   - **Evidence:** `frontend/css/professional.css` (1,179 lines) is completely unused; `officer-login.html` and `officer-dashboard.html` embed inline `<style>` and `<script>` blocks; citizen subpages use 3 different navbar markups (`.professional-navbar`, `.top-nav`, `.dashboard-navbar`).

### 2.3 Accessibility Audit Summary (WCAG 2.1 AA & GIGW 3.0 Gaps)
Observed directly via Playwright DOM audit across all 10 pages:
- **Skip Links:** `0 / 10` pages have a `"Skip to main content"` link.
- **ARIA Attributes:** `0` ARIA labels/live regions across all 9 citizen/auth pages (`officer-dashboard.html` has only 1 `role="status"`).
- **Missing Form Labels / Accessible Names:**
  - `login.html`: `2` `<label>` tags missing `for=` (`inputsWithoutAccessibleName: 2`).
  - `register.html`: `4` `<label>` tags missing `for=` (`inputsWithoutAccessibleName: 4`).
  - `officer-login.html`: `0` `<label>` tags, `0` `<h1>`, `0` `<main>` (`inputsWithoutAccessibleName: 2`).
  - `officer-dashboard.html`: `#grievanceSearch`, `#statusFilter`, `#priorityFilter` lack accessible labels (`inputsWithoutAccessibleName: 3`).
- **Color Contrast:** `style.css` sets `--muted: #64748b` (lines `18, 3283, ...`), which is `4.48:1` on `#ffffff`—marginally below the `4.5:1` WCAG 2.1 AA minimum for normal text.
- **Language Support:** Hardcoded `lang="en"` with zero Kannada (`kn`) translations or toggle.

### 2.4 AI/ML & Data Modeling Weaknesses
- `backend/ai/train_model.py` trains on only **74 synthetic English examples** (`classification_agent.py` reloads `.joblib` on every call; `test_classification.py` yields `21.7%–34.49%` confidence so `needs_review=True` on all 8 samples).
- `backend/ai/priority_agent.py` uses `word in text` substring scanning without negation or word boundaries (`"no live wire"` triggers `"Critical"`).
- No Bengaluru jurisdiction modeling (Greater Bengaluru Authority, 5 City Corporations, 369 wards, BWSSB/BESCOM/BDA/Sakala routing), no Alembic migrations, no SLA timestamps, no audit log table.

---

## 3. Detailed Retain / Refactor / Replace / Remove Matrix

| Component / File | Action | Rationale & Target Task |
| :--- | :--- | :--- |
| `backend/main.py` | **Refactor** | Add `pydantic-settings` config, request ID + JSON logging middleware, security headers, `/healthz`, `/readyz`, tightened CORS (Task 02). |
| `backend/database/database.py` | **Replace / Migrate** | Replace ad-hoc `sqlite3` DDL & hardcoded always-on seeding with SQLAlchemy 2.0 + Alembic migrations + environment-gated dev seeders (Tasks 03–04). |
| `backend/routers/security.py` | **Replace** | Replace stateless bearer tokens with `user_sessions` HttpOnly cookie + CSRF + RBAC dependency engine (Tasks 05–06). |
| `backend/routers/auth.py` | **Refactor** | Enforce strong passwords, rate limiting, lockout, DPDP consent capture, unified 8-role staff login (Tasks 05–07). |
| `backend/routers/grievances.py` | **Refactor** | Eliminate IDOR/BOLA, enforce workflow state machine, SLA engine, multi-agency routing, Pillow EXIF stripping, audit logging (Tasks 06, 08, 10–12). |
| `backend/routers/classification.py` | **Refactor** | Return top-K probabilities, feature attributions, `advisory_only: true`, duplicate suggestions, override API (Tasks 16–17). |
| `backend/ai/classification_agent.py` | **Refactor** | Cache singleton pipeline in memory, compute token attributions, support bilingual `en`/`kn` text (Tasks 15–16). |
| `backend/ai/train_model.py` | **Replace / Expand** | Replace 74-row inline array with curated bilingual dataset, stratified evaluation, calibration, and `model_card.json` (Task 15). |
| `backend/ai/priority_agent.py` | **Refactor** | Add regex word boundaries, negation guards, and combine with spatial/text duplicate detection (Task 17). |
| `backend/tests/test_api.py` | **Retain & Expand** | Retain baseline E2E assertions; expand with RBAC/IDOR, CSRF, upload, EXIF, audit chain, and migration tests (Tasks 03–28). |
| `frontend/js/app.js` | **Replace** | Remove 3,200 blank lines, DOM XSS sinks, `localStorage` tokens, and triple-duplicated listeners; split into clean ES modules (`api.js`, `i18n.js`, `citizen.js`, `geo.js`) (Tasks 19–24). |
| `frontend/js/officer-dashboard.js` | **Refactor** | Modularize into multi-role Operations Console supporting Ward/Dept/Supervisor/Field Worker + cookie auth (Task 25). |
| `frontend/css/style.css` | **Refactor** | Split into `tokens.css`, `base.css`, `components.css`, `portals.css`; fix `#64748b` contrast & Kannada line-heights (Task 19). |
| `frontend/css/professional.css` | **Remove** | Completely orphaned (1,179 lines unused); audit for any unique styles and delete cleanly in Task 19. |
| `frontend/pages/*.html` | **Refactor** | Add skip links, ARIA landmarks/labels, `en`/`kn` i18n bindings, fix unlabeled inputs, replace dead Support button, remove inline `<style>`/`<script>` (Tasks 19–26). |
| `run.py` | **Retain & Refactor** | Update to read configured ports/env and run Alembic migration check cleanly (Task 02/30). |
| `.vscode.zip`, `settings.json`, `README.md` (empty) | **Remove / Replace** | Remove `.vscode.zip` and root `settings.json` clutter; write real operational `README.md` (Tasks 02 & 30). |
| `Smart_Grievance_Project_Report.pdf` | **Retain / Archive** | Earlier prototype snapshot; supersede or archive cleanly outside deployment bundle in Task 30. |

---

## 4. Dependency Inventory

### 4.1 Python Runtime Dependencies (`backend/requirements.txt` & Environment)

| Package | Installed / Pinned Version | Usage | Audit Status |
| :--- | :--- | :--- | :--- |
| `fastapi` | `0.115.0` | Core ASGI web framework | Retain |
| `uvicorn` | `0.30.6` | ASGI server | Retain |
| `python-multipart` | `>=0.0.9` | Multipart form & photo uploads | Retain (pin exact version) |
| `python-dotenv` | `1.0.1` | `.env` loading | Replace/wrap via `pydantic-settings` (`2.5.2` installed) |
| `scikit-learn` | `1.7.1` | TF-IDF + LogisticRegression classifier | Retain |
| `joblib` | `1.5.1` | Model persistence | Retain (cache singleton) |
| `bcrypt` | `4.2.0` | Password hashing | Retain |
| `pydantic` / `pydantic-settings` | `2.9.2` / `2.5.2` (installed) | Settings & schema validation | Add to `requirements.txt` (Task 02) |
| `SQLAlchemy` / `alembic` | `2.0.41` / (add `alembic`) | ORM & database migrations | Add in Task 03 |
| `Pillow` | Inspect/add | Magic-byte image validation & EXIF stripping | Add in Task 08 |

### 4.2 Development, QA & External Runtime Dependencies

| Dependency | Version / Source | Usage | Audit Status |
| :--- | :--- | :--- | :--- |
| `pytest` / `ruff` / `mypy` | `9.0.2` / `0.12.5` / `1.19.1` | Tests, lint, static type checking | Retain & enforce in CI (Task 02) |
| `playwright` + Chromium | Installed | Automated E2E & accessibility verification | Retain (Task 29) |
| `node` | `v24.22.2` | JS syntax checking (`node --check`) | Retain |
| `exifr` CDN (`cdn.jsdelivr.net`) | Unpinned `lite.umd.js` | Browser EXIF GPS extraction | Remove unpinned CDN reliance / bundle or SRI-pin + server EXIF strip (Tasks 08, 23) |
| OpenStreetMap Nominatim | External HTTP API | Direct client reverse geocoding | Move behind backend cached/throttled proxy with fallback (Task 09) |

---

## 5. Prioritized Risk Register

| Risk ID | Risk Description | Likelihood | Impact | Severity | Remediation Task |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **R-01** | Unauthenticated citizen IDOR exposes all citizen grievances, locations, and notifications | High | Critical | **Critical** | Tasks 05–06 |
| **R-02** | Stored DOM XSS in `app.js` combined with `localStorage` tokens enables account takeover | Medium | High | **High** | Tasks 05, 24 |
| **R-03** | Uploaded photos preserve raw EXIF GPS/device metadata and lack magic-byte validation | High | High | **High** | Task 08 |
| **R-04** | No Bengaluru 5-Corporation / 369-ward spatial model or verified dataset ingestion | High | High | **High** | Tasks 04, 09–10 |
| **R-05** | Low-confidence 74-row English-only AI model yields `needs_review=True` on all tests with zero Kannada support | High | Medium | **High** | Tasks 15–17 |
| **R-06** | Missing GIGW 3.0 / WCAG 2.1 AA compliance (unlabeled inputs, missing skip links, `#64748b` contrast) blocks gov pilot | High | High | **High** | Tasks 19–21 |
| **R-07** | Hardcoded demo credentials & unconditional startup seeding risk leaking test logins if deployed | Medium | High | **Medium** | Tasks 02, 04 |
| **R-08** | Missing Alembic migrations risks data loss across schema updates | Medium | High | **Medium** | Task 03 |
| **R-09** | Dead UI controls (`Contact Support`, bare `track-grievance.html`) and console errors degrade trust | High | Medium | **Medium** | Tasks 21–24 |

---

## 6. Prioritized Remediation Plan (Tasks 02–30)

1. **Immediate Foundation (Tasks 02–04):** Packaging/config (`pydantic-settings`), structured logs, `/healthz` + `/readyz`, Alembic migrations preserving existing SQLite data, verified GBA 5-corporation + agency dataset registry.
2. **Critical Security Closure (Tasks 05–08):** HttpOnly cookie + CSRF sessions, 8-role RBAC eliminating all IDOR routes, DPDP consent/export/erasure, hash-chained audit logs & Pillow EXIF-stripping upload defense.
3. **Bengaluru Civic Engine (Tasks 09–14):** Server-side ward geo-resolution + cached Nominatim proxy, multi-agency routing, 10-state workflow + field proof, SLA escalation, Open311 `dry_run` adapter, bilingual notifications.
4. **Explainable Bilingual AI (Tasks 15–18):** Curated `en`/`kn`/Kanglish corpus, calibrated cached classifier with attribution & overrides, negation-aware priority + duplicate clustering, real SQL analytics.
5. **GIGW/WCAG Bilingual UI & Hardening (Tasks 19–30):** Consolidated CSS tokens, `en`/`kn` i18n, WCAG 2.1 AA fixes, XSS-safe ES module portals, PWA offline queue, full security + Playwright E2E/a11y suites, containerization & procurement package.
