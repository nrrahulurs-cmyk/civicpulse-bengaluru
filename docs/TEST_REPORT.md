# Verification & Test Report — CivicPulse Bengaluru

## Independent Design Jury & Principal Frontend Audit — Pass 1 → Pass 2 (2026-12-16)

Conducted a two-pass independent audit against [DESIGN.md](DESIGN.md) covering every HTML portal route (`index.html`, `login`, `register`, `officer-login`, `dashboard`, `submit-grievance`, `my-grievances`, `track-grievance`, `notifications`, `officer-dashboard` Admin + Municipal South views) and both Next.js production apps (`apps/gov-web` 369-ward MapLibre GIS, `apps/citizen-web`) across 4 viewports (`1440×900`, `1024×768`, `768×1024`, `390×844`) and both light/dark themes (**56 screen passes, 40 screenshots per pass**).

| Defect Identified in Pass 1 | Remediation Applied | Pass 2 Result |
| --- | --- | --- |
| Inline `onerror="..."` in `frontend/js/app.js` violated strict `Content-Security-Policy: script-src 'self'` on `my-grievances.html`. | Removed inline handler; added CSP-safe capturing `error` listener on `.grievance-photo-preview img[data-hide-card-on-error]`. | `0` CSP / console errors. |
| `exifr` emitted 2 `console.error` traces when citizens uploaded valid EXIF-free PNG files on `submit-grievance.html`. | Handled non-EXIF image formats gracefully without `console.error`. | `0` console errors on PNG upload. |
| Dark-mode MapLibre attribution pill in `apps/gov-web` rendered white (`2.74:1` WCAG AA contrast fail) and mobile zoom buttons were `29×29px`. | Raised selector specificity (`.cp-ward-map .maplibregl-ctrl.maplibregl-ctrl-attrib`) using `var(--surface)`/`var(--muted)`/`var(--line)` and enlarged zoom buttons to `38×38px`. | `0` contrast failures; `0` small touch targets. |
| `.grievance-photo-zoom-icon` had `2.62:1` contrast over light photos. | Styled with `var(--green-deep)` background + `var(--on-forest)` icon (`>12:1`). | Pass (`>12:1`). |
| 25 runtime OS emojis (`📷`, `📎`, `📍`, `🎤`, `🎥`, `🎬`, `📄`, `🔔`, `🔍`, `⚠️`) in `frontend/js/app.js` evidence cards, notifications, and GPS button. | Replaced all with `DESIGN.md` `24×24` `1.8px` stroke inline SVG icons (`CIVIC_SVG_ICONS`). | `0` rendered OS emojis across all 56 passes. |
| Raw ISO microsecond timestamp (`2026-12-16T05:52:12.984583`) in Admin Case Workspace (`officer-dashboard.js`). | Formatted in IST (`16 Dec 2026, 11:36 am IST`) via `Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata" })`. | Verified visually in Pass 2. |
| Mobile inline action/footer links (`17px–21px` height) and `.civic-sidebar` gradient missing solid fallback color. | Enforced `min-height: 36px` mobile hit areas + bottom dock clearance (`84px`) and added `background-color: var(--forest-deep)` behind sidebar gradient. | `56 / 56 [CLEAN]`. |

**Full End-to-End & Regression Verification (Post-Fix):**
- **Playwright Jury Pass 2:** **56 / 56 `[CLEAN]`** (`0` console errors, `0` page errors, `0` network 5xx, `0` WCAG AA contrast failures, `0` emojis, `0` horizontal overflows, `0` unlabeled inputs, `0` small mobile targets). Verified live DPDP JSON export download, multi-status workflow transitions (`Submitted → Triaged → Field Inspection → In Progress → Pending Verification → Resolved`), RBAC cross-corporation isolation (`SOUTH` officer denied `WEST` grievance with `HTTP 403`), 369-ward GIS explorer, and bilingual AI classifier.
- **CivicHelp Telegram Bot & Runtime Checks:** Live `getMe` confirmed `@CivicHelpBengaluruBot` (`ID 9114338494`); `python3 run.py --check` passed (`ai_sample=water/Critical`); `ruff check .` (`0` errors); `pytest -q` (**`147 passed, 6 skipped, 143 subtests passed`** — 6 PostgreSQL-live tests skipped while Docker Desktop is stopped on host); `node --check frontend/js/*.js`, `npm run format:check`, `npm run lint`, `npm run typecheck`, and `npm run build:web` all exited `0`.

## GIS, City Intelligence, Analytics, Collapsible AI Dock & Full-Route `DESIGN.md` Transformation (2026-12-16)

Applied [DESIGN.md](DESIGN.md) across all GIS, analytics, AI assistant, public, auth, citizen, and municipal/admin interfaces without fabricating data or introducing paid APIs.

| Verification Check | Result |
| --- | --- |
| **369-Ward MapLibre GIS Workspace (`apps/gov-web`)** | Loaded all 369 official Bengaluru wards across 5 City Corporations (West 112, North 72, South 72, Central 63, East 50) from `/api/v1/jurisdictions/wards`. Verified 0 bounding-box overlaps between toolbar, legend, and zoom controls; verified corporation bar filter (`South`: `72 / 369`), bilingual Kannada search (`ಕೋರಮಂಗಲ`), selected ward inspector (bbox + EN/KN names), `Layer: Corporations` ↔ `Layer: Uniform` toggle, collapsible `Routing & agency reference` drawer (`1533`, `1916`, `1912`, `KSPCB`), dark-mode MapLibre controls, and 0 horizontal overflow across `1440×900`, `768×1024`, and `390×844`. |
| **Government Command Centre Analytics (`officer-dashboard.html`)** | Verified MFA-authenticated login, SVG `StatusDonutChart` (`.cp-donut-wrap`), Daily Intake trend bars (IST), custom horizontal `.cp-bar-track`/`.cp-bar-fill` charts in `#analytics` (`0` legacy `<meter>` widgets), direct link to the 369-ward GIS explorer, and non-intrusive collapsible Triage Assistant dock (`Escape` dismissal + live scoped queue counts + privacy guardrail). |
| **Collapsible Citizen AI Assistant & DPDP Panel (`dashboard.html`, `submit-grievance.html`)** | Verified live DPDP Act 2023 notice (`GET /api/v1/privacy/notice` → `Policy dpdp-bengaluru-v2`) and live bilingual Kannada+English classification (`POST /api/v1/ai/classify` → `Roads & Potholes`, `Local ML · Advisory`, `Staff review recommended`) inside the collapsible dock. |
| **Public Landing, Auth & Remaining Routes (`index.html`, `login`, `register`, `officer-login`, `my-grievances`, `track-grievance`, `notifications`, `apps/citizen-web`)** | Verified light (`#f6f7f2`) and dark (`#0c1512`) token parity, Kannada typography (`lang="kn"`), 5 Bengaluru corporation cards, 0 unlabeled visible form inputs, 0 horizontal overflow across desktop/tablet/mobile, and 0 unexpected console or uncaught page errors. |
| **Build, Lint & Regression Suites** | `npm run format:check`, `npm run lint`, `npm run typecheck` (4 workspaces), `npm run build:web` (`citizen-web` + `gov-web`), `node --check` (6 frontend scripts), `ruff check .` (`0` errors), and `pytest -q` (`147 passed, 6 skipped, 143 subtests passed` — 6 PostgreSQL-live tests skipped while Docker Desktop is stopped on host) all passed. |

## CivicPulse AI design foundation (2026-12-16)

The implementation applies [DESIGN.md](DESIGN.md) to the existing HTML and Next.js portals. One CSS token source supplies the light and dark themes, forest and lime palette, locally hosted fonts, borders, spacing, and shadows. The shared shell uses the current routes and role-aware staff dashboard.

| Playwright check | Result |
| --- | --- |
| Existing HTML pages | Loaded the entry redirect, citizen and staff login, registration, dashboard, reporting, grievance list, tracking, notifications, and staff workspace in Chromium. Verified both themes, saved preference, local fonts, keyboard drawer navigation and password visibility. Citizen grievance and notification responses used fixtures. |
| Mobile | Checked citizen pages at 375 and 390 px, verified the evidence upload preview and removal, and opened the municipal evidence dialog at 390 px without page-level horizontal overflow. |
| Staff workflows | With an isolated PostgreSQL database, signed in as a citywide administrator with MFA and two municipal officers. The confirmed Telegram fixture appeared in Admin first and then in the assigned South queue as the same grievance ID and reference. Verified routing correction, Kannada transcript, photo enlargement and keyboard dismissal, video, GPS, reply queueing, status updates, and approved resolution evidence. The West officer received HTTP 403 for the grievance, conversation and photo. |
| Next.js apps | Tested both production builds in Chromium, including theme persistence, local font loading, Kannada font loading in the Citizen shell, and actual Bengaluru ward data loading and responding to a map click in the Government shell. |
| Build and static checks | `npm run build:web`, `npm run typecheck`, `npm run lint`, `npm run format:check`, and Node syntax checks passed. |

The staff pass used an isolated Telegram transport and synthetic evidence. No live messages or metered services were used for the design verification.

[Citizen login](evidence/design-system/login-light.png) · [Citizen light](evidence/design-system/citizen-light.png) · [Citizen dark](evidence/design-system/citizen-dark.png) · [Mobile navigation](evidence/design-system/citizen-mobile-nav.png) · [Mobile report](evidence/design-system/report-mobile-dark.png) · [Admin evidence](evidence/design-system/admin-triage.png) · [Municipal reply](evidence/design-system/municipal-mobile.png) · [Admin verification](evidence/design-system/admin-verified.png) · [Citizen Next.js](evidence/design-system/citizen-next.png) · [Government Next.js](evidence/design-system/government-next.png)

## TG-10 Public Production Launch and Final Quality Audit (2026-12-16)

**Audit Verdict:** **`PARTIAL PASS`** — see full independent assessment and blockers `B1`–`B5` in [TG10_FINAL_QUALITY_AUDIT.md](TG10_FINAL_QUALITY_AUDIT.md).

- **Live Registered Bot & QR:** `getMe` confirmed `@CivicHelpBengaluruBot` (`ID 9114338494`, `https://t.me/CivicHelpBengaluruBot`); generated `docs/assets/civichelp_telegram_qr.{png,svg}` and decoded PNG back cleanly via `cv2.QRCodeDetector()`.
- **Live Telegram + Chrome Portal Walkthrough (`CP-BLR-2026-00262`, `#262`):** Bilingual Kannada+English report + Ward 28 coordinates (`12.9279, 77.6271`) → AI summary (`Roads & Potholes`, `Kormangala East (Ward 28)`, `High`) → `Yes, submit` → automatic appearance in Admin Portal (`Citywide oversight`, MFA verified) → `Correct routing` to `Bengaluru South City Corporation` → Municipal processing (`Submitted → Assigned → In Progress → Resolved`) + approved resolution photo (`13.5 KB · EXIF PII Stripped`) with EN/KN summaries → live Telegram resolution notification & inline photo → citizen `5/5` rating + `/status` confirmation → `WEST` officer `0` rows & `HTTP 403 ERR_FORBIDDEN_SCOPE`. Archived PII-free screenshots in `docs/evidence/tg10-audit/` and deactivated all temporary audit accounts.
- **Automated Regression & Edge-Case Suite (`TG04_LIVE=1 pytest -q`):** **`149 passed, 143 subtests passed`** (`0` failed, `0` skipped, `103.74s`), including `tests/test_tg10_final_audit.py` (`8/8` covering invalid/out-of-Bengaluru locations, incomplete reports, oversized 25 MB media rejection, 401/403 unauthorized & cross-citizen isolation, webhook `503` & worker rollback on DB failures, notification delivery failure exhaustion, and 60-request latency benchmark: `p50=1.38ms`, `p95=3.26ms`, `p99=3.37ms`, `max=3.37ms`).
- **Frontend, Static, DPDP Privacy & Always-On Verification:** Implemented `routers/privacy.py` (`/api/v1/privacy/{notice,consent,export,erase}`, `Task 11`) and installed always-on macOS `launchd` agents (`in.bengaluru.civicpulse.api` + `in.bengaluru.civicpulse.web` via CSP-hardened `frontend/serve.py`) + Docker PostgreSQL `restart=unless-stopped`. Full-repo `ruff check .` (`0` errors), `mypy app routers workers` (`85` files, `0` errors), `python3 -m workers.ai_worker health` (`ok`), `node --check`, `npm run typecheck`, `npm run lint`, `npm run format:check`, `run.py --check`, and `TG04_LIVE=1 pytest -q` (`150 passed, 143 subtests passed`, `98.31s`) all passed. Re-verified in Chrome across all 4 hard-reloaded pages: **`0` unlabeled inputs**, **`0` unlabeled buttons**, **`0` duplicate IDs**, **`0` app JS console errors**, valid `H1→H2→H3` headings + `<main>` landmarks, ARIA dialog attributes, and working **`Escape`** modal dismissal. Blockers `B3`, `B5`, and `Task 11` (DPDP self-service) are closed; only external/government-provisioned items (`B1` public HTTPS host, `B2` 2nd smartphone/account, `B4` external IdP + formal GBA/STQC/CERT-In clearances) remain open.

[Intake & Confirmation](evidence/tg10-audit/tg10_telegram_intake_confirm.png) · [Admin Portal](evidence/tg10-audit/tg10_admin_portal_audit.png) · [Municipal Resolution](evidence/tg10-audit/tg10_municipal_resolution_audit.png) · [Telegram Approved Photo](evidence/tg10-audit/tg10_telegram_approved_photo.png) · [Telegram Rating & Status](evidence/tg10-audit/tg10_telegram_notification_confirm.png)

## TG-09 Government-Grade Production Deployment and Security (2026-12-16)

Prepared CivicPulse Bengaluru (CivicHelp) for reliable, continuously available, zero-cost (`FREE_ONLY=true`) public Telegram operation independent of Antigravity remaining open. No paid services were purchased and no public internet deployment was performed without explicit approval. Internal engineering tests below are **not** official government certification.

### Verification Matrix

| Check | Command / Target | Observed Result |
| :--- | :--- | :--- |
| TG-09 Security, Load & Resilience Suite | `pytest tests/test_tg09_production_security.py -v` | **`10 passed`** in `6.15s` (`FREE_ONLY` config/paid Telegram/CF guards, Aadhaar/PAN/Luhn card/IFSC/bank/UPI redaction & bilingual privacy warning, prompt-injection `<citizen_report>` defense, AI outage fallback, W3C `traceparent` & `/healthz`/`/readyz`, MFA-protected `/api/v1/admin/monitoring/summary` & `/api/v1/audit/verify` SQL tamper detection, webhook IP `429` rate limit, per-sender Telegram flood shedding, Telegram `ConnectError`/`429` outage retry & recovery, mid-flight worker crash/restart recovery, and concurrency/load across `12` parallel citizens + `20` parallel API probes with `0` 5xx errors and intact audit chain) |
| Full Regression Suite (incl. Live PG Concurrency) | `TG04_LIVE=1 pytest -q` | **`141 passed, 143 subtests passed`** (`0` failed, `0` skipped, `148.37s`) |
| Static Analysis & Type Safety | `ruff check` + `mypy` (`15` touched backend modules) + `python3 run.py --check` | **`All checks passed!`**, **`Success: no issues found in 15 source files`**, **`Config OK`** |
| Production Docker Compose Overlay | `docker compose -f docker-compose.yml -f docker-compose.prod.yml config -q` | **Exit `0`** (validated required non-default secrets, `FREE_ONLY=true`, dedicated `telegram-worker`, healthchecks, log rotation, and `no-new-privileges`) |
| Operational Scripts & Supervisor Units | `bash -n infra/scripts/{deploy_prod,rollback_prod,rotate_secrets,verify_backup_restore}.sh`, `plutil -lint infra/launchd/in.bengaluru.civicpulse.api.plist`, `rotate_secrets.sh --target all-rotatable` | **All exit `0`** (`plutil`: `OK`; `rotate_secrets.sh` generated `2` high-entropy rotatable secrets without logging existing values) |
| Live PostgreSQL Backup & Restore Drill | `bash infra/scripts/verify_backup_restore.sh` (live container `smart-grievance-public-management-system-postgres-1`, DB `civicpulse`) | **Exit `0`**: `pg_dump --format=custom --no-owner` -> SHA-256 `OK` -> restored into isolated scratch DB -> exact row-count parity (`organizations=13`, `wards=369`, `grievances=10`, `audit_events=67`), exact `audit_events` digest parity (`ca48c26582eb91d5bc97bb0a0ca3887d`), and scratch DB dropped cleanly. Note: the chain check also accurately flagged `1` pre-existing dev gap at `audit_id=51` from an earlier TG-07 dev DB cleanup (confirming tamper detection works on real PostgreSQL data; `STRICT_AUDIT_CHAIN=true` is available to gate fresh production databases). |
| Live Restarted FastAPI Probes | `GET http://127.0.0.1:8001/healthz` & `/readyz` | **`200 OK`**, `X-Request-ID`, W3C `traceparent`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `"free_only": true`, `"database": "ok"` (`postgresql`), `"uploads_writable": true`, `"official_wards": 369` |

### Key Issues Caught and Fixed During TG-09 Verification

1. **`OutboundReplySpec` attribute mismatch (`conversation.py`):** Initial privacy warning test caught an `AttributeError` when appending to `turn.replies[0].body` instead of `body_text`; fixed and verified in `test_pii_minimization_warning_in_telegram_conversation`.
2. **Payment-card regex whitespace capture (`redaction.py`):** Tightened `_CARD_CANDIDATE` to `(?<!\d)\d(?:[\s-]?\d){12,18}(?!\d)` so redacted 16-digit cards do not consume trailing spaces before adjacent tokens.
3. **Multi-container Docker selection (`verify_backup_restore.sh`):** First run selected an unrelated `keycloak-postgres` container on the host; scoped container discovery to `docker compose ps -q postgres` / `smart-grievance-public-management-system-postgres`, then passed cleanly end-to-end.
4. **Test harness burst budget (`telegram_harness.py`):** Kept production `TELEGRAM_USER_RATE_LIMIT_MAX=30` strict while setting `100` in the automated functional harness (`ConversationTest.test_every_command_answers_in_both_languages` sends 42 commands in 0.2s) and explicitly overriding to `4` in `test_per_sender_telegram_flood_rate_limit`.

## TG-08 Complete Telegram Grievance Lifecycle (2026-12-16)

Connected the existing grievance lifecycle, municipal workflows, field work orders, appeals, explicit citizen satisfaction ratings, and SLA engine directly to `@CivicHelpBengaluruBot` using only standard free Telegram Bot API messaging (`₹0`, zero paid broadcasts or Telegram Stars).

### Live real-Telegram + Chrome portal walkthrough (`CP-BLR-2026-00252`, `#252`)

1. **Citizen intake, queries, preferences & escalation on real Telegram Web (`@CivicHelpBengaluruBot`):** Sent `start updates`, filed `TG-08 TEST: Overflowing garbage pile near Koramangala 4th Block bus stop for 4 days.` with coordinates `12.9279, 77.6271`, and tapped **`Yes, submit`** -> registered `CP-BLR-2026-00252`. Verified natural-language tracking (`"What happened to my complaint?"`), `"show my complaints"`, `"/notifications"` granular inline toggles (`Status updates`, `Assignment updates`, `Delay & SLA alerts`, `Resolution & photos`, `Appeal outcomes`), and citizen escalation (`Request escalation` -> `level 1`, `Appeal #1`). Also observed the live background SLA sweep auto-escalating overdue `CP-BLR-2026-00129`.
2. **Admin view (`gba_admin`, MFA verified):** Routed `#252` via `Correct routing` to `Kormangala East · SOUTH · 28` -> `Bengaluru South City Corporation` -> `TG-08 South Ward 28 Officer`, and reviewed `Appeal #1 (escalation)` as `upheld` with supervisory notes.
3. **Municipal view (`SOUTH` Ward `28` `ward_officer`):** Dispatched Work Order `#1` (`Clear Koramangala test waste`), moved it `in_progress` -> `completed` (advancing `#252` to `In Progress` -> `Pending Verification`), updated status to `Resolved`, and approved resolution photo + EN/KN summaries. Verified `Citizen Satisfaction` explicitly displayed `Not rated by citizen (non-response is never treated as satisfied).`
4. **Cross-jurisdiction isolation (`WEST` `ward_officer`):** Queue showed `0` rows (`CP-BLR-2026-00252` absent) and in-page `fetch` received `HTTP 403` (`ERR_FORBIDDEN_SCOPE`) on `/grievances/officer/grievances/252`, `/conversation`, and `POST .../work-orders`.
5. **Live Telegram delivery & explicit rating:** Verified all 7 automatic notifications arrived live in `@CivicHelpBengaluruBot` (assignment update, appeal outcome `upheld`, work-order `dispatched`/`in_progress`/`completed`, `Resolved` status, and **approved resolution photograph** with inline `1 ★`..`5 ★` rating buttons). Tapped **`5 ★`** and submitted comment `"TG-08 test: cleared cleanly, thank you."` -> saved in PostgreSQL (`satisfaction_rating=5`, `satisfaction_channel='telegram'`).
6. **Screenshot audit fix:** Inspecting the Municipal screenshot revealed that `correct_grievance_route` transferred `org_id` on `Attachment` and `AiEvaluation` but not `Appeal`, causing org RLS to hide pre-transfer appeals from the newly assigned corporation. Updated `correct_grievance_route` to also transfer `Appeal.org_id` and added a regression assertion in `test_tg08_lifecycle.py`.

[Telegram preferences & list](evidence/tg08-live/tg08_telegram_prefs_and_intake.png) · [Admin routing & appeal](evidence/tg08-live/tg08_admin_routing_and_appeal.png) · [Municipal work order & resolution](evidence/tg08-live/tg08_municipal_wo_and_resolution.png) · [Telegram approved photo & rating buttons](evidence/tg08-live/tg08_telegram_notifications_photo.png) · [Telegram explicit 5/5 rating saved](evidence/tg08-live/tg08_telegram_lifecycle_and_rating.png)

### Automated verification

- Alembic `0019_tg08_lifecycle (head)` applied on live PostgreSQL (`test_database_migrations_rls.py` passed).
- `tests/test_tg08_lifecycle.py` verified full complaint-to-resolution lifecycle, work orders, escalations, rejection appeals & upheld reopening, SLA L1/L2 sweeps, outbox deduplication, per-chat rate limiting, graceful `403` blocked-bot / recovery handling, cross-jurisdiction `403` isolation, and hard blocking of `allow_paid_broadcast` & paid Stars/invoice methods.
- Final post-fix checks: `ruff check`, `mypy`, `node --check frontend/js/officer-dashboard.js`, `run.py --check`, and `TG04_LIVE=1 pytest -q` (`131 passed, 143 subtests passed`).

## TG-07 Telegram in the existing staff portals

The active Admin and Municipal views use the same officer page and grievance service. The Admin view has citywide scope. A municipal view uses its authenticated organization and ward scope. The page refreshes the queue every ten seconds while visible and refreshes active communication history with it.

### Walkthrough and acceptance checks

1. Open the staff portal as a GBA administrator. Choose **Telegram** and **Unassigned triage**. The test started with an empty queue. An intake fixture delivered a complaint, photo, video, Kannada voice transcript and Koramangala pin. Before citizen confirmation, the database had no grievance. After confirmation, the row appeared on the next refresh.
2. Open the complaint. The original message, masked Telegram identity, location, evidence, timeline and routing review were visible. Click the photo to enlarge it. [Admin triage screenshot](evidence/tg07/admin-triage.png)
3. Open **Correct routing**, find the ward and choose the eligible South officer. The municipal queue picked up the same reference, `CP-BLR-2026-00001`, and the same grievance ID, `1`. An authenticated West account received HTTP 403 for the grievance detail, conversation and photo, and saw no row in its queue. [Municipal screenshot](evidence/tg07/municipal-assigned.png)
4. The South officer queued a citizen reply, advanced the complaint through Assigned, In Progress and Pending Verification, and approved a resolution photograph with summaries in both languages. The Admin view picked up the status and showed the approved evidence on the same grievance. [Admin verification screenshot](evidence/tg07/admin-verified.png)

The backend regression suite passed 126 tests and 143 subtests with PostgreSQL concurrency enabled. The browser rerun confirmed that automated receipts hide the Telegram display name and show the submission confirmation as readable history. Playwright ran Chromium against the existing pages, with real staff login and MFA, the real backend and isolated databases. The walkthrough passed in SQLite and again against migrated PostgreSQL with PostGIS and row-level security. The screenshots come from the PostgreSQL run. A controlled Telegram transport and a test transcript supplied the evidence. The live Bot API accepted the configured token for `@CivicHelpBengaluruBot` using `getMe`. The requested Antigravity verification remains open. The separate [Cloudflare smoke test](#tg-05-free-tier-ai-and-local-fallback) used live inference with a controlled Telegram transport.

### Live Telegram Web and Cloudflare verification

A signed-in Telegram Web account submitted a clearly labelled bilingual pothole report, a public photo in two sizes and test coordinates for Kormangala East, ward 28. Telegram acknowledged reference `CP-BLR-2026-00001` after confirmation. The Admin Portal picked it up on its normal refresh in unassigned triage. A GBA administrator assigned it through the existing routing form to a test South ward officer. The Municipal Portal then picked up the same reference and grievance ID `1` on refresh. Its detail page displayed the photo and coordinates. A West officer saw no row and received HTTP 403 when requesting the same detail, conversation and photo. The test ran against a temporary migrated PostgreSQL/PostGIS database. The test data was isolated from operational grievances.

The successful run used live GPT-OSS 120B and Gemma 4 26B on Cloudflare. Both returned HTTP 200 and classified the evidence as roads. The token had Billing Read and Workers AI access, Cloudflare reported an empty subscriptions list via the API, and Workers Free was active with no payment method on file. The Billable usage view showed no entries after the run. An earlier run hit a vision timeout, recovered with a smaller photo, and stopped at a browser assertion that assumed a single thumbnail. The successful rerun verified both portals with the corrected assertion.

[Admin intake](evidence/tg07-live/admin-live-list.png) · [Municipal queue](evidence/tg07-live/municipal-live-list.png) · [Municipal detail](evidence/tg07-live/municipal-live-detail.png) · [Public test photo, CC0](https://commons.wikimedia.org/wiki/File:Potholes_in_Bengaluru_road.jpg)

### Antigravity live Chrome verification (2026-12-15)

Verified both existing staff views (`officer-login.html` -> `officer-dashboard.html`) and Citizen Login (`login.html`) against the running local FastAPI (`127.0.0.1:8001`) and frontend (`127.0.0.1:5500`) servers with ₹0 local resources on Telegram grievance `CP-BLR-2026-00129` (`#129`, Ward 3 Vasanth Nagar, `CENTRAL`):

1. **Admin view (`gba_admin`, MFA verified):** Confirmed `#officerDepartment` = `Citywide oversight`, `#telegramHealth` = `Telegram: connected`, `0` dashboard console errors, and `CP-BLR-2026-00129` under `Telegram` filter. Verified GPS (`Ward 3: Vasanth Nagar`, `12.98100, 77.59750`, OpenStreetMap pin), JPEG thumbnail (`320x213`, `200`) + click-to-enlarge lightbox (`900x600`, `200`, closed via `Escape`), Ogg voice player (`readyState=4`, `duration=2.198813s`, `200`/`206`) + Whisper transcript, and masked Communication History. Tested `Correct routing` into `GBA` (`Unassigned triage` filter showed `#129`), then ward search (`Vasanth`) -> `Vasanth Nagar · CENTRAL · 3` -> `Bengaluru Central City Corporation` -> scoped test Ward 297 officer (`#20`), verifying `Office queue` and `Assignment and Transfer History`.
2. **Municipal view (scoped `CENTRAL` Ward 297 `ward_officer`):** Confirmed `Bengaluru Central City Corporation`, same grievance `CP-BLR-2026-00129` (`#129`) visible while out-of-scope cases (`CP-BLR-2026-00209`, `CP-BLR-2026-00196`) were excluded, `#routingCorrection` omitted for non-admin staff, and identical evidence viewer, lightbox, audio transcript, and timeline rendering.
3. **Permissions & cleanup:** Cross-jurisdiction `WEST` officer saw `0` rows and received `HTTP 403` on `/grievances/officer/grievances/129`, `/conversation`, `/uploads/whatsapp_cloud/cloud_4fc383b646e3.jpg`, and `POST .../routing`. Citizen Login (`login.html`) loaded cleanly (`200`), and unauthenticated `/uploads/whatsapp_cloud/cloud_4fc383b646e3.jpg` returned `HTTP 401`. Live `#129` state was restored and temporary test officers were removed afterward.
4. **Post-recovery regression check:** Restored `backend/app/factory.py`, `backend/app/db/models/operations.py`, and `backend/app/db/models/whatsapp.py`; `run.py --check`, `ruff check`, `pytest -q` (`125 passed, 1 skipped, 143 subtests passed`), and `TG04_LIVE=1 pytest tests/test_telegram_registration_live.py -q` (`1 passed`) all passed (`126` total passed).

[Admin evidence](evidence/tg07-agy/tg07_agy_admin_evidence.png) · [Admin unassigned triage](evidence/tg07-agy/tg07_agy_admin_unassigned.png) · [Municipal detail](evidence/tg07-agy/tg07_agy_municipal_detail.png) · [West denied](evidence/tg07-agy/tg07_agy_west_denied.png)

## TG-06 Bengaluru geospatial intelligence (2026-12-15)

- A read-only PostGIS 3.7 check resolved six representative points across the five corporations and excluded a New Delhi control. [Locations and boundary provenance](BENGALURU_ROUTING.md#sample-locations-checked)
- Telegram tests retained a manual-landmark report without a ward and filed it only after confirmation. The routing API rejected an officer whose scope lacked a grant. An authorized correction and automatic assignment used the approved ward roster and configured SLA. Reusing the prior organization on a correction request was rejected.
- Chrome rendered all 369 public ward features with MapLibre and exercised zoom. The existing portal's unassigned filter and correction form were tested with controlled HTTP responses. The backend was tested separately with authenticated routing requests.
- Backend regression run: 110 passed, 139 subtests passed, 5 skipped and 1 deselected. PostgreSQL became unavailable during the later full regression, so the separate PostGIS spot checks do not establish a passing PostgreSQL regression run. A follow-up routing, conversation and jurisdiction run passed 23 tests. Scoped Ruff and mypy, dashboard JavaScript syntax, Next.js type checking, the government portal production build, and Compose configuration passed.
- The verification used local fixtures and metadata. No live Telegram delivery, production rollout, or municipal integration was performed.
- The final backend regression passed 118 tests and 143 subtests with PostgreSQL enabled. A separate disposable database passed the 12-concurrent-citizen registration check. On PostGIS 3.7, a read-only recheck resolved the six cases and kept ten exact boundary vertices out of automatic ward assignment.

## TG-05 Telegram multimodal intelligence (2026-12-15)

### Whisper-only development configuration

The local environment explicitly enables OpenAI Whisper and disables automatic weight downloads. The optional Kannada recognizers are unconfigured. The real Whisper Turbo run through the isolated Telegram inbox saved no grievance before confirmation, then saved one grievance with the original GPS and an attributed Kannada voice transcript after two confirmations. Whisper preserved the complaint's meaning but introduced spelling and word-boundary errors. The confirmation now asks the citizen to review transcribed details. A highly repetitive Whisper output is treated as unreadable, so the citizen can keep the audio and provide the details in writing.

The official Whisper Large-v3 whisper.cpp Q5 checkpoint was downloaded and verified by SHA-256. In a forced-Kannada spot check, its first clip took 125.42 seconds and made seven edits across 16 reference words, the same edit count as Turbo on that clip. The run was stopped during memory pressure, so there is no full Large-v3 accuracy score. Turbo remained the configured model. A separate eight-clip Turbo run with forced Kannada made 132 edits across 120 words, including repeated words. This confirms that Whisper-only is a configuration choice, with the 95% field-accuracy target still open. The final focused suite passed 32 tests and four subtests. [Whisper Large-v3 checkpoint](https://huggingface.co/ggerganov/whisper.cpp/blob/main/ggml-large-v3-q5_0.bin)

### Koyal Kannada comparison

Benchmarked Adalat AI's Koyal Kannada 120M INT8 model on the same 32 held-out Kannada FLEURS clips and six synthesized bilingual civic reports. Added eight noisy Ogg/Opus variants by taking every fourth read clip, adding seeded Gaussian noise at 10 dB SNR, and encoding at 24 kbit/s. The noisy subset reuses references from the read set. All inference ran on the Apple M4. [Koyal model and license](https://huggingface.co/adalat-ai/koyal-kn-120m-1.0-onnx/tree/6ec535ac40b50f7046f17fa1f5eea32360acdefd) · [FLEURS CC BY 4.0 dataset](https://huggingface.co/datasets/google/fleurs/tree/70bb2e84b976b7e960aa89f1c648e09c59f894dd)

| Test set | Prior measured comparison | Koyal INT8 |
| --- | --- | --- |
| Kannada, 32 clips, 557 words | IndicConformer 120M, 106 edits (19.03%) | 83 edits (14.90%), 2.00 s median |
| Noisy Kannada Ogg, 8 clips, 120 words | IndicConformer 120M, 36 edits (30.00%) | 25 edits (20.83%), 1.72 s median |
| Mixed civic speech, 6 clips, 49 words | Shruti Kannada, 23 edits (46.94%) | 31 edits (63.27%), 0.54 s median |

Koyal can transliterate English into Kannada and still misses some place names. All percentages are word error rates, and the best result is above the 5% target. The original Koyal trial with NumPy preprocessing produced invalid features on this host. The reported results use the bundled ONNX frontend with `onnx-asr` 0.13.0 and ONNX Runtime 1.23.2. A native-runner check used the real local engine to decode an Ogg complaint and a bilingual WAV. The Kannada-fine-tuned Whisper medium Q5, SCRIBE Whisper small and Koyal FP32 trials were stopped during memory and disk pressure. They have no comparative scores in this report. The Koyal adapter was removed after CivicHelp selected Whisper-only transcription.

An isolated Telegram inbox check decoded the Kannada Ogg with Koyal. The database held no grievance or attachment before confirmation. Two confirmations produced one grievance with the original GPS and a transcript attributed to `koyal-int8-kn-120m`.

### Kannada and mixed-language model comparison

Evaluated the first 32 audio clips with distinct references from the Kannada FLEURS test archive, using the same dataset revision and word-error scorer as the development benchmark. Separately evaluated six synthesized civic reports that begin in Kannada and switch to English. The mixed set contained 49 reference words and is a smoke test of script handling and named places. All inference ran locally on the 16 GB Apple M4. [FLEURS CC BY 4.0 dataset](https://huggingface.co/datasets/google/fleurs/tree/70bb2e84b976b7e960aa89f1c648e09c59f894dd)

| Model | Held-out Kannada, 557 words | Mixed civic smoke set, 49 words |
| --- | --- | --- |
| IndicConformer Kannada 120M | 106 edits, 19.0% word error | 33 edits, 67.3% word error |
| IndicConformer Kannada 600M | 104 edits, 18.7% word error | 29 edits, 59.2% word error |
| Shruti Kannada ONNX | 184 edits, 33.0% word error | 23 edits, 46.9% word error |

Keep IndicConformer 120M as the default Kannada pilot. The 600M export saved only two edits on the held-out read set and took a median 2.84 seconds per clip versus 1.40 seconds for the 120M model under the observed load. Shruti is an opt-in mixed-language pilot using the same local runtime. It preserved English direction and landmark words more often in the synthetic set, while still corrupting some Bengaluru locality names. None of the measured scores meets the 5% word-error target. [IndicConformer 600M export](https://huggingface.co/Gowtham-Docglasses-AI/indic-conformer-600m-sherpa-onnx-int8/tree/9fa6d9a76a863c4449935086f56155d3bc3994c1) · [Shruti model and setup](TELEGRAM_SETUP.md#kannada-voice-pilot-on-the-native-backend)

All six routing scenarios passed on a fresh PostgreSQL/PostGIS database, including pin and text arriving in either order, a replacement pin resolving a conflict, and preventing transcription or generative AI from becoming the filing location. The 369-point read-only geometry consistency check matched every stored source ward uniquely. [Routing walkthrough](BENGALURU_ROUTING.md)

The backend regression passed 121 tests and 143 subtests with PostgreSQL enabled. After adding the optional Shruti profile, the focused routing, conversation and multimodal suite passed 31 tests and 4 subtests. A real Shruti inference run through the isolated Telegram inbox preserved the mixed transcript after confirmation and stored the citizen's Koramangala pin as the location even though the recognizer had misheard the spoken locality.

### Walkthrough and checks

1. Start a private Telegram conversation, choose Kannada or English and accept the privacy notice. Share a Koramangala pin first, add a two-photo album and a TXT document, then send a voice note. The isolated Telegram inbox test emitted one response for the queued album. The preview showed the attachments, ward, local-model observation and priority recommendation. PostgreSQL stores the same grievance and evidence schema used by the portal.
2. Before pressing **Submit**, the isolated test found zero grievance and attachment rows. The latest confirmation created one grievance with the two photographs, transcript, document and GPS. A separate video test verified that a validated MP4 became an attachment after confirmation. The test verified redaction of an email from the transcript and stored TXT. A test malware signature was refused before storage and an oversize file was refused before Telegram's `getFile` request.
3. An unauthenticated thumbnail request was denied. A scoped officer could fetch its JPEG. Headless Chrome exercised the existing dashboard evidence renderer using a synthetic photo response. The preview loaded the 320 px image and opening it fetched the 1200 px original, with no browser page errors.
4. Two nearby reports from different citizens kept separate references and remained **Submitted**. They shared an advisory incident association. Deterministic matching grouped the same defect in Kannada and English at the same pin with AI disabled. A third, more distant pothole remained separate. No Telegram handset delivery or production deployment was performed in this task.

Similarity searches at most 100 recent open reports in the same organization, ward and category, within 80 metres and 14 days. Same-model vectors need 0.86 cosine similarity. A strong text match within 40 metres or a recognized bilingual defect within 15 metres can also suggest a relationship. Existing IDs, vectors and AI evaluation fields were reused. There is no schema upgrade. Related incident identifiers are returned only when the staff caller can see both grievances.

**Regression verification:** 113 backend tests and 139 subtests passed with the isolated PostgreSQL concurrency test enabled. The TG-05 media and intelligence tests passed again after the final media hardening pass. The deterministic classifier matched all 13 smoke cases covering the requested issue types, including Kannada and mixed-language examples. Ruff, mypy on the changed backend modules, JavaScript syntax, and Docker Compose validation passed.

### Local model benchmark

Run from `backend` with `PYTHONPATH=. python3 scripts/benchmark_telegram_intelligence.py`. This uses synthetic text and images, and local macOS speech synthesis for the reference audio. Timings are wall-clock measurements on the Apple M4 Mac with 16 GB RAM.

| Check | Observed result |
| --- | --- |
| Gemma 3 4B and existing classifier | 8 of 9 expected categories on the initial measured set, matching the no-LLM baseline. One English railing report was categorized as roads. After refining that rule, a separate retest returned public safety with Ollama both enabled and disabled. The original nine samples took 5.08–11.82 seconds each. |
| Whisper large-v3-turbo | English, 10.23 s, preserved the pothole and road name with a small wording error. Kannada, 8.88 s with the language hint, preserved the meaning of the pothole report with a word boundary/spelling error. The initial short Kannada clip was missed before the language-hint change. |
| Gemma 3 4B vision | The initial synthetic pothole image timed out. After tuning, the resized illustration was classified as roads with a pothole description in 24.8 s. The single illustration does not estimate field-photo accuracy. |
| Qwen3-Embedding 0.6B | A direct Kannada–English pothole pair scored 0.3738, below a dissimilar English example at 0.4829. A follow-up probe using normalized English phrases scored 0.9484 for a close English paraphrase and 0.7645 for a traffic-signal report on the same road. One Kannada-to-English model summary hallucinated a tree. Matching uses the citizen's redacted wording and the bounded bilingual fallback, with no machine translation required. |

The sample set is small and uses synthesized speech. Kannada accents, field noise, code-switched audio, low-light photos, real-world duplicate rates and bystander redaction still need field evaluation. The host had no ClamAV engine installed during the test. Built-in malware rules were exercised. Staging and production require a working ClamAV scan for file intake.

### TG-05 model quality follow-up

**Kannada voice.** The local IndicConformer pilot transcribed all 16 public, human-read Kannada FLEURS development clips using CivicHelp's real audio conversion and inference path. It made 43 word edits across 243 reference words, a 17.7% word error rate, with a median of 2.14 seconds per clip. The samples were the first 16 matching audio members of the development archive at revision `70bb2e84b976b7e960aa89f1c648e09c59f894dd`. Word error rate uses NFC-normalized, case-folded, punctuation-separated tokens and counts substitutions, deletions, and insertions. An additional synthesized mixed-language clip lost or altered the place name in both models. IndicConformer also transliterated the English words into Kannada script. Keep this as a Kannada pilot until native speakers verify street names, mixed-language complaints and noisy recordings. [FLEURS CC BY 4.0 source](https://huggingface.co/datasets/google/fleurs/tree/70bb2e84b976b7e960aa89f1c648e09c59f894dd) · [Local Kannada pilot setup](TELEGRAM_SETUP.md#kannada-voice-pilot-on-the-native-backend)

| Model on the same 16 files | Clips transcribed | Word errors | Median wall time |
| --- | --- | --- | --- |
| Whisper large-v3-turbo, whisper.cpp Q5 | 13/16 | 200/243 (82.3%) | 27.24 s |
| IndicConformer Kannada CTC, int8 ONNX | 16/16 | 43/243 (17.7%) | 2.14 s |

Unreadable transcripts count as deletions in the word error rate. Latency includes FFmpeg and model work. The Mac was running other workloads, so these timings describe the observed run.

**95% quality target.** The recorded Kannada word error rate is above the 5% target. For category and routing, use at least 95% agreement with independently reviewed reports on a held-out Bengaluru field set and publish automatic coverage alongside correctness. Count manual-review cases separately. Include Kannada, English and mixed-language reports, photos without defects, and ambiguous jurisdiction boundaries. A small smoke set can check regressions, with broader quality still unmeasured.

**Bengaluru photos.** Gemma 3 4B matched 4 of 5 expected categories in the first run and claimed an unverified deep pothole in 3 photos. After requiring an explicit defect flag and a supported category, the application emitted the expected category on all 5 and emitted no hazards. The raw Gemma description still hallucinated a pothole in the Lalbagh Glass House negative, and the application withheld it from the Telegram draft. A separate prompt change dropped category agreement to 3 of 5 and was reverted. The final five photos took 25.08–26.81 seconds each. This small set informed the change and is insufficient to estimate field accuracy, particularly on low-light and ambiguous photos. [Potholes, Mallikarjunasj, CC0](https://commons.wikimedia.org/wiki/File:Potholes_in_Bengaluru_road.jpg) · [Damaged road, CC BY-SA 4.0](https://commons.wikimedia.org/wiki/File:Roads_deformed_T_munnekollala_Bengaluru_2.jpg) · [Garbage, Shyamal](https://commons.wikimedia.org/wiki/File:Garbage_Bangalore.jpg) · [Dumping, Eric Phelps](https://commons.wikimedia.org/wiki/File:Bangalore_trash_problem_-_panoramio.jpg) · [Glass House, Jyothi Sundar, CC BY 4.0](https://commons.wikimedia.org/wiki/File:Glass_house_Lalbagh.jpg)

**Intake walkthrough.** In the isolated Telegram inbox, choose Kannada and send the Koramangala pin, the public pothole photo, and a synthesized Kannada civic report encoded as Ogg/Opus. The real local engine transcribed the report as `ಕೋರಮಂಗಲದ ಮುಖ್ಯ ರಸ್ತೆಯಲ್ಲಿ ದೊಡ್ಡ ಗುಂಡಿ ಇದೆ ದಯವಿಟ್ಟು ರಸ್ತೆಯನ್ನು ಸರಿಪಡಿಸಿ`. The database contained zero grievance and attachment rows before confirmation. Pressing **Submit** twice left one `roads` grievance in unassigned triage, with its GPS coordinates, photo and Kannada transcript. The walkthrough passed in scratch SQLite and again on migrated PostgreSQL 16.16 with PostGIS 3.7. All four PostgreSQL cases passed, including authorized transfers, review for an uncertain category even with an eligible officer, and representative ward routing. Both walkthroughs used a controlled Telegram transport. Live handset delivery and operational officer routing remain unverified.

**Antivirus check.** In a disposable container, the application scanner invoked ClamAV 1.4.6, accepted clean text, and rejected a document matched by a custom test signature. The test covers the scanner wiring. Production signature freshness remains unverified.

**Reproduction.** Run `PYTHONPATH=. python3 scripts/benchmark_telegram_intelligence.py --corpus /path/to/corpus --mode voice --kannada-model-dir /path/to/model --min-score 95` from `backend`. The benchmark returns a failing exit code when a selected score falls below the target. For the Whisper comparison, omit `--kannada-model-dir`. A corpus `speech.tsv` contains filename and reference text, and `photos.tsv` contains filename and expected category or `no_issue`. Run `--mode vision --model gemma3:4b` for the photo check. Qwen3-VL 4B was blocked by the installed Ollama version. Free space later dropped below the 3.3 GB model size while the system was running, so the new runtime download was stopped before the model could be tested. [Qwen model license](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct) · [Ollama package](https://ollama.com/library/qwen3-vl:4b)

### TG-05 free-tier AI and local fallback

An isolated Telegram run used real local Gemma 3, EmbeddingGemma and OpenAI Whisper large-v3-turbo. It received the Koramangala pin, a public pothole photo and a synthesized Kannada voice note. The database had zero grievance and attachment rows before **Submit**. After submission it had one roads grievance, the original coordinates, and two linked attachments. Whisper preserved the place and issue while making spacing and spelling errors. It took 14.10 seconds for inference in that run. The local text model initially misread a Kannada pothole as a tree. The combined classifier retained the roads category and excluded the unrelated model hazard.

| Embedding model | Correct duplicate ranked above same-location distractor | True matches at 0.86 | Distractors at 0.86 |
| --- | --- | --- | --- |
| Qwen3-Embedding 0.6B | 2/10 | 0/10 | 1/10 |
| EmbeddingGemma 300M | 6/10 | 2/10 | 1/10 |

The duplicate smoke cases are synthetic and bilingual. The cutoff is unchanged. The result supports trying EmbeddingGemma locally and leaves both field accuracy and duplicate recall open.

The final regression run passed 126 backend tests and 143 subtests with the PostgreSQL concurrency check enabled and local inference disabled for the regression suite. The separate model walkthrough above exercised actual inference. An earlier run hit a full temporary disk in three SQLite tests.

The hosted checks exercised GPT-OSS and Gemma 4 request formats with a mocked Cloudflare transport. They covered a failed billing check, 429 quota recovery, per-report consent and revocation, stale buttons, text redaction, JPEG metadata removal, local voice processing, and confirmation before attachment linking. A subsequent live-provider smoke test used a 7-day account-scoped Cloudflare token. The dashboard showed Workers Free active and no payment method on file. The subscription API returned an empty list. Gemma 4 returned HTTP 200 and identified a road pothole from a public evidence photo. GPT-OSS 120B returned HTTP 200 and classified the Kannada–English complaint as roads. The isolated Telegram intake created one grievance with the photo and GPS only after confirmation. The photo and text turn took 7.76 seconds in that run, including validation and both model calls. This is a functional test, and field accuracy and representative latency remain unmeasured. Live handset testing remains open. [Free-tier setup and walkthrough](TELEGRAM_SETUP.md#optional-hosted-ai-on-workers-free)

## TG-04 Telegram registration engine (2026-12-15)

| Check | Result |
| :--- | :--- |
| `pytest` | 106 passed, 1 skipped (98 before, 9 added). The skipped one is the PostgreSQL test below, which needs `TG04_LIVE=1` |
| `TG04_LIVE=1 pytest tests/test_telegram_registration_live.py` | Passed 3 runs in a row, about 19 seconds each, with no retries |
| `ruff check .`, `mypy .` | Clean, 120 files |
| `node --check`, `npm run typecheck`, `lint`, `format:check` | Pass |
| `run.py --check`, `docker compose config -q` | Pass |
| Migration `0018` on a restored copy of the live database | Up, down and up again, 8 complaints kept |
| Live database | On `0018` after a backup |

**12 Telegram users at once on PostgreSQL.** A scratch database is created, migrated to `0018` and dropped afterwards. 12 fake Telegram users went through welcome, report, pin and Confirm, with 4 workers processing at the same moment. Each user pressed Confirm twice, and every second user's press was delivered twice. Result: 12 complaints with 12 different numbers. Each user got exactly one "registered" message, carrying their own complaint, plus an "already registered" answer. All 12 appear in the officer API.

**Automated tests** in [test_telegram_registration.py](../backend/tests/test_telegram_registration.py):

- Confirm pressed twice, the same update delivered again, and a later "yes" or press: one complaint, then "already registered" with its number.
- A failure while saving leaves no complaint and sends nothing. The saved update is tried again and then files once.
- A message whose chat is not the sender's own is ignored.
- A draft is stored encrypted, without the citizen's words, and is still offered after a restart.
- Evidence: another citizen cannot add to the complaint. Text is refused. A voice note is added once, a repeat is recognised. One audit event.
- An unsure type is shown to the citizen and marked `ai_needs_review` for officers, and the status stays Submitted.
- Two citizens cannot see each other's complaints.

**In the real Telegram chat (one account, Telegram Web)**

- The Kannada summary showed the office (Bengaluru South City Corporation), "ಆದ್ಯತೆ (ಸಲಹೆ): ಮಧ್ಯಮ" (Priority, suggested: Medium) with its reason, and "staff will check the type". Submit filed `CP-BLR-2026-00209` (TEST ONLY), with its key and a review mark (AI confidence 0.12).
- A double-click reached the bot as one press. A later tap on the same Submit button answered "already registered, nothing new was filed" with the same number. The database still had one complaint for it.
- The status card offered "Add photo or voice note". Text in that step was refused, and Done ended it.
- The staff portal listed `CP-BLR-2026-00209` with the "Type needs checking" badge.
- 10 replies sent, none failed. The live draft is empty after filing.

**Found and fixed:** with SQLite, a savepoint opened before any write was committed on its own. A failed turn therefore kept the incoming message row, and the retry was skipped as a repeat. A transaction is now started before such a savepoint. PostgreSQL was not affected.

**Not checked:** adding a real photo or voice note from the chat (this browser cannot attach files), a second real Telegram account, and a Kannada speaker's review of the new wording. Complaint numbers jumped from 00196 to 00209 because the existing live RLS test inserts and removes temporary rows in the live database.

## TG-03B Telegram conversation (2026-12-15)

| Check | Result |
| :--- | :--- |
| `pytest` | 98 passed, 0 skipped (81 before, 17 added), three full runs in a row |
| `ruff check .`, `mypy .` | Clean, 117 files |
| `node --check`, `npm run typecheck`, `lint`, `format:check` | Pass |
| `run.py --check`, `docker compose config -q` | Pass |
| Migration `0017` on a restored copy of the live database | Up, down and up again, 7 complaints kept |
| Live database | On `0017` after a backup |
| Bot token | Not found in the documents or source |

**In the real Telegram chat with `@CivicHelpBengaluruBot`, from one account (Telegram Web)**

- `/start` showed the new welcome, Kannada first, with the privacy notice and three buttons. Privacy details opened. "Agree, continue in Kannada" greeted the citizen by first name and showed the Kannada keyboard.
- A Kannada sentence about a street light started a report and asked where it was. `/services` in the middle answered and offered to continue. Back returned to the details. Pasted coordinates gave a Kannada summary with ward 28 and BESCOM. Edit details replaced the text. A typed "ಹೌದು" filed `CP-BLR-2026-00196` (marked TEST ONLY).
- "What happened to my complaint?" switched the replies to English and listed 3 complaints, open first. The status card offered "Message the staff". The question reached the officer dashboard with the mark "Citizen is waiting for an answer". The officer's reply arrived with a Reply button. Answering it with Telegram's own Reply reached the staff again.
- `/help`, Language → Kannada, `/cancel` with nothing open, `/myreports`, `/privacy`, `/status CP-BLR-2026-00128`, a bare tracking code, "ok thanks", an unclear sentence ("Do you want to report this?" → No), `/report`, `/start` in the middle of a report (Continue, Start over, Cancel), Start over and the Cancel key all answered as designed.
- An English message about a fallen sparking wire got 112, 108 and BESCOM 1912 first, in Kannada because Kannada had been chosen.
- Telegram's command menu lists exactly the 9 requested commands and descriptions.
- Database: 35 messages in, each processed once. 38 replies sent, none failed. No draft left. Language `kn`, chosen.

**Found and fixed during the real-chat test**

- "an electric wire has fallen on the road" was taken as a place name. A street name now needs a real name before the street word (`MG Road`, `5th Cross`). A test covers it.
- The Kannada status card showed the ward in English. It now uses the ward's Kannada name. A test covers it.

**Helpline sources** (`helplines.py`, checked 14-12-2026)

| Number | Source | Note |
| :--- | :--- | :--- |
| 112 | ksp.karnataka.gov.in | |
| 108, 1091, 1098 | bangalorerural.nic.in helpline page | The Bengaluru Urban district page (2019) gives 102 for ambulance |
| 1533 (GBA) | GBA's post on X, seen only in search results | The post itself could not be opened |
| 1916 (BWSSB) | bwssb.karnataka.gov.in, seen in search results of its home page | |
| 1912 (BESCOM) | chitradurga.nic.in helpline page, updated 28-05-2019 | Old page |
| 080-25589112 (KSPCB) | kspcb.karnataka.gov.in | |

BTP 1073, Sakala 1902 and Fire 101 could not be confirmed on an official page, so the bot no longer gives them. 1073 is still in the agency data and on the web portal.

**Not checked:** photos, videos, voice notes and the phone's location button on the real bot (covered by tests with a fake Telegram), a second Telegram account, the "Older" page with more than 8 complaints, a resolved complaint's photo and reopen buttons on the real bot, the status-updates question (this citizen had already turned updates on), and a Kannada speaker's review of the wording.

## TG-02B Telegram infrastructure (2026-12-14)

| Check | Result |
| :--- | :--- |
| `pytest` | 81 passed, 0 skipped (64 before, 17 added) |
| `ruff check .`, `mypy .` | Clean, 112 files |
| `node --check`, `npm run typecheck`, `lint`, `format:check` | Pass |
| `run.py --check`, `docker compose config -q` | Pass |
| Migration `0016` on a restored copy of the live database | Up, down and up again |
| Bot token | Only in `.env`. Not in Git history, where no token-shaped text was found |

**With the real bot `@CivicHelpBengaluruBot`, from one Telegram account**

- `getMe` matched the token. `/help` was saved, processed and answered within a second, and its content was erased.
- Two messages were sent while the app was off. A test program saved them, confirmed them to Telegram and was killed while processing the first. After the app started, both were answered once, in order.
- A button press was answered.
- A second server started with the same token did not connect to the bot.
- The new picture and description show in Telegram. A second branding run changed nothing.
- The officer dashboard showed the bot connected, with nothing waiting or failed.

**Automated evidence** is in [test_telegram_infrastructure.py](../backend/tests/test_telegram_infrastructure.py), against a fake Telegram server.

- If saving fails, the polling position does not move and the webhook answers `503`.
- The same update is saved once for each bot. Four workers process 12 updates exactly once.
- One citizen's failing message does not delay another citizen. After 5 attempts the citizen is told, and the message can be queued again.
- `429` pauses every reply for the requested time. An undelivered reply can be recovered, and an uncertain one is never repeated.
- The webhook refuses a missing or wrong secret, a body over 1 MB and invalid content, and is `404` in polling mode.
- When a server's database connection is cut, the other server gets the lock.

**Not checked:** messages from a second, independent Telegram account, webhook mode with real Telegram deliveries (it needs a public HTTPS address), a real `429`, the Docker containers, and a Kannada speaker's review of the profile text.

## TG-03 complaint rules (2026-12-14)

| Check | Result |
| :--- | :--- |
| `pytest` | 64 passed, 0 skipped (57 before, 7 added) |
| `ruff check .`, `mypy .` | Clean, 104 files |
| `node --check` on all portal scripts | Pass |
| `npm run typecheck`, `lint`, `format:check` | Pass |
| `run.py --check`, `docker compose config -q` | Pass |
| Migration `0015` on a restored copy of the live database | Up, down and up again |
| Live database after `0015` | 7 complaints, 10 history rows, audit log of 31 events valid |

**Automated evidence** is in [test_grievance_workflow.py](../backend/tests/test_grievance_workflow.py).

- All 110 possible changes between the 11 statuses were requested. Only those in the [table](LLD.md#2-grievance-status-rules) succeeded. The rest got `400`, or `403` for an officer trying to reopen, and the status stayed the same.
- A rejection without a real reason is refused. With one, the citizen receives the reason in Telegram and in the English and Kannada notifications.
- A department officer cannot reject or escalate. A field worker cannot resolve, or return work from verification.
- The web and Telegram gave the same answers for every wrong status, after 7 days, on a third attempt, and when reopening was allowed. A citizen cannot reopen another citizen's complaint.
- On PostgreSQL, two reopenings at the same moment leave one success and one refusal. The app user can neither change nor delete history, and a citizen sees only their own.

Four existing test files skipped steps that are now required, so their status changes follow the new order.

**In the browser, with a separate test database.** A supervisor saw only `Triaged` and `Escalated` for a new complaint. A short rejection reason was refused. The complaint was taken to `Resolved`, and a note containing HTML showed as plain text. The citizen then saw the history in English and Kannada and reopened the complaint from the tracking page.

**In the running app, read only.** All 7 complaints opened with the right choices and history. Two older changes show "Time not recorded", because nothing recorded them. Telegram was connected.

**Not checked:** reopening and officer notes in a real Telegram chat (tested only against a fake Telegram server), a Kannada speaker's review of the new wording, and CI.

## TG-02 security fixes (2026-12-14)

| Check | Result |
| :--- | :--- |
| `pytest` | 57 passed, 0 skipped (47 before, 10 added) |
| `ruff check .`, `mypy .` | Clean, 101 files |
| `node --check` on all portal scripts | Pass |
| `npm run typecheck`, `lint`, `format:check`, `build:web` | Pass |
| `run.py --check`, `docker compose config -q` | Pass |
| Live audit log | 31 events, all valid |
| Live grievances | 7, unchanged. The database stays on `0014` |

**Automated evidence** is in [test_security_hardening.py](../backend/tests/test_security_hardening.py).

- Four sign-in attempts with four faked addresses: the fourth gets `429`.
- A change to any of eight audit columns, or a deleted row, is detected at the right event.
- Eight writers adding 40 events at once on PostgreSQL leave one valid chain. With the lock removed, the same test fails.
- `/docs`, `/redoc` and `/openapi.json` return `404` in staging.

**In the browser, with a separate test database.** A complaint title containing an image tag and a script was filed.

- With the old portal script, the tags became page elements. The new page policy stopped them from running.
- With the new script, the same title shows as plain text on the dashboard, My Grievances and Notifications.
- A photo with a location filled in the coordinates and contacted no outside site. **Find address** then returned a Koramangala address. The form was submitted successfully.

**In the running app.** The officer dashboard listed 7 complaints, with Telegram connected. The photo, audio and conversation for `CP-BLR-2026-00129` loaded under the new policy. Both Next.js apps sent their policy headers.

**Not checked:** the Docker containers with the new network and Nginx rules, uploaded video and PDF files opened in their own tab, **Use My Location** on a real device, and a new Telegram message.

## TG-01 audit and WhatsApp removal (2026-12-14)

**Method.** The behaviour WhatsApp and Telegram shared was first written as Telegram tests and run against the old code (22 passed). Only then was WhatsApp removed. The same tests caught one mistake during the removal: draft text was no longer saved. It was fixed.

| Check | Before | After |
| :--- | :--- | :--- |
| `pytest` | 63 passed, 0 skipped | 47 passed, 0 skipped |
| `ruff check .`, `mypy .` | Clean, 109 files | Clean, 100 files |
| `node --check` on portal scripts | Pass | Pass |
| `npm run typecheck`, `lint`, `format:check` | Pass | Pass |
| `run.py --check`, `docker compose config -q` | Pass | Pass |
| Database rows: grievances, sessions, attachments | 7, 4, 8 | 7, 4, 8 |

26 tests were removed with the WhatsApp files. 11 were added: [test_grievance_channels.py](../backend/tests/test_grievance_channels.py) (9), [test_media_and_ai.py](../backend/tests/test_media_and_ai.py) (1) and one settings test. One Telegram test about WhatsApp sending limits was dropped.

**New evidence**

- The same complaint by web and by Telegram gets the same category, priority, agency, ward, status and deadline length. Both appear in one officer list, and one endpoint updates both.
- Old WhatsApp records can be read. Replies are refused with `409`, and status changes send nothing.
- `/api/v1/webhooks/whatsapp` and `/api/v1/simulator/whatsapp/sessions` return `404`.

**Running app.** The bot reconnected as `@CivicHelpBengaluruBot`. The officer dashboard listed 5 web and 2 Telegram complaints, with the photo, audio, transcript and reply box for `CP-BLR-2026-00129`. A **Track Ticket** button sent before the change was tapped in the real chat, and the bot answered with the correct status.

**Not checked:** how the Mermaid diagrams render, `npm run build:web`, a Python package scan (`pip_audit` is not installed), and CI. On the real bot: a phone map pin, a recorded voice note, spoken Kannada, video and documents.

## CH-03 Telegram channel (2026-12-14)

**Real bot** (`@CivicHelpBengaluruBot`, Telegram Web, local PostgreSQL):

- Consent, a text complaint, Cancel, pasted coordinates and confirmation worked. `CP-BLR-2026-00128` was stored as `telegram`, Street Lights, Ward 3 Vasanth Nagar. All 8 bot replies up to the receipt were accepted by Telegram.
- Defect found and fixed: with a real token in `.env`, the test suite started the real bot and hung. `tests/conftest.py` now blanks the token.
- The complaint appeared on the officer dashboard with a Telegram badge. An officer reply and an "In Progress" update sent from there both arrived in the real Telegram chat.
- Photo and recording: a drawn test photo and a 2-second computer-voice recording in English were sent as files from Telegram Web, followed by pasted coordinates. The recording was transcribed on this Mac as "Test. Large pothole on the road." and classified as Roads & Potholes, High. `CP-BLR-2026-00129` was stored with both attachments, and Telegram accepted the receipt.
- The officer dashboard loaded the photo and the audio player (2.2 seconds) and showed the transcript.
- Limit of that test: the photo carried no EXIF data, so EXIF removal is covered only by the automated test.
- Defect found and fixed: this complaint had no typed text, so the dashboard showed "Original text unavailable". It now shows the transcript, labelled as an automatic transcript. Tracking messages typed after the receipt are no longer candidates for the original complaint. In the browser, `00129` showed the transcript and `00128` still showed its typed text.

**Fake Bot API** (everything below):

- `pytest`: 63 passed, 12 subtests passed. 13 are in `test_telegram_channel.py`: consent, photo with EXIF removal, map pin, confirmation, repeated updates, groups ignored, throttling, uncertain sends, opt-in status updates, channel separation, token secrecy, voice-only complaints, and the officer API.
- `ruff`, `mypy` (109 files), `node --check`, `docker compose config -q` and `run.py --check` passed.
- Migration `0014` ran up, down and up on a copy of the local PostgreSQL database, and then up on `civicpulse` after a backup. 5 grievances and 58 messages were unchanged.
- Browser, with the real server on the PostgreSQL copy: the complaint appeared with a Telegram badge and ward. HTML in the complaint showed as text. An officer reply and an "In Progress" update reached the fake Telegram.
- Defect found and fixed: the development rules accepted "near the bus stop" as a location and guessed an agency. Telegram now always needs a map pin inside one ward.
- Not tested on the real bot: a voice note recorded with the microphone button, Kannada speech, video, documents, and the location pin and button on a phone.

## CH-02 free-tier sending and recovery (2026-12-14)

- Backend suite: 49 tests passed, including live local PostgreSQL tests. Ruff, mypy (99 files), `run.py --check`, Compose configuration and dashboard JavaScript syntax passed.
- New tests with mocked Meta responses cover an ordinary account replying up to the monthly cap, month rollover in India time, eight Graph error cases, `Retry-After`, a 1 MB signed webhook, a rejected oversized webhook, ignored reactions, unsupported message types, spaced retries, payload retention, preflight warnings and blocks, recovery after Meta is unreachable, and refusal to report connectivity without a delivered reply.
- Migration `0013` ran up, down and up on a PostgreSQL copy, and then on the local database after a backup. Five grievances and 58 messages were unchanged.
- Browser, on the PostgreSQL copy: simulated complaint `CP-BLR-2026-00104` appeared in the officer dashboard without a manual refresh. In Cloud API mode with dummy credentials the dashboard showed "Public round trip not verified" and "Replies this month 1 of 950".
- Not tested: live Meta calls, Tailscale Funnel, the operator commands against Meta, and production staff sign-in. No live message was sent.

## CH-02 production integration verification

- Applied `0012_whatsapp_production_queue` to the local simulator database after a checksum-verified PostgreSQL backup. The grievance count remained five.
- Forty backend tests and six isolated PostgreSQL scenarios passed. A focused rerun of all eight Cloud API tests passed, including duplicate envelope rejection before queueing, foreign account filtering, the queued confirmation preview, bounded retry scheduling, and mocked Meta preflight rejection for a sandbox sender, a different token holder, and unverifiable pricing.
- Ruff, mypy, and Compose configuration checks passed. The local preflight exited with production activation disabled. No live Meta message was sent and production connectivity remains unverified.

## Simulator browser retest (2026-12-13)

- Signed in with a synthetic MFA-enabled officer account in the existing dashboard. Submitted a simulated pothole complaint and Bengaluru pin. The citizen's case list was empty before confirmation.
- After confirmation, the simulator returned `CP-BLR-2026-00004` with status `Submitted`. Chromium showed the case automatically after 14.1 seconds with the WhatsApp filter selected.
- Sent an authorized officer reply in the dashboard and observed `read` in the citizen's simulated conversation. Updated the case to `Resolved`, approved a test photo with Kannada and English summaries, and retrieved the actual status and approved photo from the simulator by case reference.
- Seventeen focused automated tests and six isolated PostgreSQL scenarios passed. Tests covered duplicate callbacks, authorization, and recovery. No live Meta messages were sent.

## CH-01 production WhatsApp integration (2026-12-13)

| Check | Observed result |
| --- | --- |
| Local PostgreSQL upgrade and recovery | Applied `0011_whatsapp_business_user_id`. The existing database retained five grievances. The checksum-verified pre-upgrade dump restored in an isolated PostgreSQL database at `0010_whatsapp_dashboard_replies` with five grievances. |
| Production-style ingestion | The mocked Meta webhook accepted a business-scoped ID without a phone number, skipped a message without sender identity, and withheld evidence intake until privacy acceptance. A pin outside Bengaluru could not create a complaint. An Ashokanagar pin resolved in PostGIS and required citizen confirmation. |
| Acknowledgment and recovery | A separate database connection observed the grievance and queued receipt at commit. The queued dispatch was tested with a pre-send retry and an interrupted claim. A signed billable delivery callback blocked subsequent outbound sends. |
| Local Whisper | The local `whisper.cpp:ggml-large-v3-turbo-q5_0` model transcribed a Kannada recording and an English recording. In simulator intake, the Kannada road complaint produced a `kn` transcript. Grievance and attachment counts stayed at zero before confirmation. The confirmed grievance owned the transcript attachment. |
| Portal and live Meta scope | The earlier simulator browser walkthrough below covers the existing CivicPulse dashboard. The separate CivicHelp Admin and Municipal Portal sources and live Meta delivery remain unverified. No live Meta messages were sent. |

## WhatsApp dashboard walkthrough (2026-12-13)

1. In the browser agent, sign in as an isolated PostgreSQL test officer and select WhatsApp in the existing intake filter. The queue starts at zero.
2. In the simulator, send the test pothole complaint and select **Confirm & Submit**. At 11:10:20 IST, the simulator acknowledged `CP-BLR-2026-00001`. The open dashboard displayed the new row and WhatsApp badge after 15.0 seconds. The filter stayed selected and no refresh button or dashboard entry was used.
3. Open **View Details**. Verify the masked test number, the original complaint, and the linked receipt with read and delivery times. The evidence panel remains available for photos, GPS pins, and transcripts.
4. Send the test reply from the officer panel. At 11:10:57 IST, both the panel and the simulator thread showed the reply, with read status in the panel. The authorization and recovery tests also covered a citizen and an out-of-scope officer being denied, repeat reply identifiers returning one result, a failed attempt followed by an explicit successful retry, signed webhook deduplication, and late delivery callbacks.
5. Review the four browser captures `whatsapp-dashboard-before.jpg`, `whatsapp-dashboard-auto-intake.jpg`, `whatsapp-dashboard-officer-reply.jpg`, and `whatsapp-dashboard-simulator-receipt.jpg`. They contain only synthetic verification data.

The local PostgreSQL database was upgraded to `0010_whatsapp_dashboard_replies` after a checksum-verified backup. The existing count remained five grievances. The backend regression suite passed 37 tests and four additional scenarios passed against isolated PostgreSQL databases. Ruff, mypy, JavaScript syntax, and Compose configuration checks passed. Live Meta remains unverified. The checkout was in simulator mode with no Meta account credentials.

---

## WhatsApp acknowledgment, tracking, and resolution approval (2026-12-13)


### Live PostgreSQL verification

- Migrated the existing `civicpulse` database on PostgreSQL 16.16 from `0008_multimodal_evidence` to `0009_whatsapp_free_tracking`. Verified the four new columns, the SHA-256 checksum of the pre-migration backup, and the unchanged count of five existing grievances.
- Four simulator scenarios passed on isolated PostgreSQL databases, covering committed acknowledgement, bilingual owner-scoped tracking, authorized proof approval and download, and on-demand tracking after opt-out. The focused simulator and Cloud API mock suites also passed all 11 tests.
- Corrected the simulator to use the existing authenticated media download route for approved photos. Verified that the authorized download returns the image bytes and an unauthenticated request receives HTTP 401. Chromium rendered the approved photo from the PostgreSQL-backed simulator.
- The checked-out instance uses the simulator and has no Meta credentials configured. No live messages were sent.

### Earlier offline verification

| Check | Observed result |
| :--- | :--- |
| Backend suite and migration | 37 passed and 2 skipped. The SQLite migration round trip and PostgreSQL offline SQL check passed. Live PostgreSQL was unavailable. |
| Acknowledgment and tracking | A separate database connection observed the committed case before the Cloud API mock received its receipt. Natural English and Kannada requests returned current status, and a different citizen's reference returned no case details. |
| Officer updates and evidence | The existing authorized status route sent an opted-in Kannada update. The approval endpoint rejected an unauthenticated upload, then published an officer-approved photo and bilingual summaries. After opt-out, the citizen could still request status on demand. |
| FREE_ONLY delivery | Mocked Meta requests verified template, stale-window, wrong-recipient and nonexempt blocking. A verified exempt account could send a service reply and upload the approved image, then send the provider media ID. Live Meta sends were not performed. |
| Chromium and static checks | The existing officer dashboard submitted the bilingual approval form and displayed the on-demand result with a mocked API. Ruff, mypy, browser script syntax, and Compose configuration checks passed. |

---

## WhatsApp multimodal evidence intake (2026-12-13)

| Check | Observed result |
| :--- | :--- |
| Backend suite | `python3 -m pytest -q --tb=short` reported 37 passed and 2 skipped. The live PostgreSQL server was unavailable. |
| Signed Cloud API and media | Mocked Meta sends used distinct outbound IDs. The inbox acknowledged signed delivery, processed duplicate delivery once, rejected malformed media, and kept bearer credentials off a foreign redirect. |
| Confirmation and evidence | The GPS-first simulator flow kept grievances and attachment rows empty until confirmation, rejected a stale preview, then linked the photo, voice note and transcript, video, GPS point, and source messages to one ticket. A duplicate complaint added one new attachment to the original open ticket after confirmation. |
| Local speech and classification | Quantized multilingual Whisper Turbo transcribed a human Kannada [FLEURS](https://huggingface.co/datasets/google/fleurs) recording and an English sample. A synthesized Kannada OGG complaint went through the real local model, received the Roads classification, and saved its Kannada transcript only after confirmation. |
| Chromium walkthrough | The existing citizen tracking page rendered the confirmed GPS coordinates, loaded the image, and loaded audio and video playback metadata. This used an isolated test API and browser with test authentication. |
| Static and config checks | Ruff, mypy, both legacy JS syntax checks, and Docker Compose configuration passed. |

Live Meta handset traffic was outside this offline verification.

---

## WhatsApp Grievance Pipeline, Bilingual Slot Extraction & Dashboard Integration (2026-12-11)

| Check | Command | Observed Result |
| :--- | :--- | :--- |
| Full Backend, Security & WhatsApp Grievance Pipeline Suite | `cd backend && python3 -m pytest -v` | `33 passed in 26.24s` (incl. `test_whatsapp_grievance_pipeline.py` 2/2: direct EN/KN free-text grievance understanding without menu navigation, ambiguous/missing location clarification, GPS-first missing issue description prompt, `Edit Location`, explicit `Confirm & Submit` / `"Yes"` / `"ಸರಿ"` confirmation, `CP-BLR-...` registration in unified `grievances` table via shared `create_grievance_record`, duplicate registration prevention (`duplicate_prevented=True`), web `/grievances/submit` (`source_channel="web"`) preservation, `gba_admin` dashboard visibility + `NORTH` cross-corp `403` isolation + bilingual status notification push; plus all prior 31 Tasks 01–07 + Cloud API tests) |
| Backend Linter & Type Check | `cd backend && python3 -m ruff check . && python3 -m mypy .` | `All checks passed!`; `Success: no issues found in 80 source files` |
| Live Alembic Schema Migration (`0007`) | `ALEMBIC_DATABASE_URL=... python3 -m alembic upgrade head` | Upgraded PostgreSQL `civicpulse` cleanly `0006_whatsapp_encrypted_phone -> 0007_grievance_source_dedup` (`source_channel`, `intake_dedup_hash`, check constraint & indexes) |
| Legacy Officer Dashboard & Repo Checks | `node --check frontend/js/officer-dashboard.js && python3 run.py --check && docker compose config -q && npm run typecheck && npm run lint && npm run build:web && npm run format:check` | Exit code `0` across all checks (`citizen-web` & `gov-web` builds, TypeScript, ESLint, Prettier, Docker Compose, config validator) |
| Live Headless Chromium E2E (`Simulator` -> `Officer Dashboard`) | `verify_whatsapp_pipeline_ui.py` (`127.0.0.1:5500/pages/whatsapp-simulator.html` -> `officer-login.html` -> `officer-dashboard.html`) | `PLAYWRIGHT_E2E_OK`: multi-turn EN complaint (`Location Needed` -> `Indiranagar 100ft Road` -> `Confirm Grievance` card -> `Confirm & Submit` -> `CP-BLR-2026-00085`), followed by MFA login into existing `officer-dashboard.html`, confirming automatic row display with green `WhatsApp` badge, working `#sourceFilter`, and `View Details` modal (`Tracking Reference`, `Intake Source`) with `unexpected_console_errors=0`, `page_errors=0`, `server_5xx=0` |

---

## Official Meta WhatsApp Cloud API & Cloudflare Tunnel Integration (2026-12-11)

| Check | Command | Observed Result |
| :--- | :--- | :--- |
| Full Backend & Mocked Cloud API Suite | `cd backend && python3 -m pytest -v` | `31 passed in 54.97s` (incl. `test_whatsapp_cloud_api.py` 3/3: fail-closed `WHATSAPP_MODE=cloud_api` + `WHATSAPP_APP_SECRET` alias guards, `httpx.MockTransport` Graph API `v22.0` outbound `text`/`interactive`/`hello_world` template send + `wamid` persistence + `#131030` error capture, Meta `media.id` lookup + binary download + Base64/Hex SHA-256 verification -> real `Grievance` & `Attachment`, duplicate `wa_message_id` `0`-reply idempotency, Fernet `phone_encrypted` decrypt roundtrip for async officer status pushes; plus Alembic `0006` upgrade/downgrade/reupgrade in `test_database_migrations_rls.py` and all prior Tasks 01–07 suites) |
| Backend Linter & Type Check | `cd backend && python3 -m ruff check . && python3 -m mypy .` | `All checks passed!`; `Success: no issues found in 77 source files` |
| Cloud API Config CLI Check | `cd backend && python3 scripts/verify_whatsapp_cloud_api.py --check-config` | `WhatsApp Config` verified cleanly (development `simulator` default active cleanly until real Meta credentials added) |
| Live Alembic Schema & HTTP Endpoint Check | `ALEMBIC_DATABASE_URL=... alembic upgrade head` + live `127.0.0.1:8001` probes | Upgraded cleanly to `0006_whatsapp_encrypted_phone`; live `/readyz` -> `200` (`postgresql`, `official_wards=369`); `GET /api/v1/webhooks/whatsapp` challenge -> `200 check_ok` |
| JS, Config, Monorepo TS/Lint/Build/Format & Docker | `node --check`, `run.py --check`, `npm run typecheck/lint/build:web/format:check`, `docker compose config -q` | All exited `0` (`DOCKER_COMPOSE_OK`) |
| Live Meta Recipient & Cloudflare Tunnel Connectivity | Pending Host Tooling & Meta Credentials | Not executed yet in sandbox (`cloudflared` binary not yet installed, `/dev/disk3s5` has `664 MiB` free, and Meta test credentials not yet placed in `.env`); setup guide provided in the Cloud API guide (removed in TG-01) |

---

## Task 07 — Complete Local WhatsApp Simulator, Messaging Adapter & Bilingual Conversation Bridge (2026-12-11)

| Check | Command | Observed Result |
| :--- | :--- | :--- |
| Full Backend, Security & WhatsApp Simulator Suite | `cd backend && python3 -m pytest -v` | `28 passed in 42.24s` (incl. `test_whatsapp_simulator.py` 4/4: Meta hub challenge + `X-Hub-Signature-256` HMAC rejection + zero outbound HTTP calls, bilingual EN/KN intake across text/button/list/image/synthesized-WAV-audio/PDF-document/GPS-location -> Ashokanagar Ward 25 -> real `CP-BLR-...` grievance + 3 `Attachment` rows + `AiEvaluation` + `Notification` + `AuditEvent` + tracking + officer push + citizen `Reopen`/`Appeal`, duplicate `wa_message_id` replay idempotency, webhook `502 -> 200 -> duplicate` retry burst, delayed delivery timer & status callbacks, provider `#131026` failure + recovery retry, interrupted conversation draft preservation/resume, and `APP_ENV=production` `404` checks, plus Alembic `0005` upgrade/downgrade/reupgrade in `test_database_migrations_rls.py` and live PostgreSQL tests) |
| Backend Linter | `cd backend && python3 -m ruff check .` | `All checks passed!` |
| Backend Type Check | `cd backend && python3 -m mypy .` | `Success: no issues found in 73 source files` |
| Legacy & Simulator JS Syntax | `node --check frontend/js/app.js && node --check frontend/js/officer-dashboard.js && node --check frontend/js/whatsapp-simulator.js` | Exit code `0` |
| Config / Env Validator | `python3 run.py --check` | `Config OK \| app=CivicPulse Bengaluru env=development api=127.0.0.1:8001 legacy_web=5500 ai_sample=water/Critical` |
| Monorepo TS Typecheck, Lint, Build & Format | `npm run typecheck && npm run lint && npm run build:web && npm run format:check` | Passed cleanly across all 4 TS workspaces (`citizen-web`, `gov-web`, `contracts`, `design-tokens`), Next.js production builds (`103 kB`), ESLint & Prettier |
| Docker Compose Config | `docker compose config -q` | Exit code `0` (`DOCKER_COMPOSE_OK`) |
| Live PostgreSQL Schema & WhatsApp Tables | `ALEMBIC_DATABASE_URL=... alembic upgrade head` + live query on `whatsapp_sessions/messages/webhook_events` | Upgraded cleanly to `0005_whatsapp_simulator`; verified real PostgreSQL rows across `inbound` (`text`, `interactive_button`, `interactive_list`, `image`, `audio`, `document`, `location`), `outbound` (`read`, `failed`), and `whatsapp_webhook_events` (`processed`, `duplicate_ignored`, `provider_failure`, `transient_webhook_error`) |
| Live Playwright Chromium E2E (`Simulator UI`) | `python3 verify_task07_playwright.py` (`127.0.0.1:8001/simulator/whatsapp`, `127.0.0.1:5500/pages/whatsapp-simulator.html`, `127.0.0.1:5500/pages/login.html`) | `ALL_TASK07_PLAYWRIGHT_CHECKS_OK`: verified `SIMULATOR ENVIRONMENT · NOT PRODUCTION` banner, resident thread creation (`+91 ••••• 9887`), Kannada button/list navigation, sample photo + synthesized `.wav` voice + document + MG Road location pin (`ಅಶೋಕನಗರ`) -> real DB `CP-BLR-2026-00055` receipt, live Officer status push notification, Payload JSON inspector + duplicate replay, Retry Burst (`502 -> 200`), Fail-Next-Send `#131026` + Retry recovery (`page_errors=0`, `console_errors=0`, `server_5xx=0`) |

---

## Task 06 — Monorepo Scope Realignment & Verified GBA / 5-Corp / Ward / Agency Registry (2026-12-11)

| Check | Command | Observed Result |
| :--- | :--- | :--- |
| Full Backend & Jurisdiction Suite | `cd backend && python3 -m pytest -v` | `24 passed in 36.59s` (incl. `test_jurisdictions.py` 3/3: SHA-256 `manifest.json` verify & tamper rejection, idempotent `369`-ward sync across `WEST=112, NORTH=72, SOUTH=72, CENTRAL=63, EAST=50`, `/api/v1/jurisdictions/{corporations,wards,agencies}`, Kannada `q=ವಿನಾಯಕ` search, and `/readyz` `jurisdiction_data=ok`, plus all Tasks 01–05 suites & live PostgreSQL tests) |
| Backend Linter | `cd backend && python3 -m ruff check .` | `All checks passed!` |
| Backend Type Check | `cd backend && python3 -m mypy .` | `Success: no issues found in 62 source files` |
| Legacy JS Syntax | `node --check frontend/js/app.js && node --check frontend/js/officer-dashboard.js` | Exit code `0` |
| Config / Env Validator | `python3 run.py --check` | `Config OK \| app=CivicPulse Bengaluru env=development api=127.0.0.1:8001 legacy_web=5500 ai_sample=water/Critical` |
| Monorepo TS Typecheck, Lint, Build & Format | `npm run typecheck && npm run lint && npm run build:web && npm run format:check` | Passed cleanly across `@civicpulse/citizen-web`, `@civicpulse/gov-web`, `@civicpulse/contracts`, `@civicpulse/design-tokens` after retiring `apps/mobile` (`All matched files use Prettier code style!`) |
| Docker Compose Config | `docker compose config -q` | Exit code `0` (`DOCKER_COMPOSE_OK`) |
| Live PostgreSQL & PostGIS Verification | Live `uvicorn` startup + `ST_Contains(w.geom, ST_SetSRID(ST_MakePoint(77.5946, 12.9716), 4326))` | `PG corp summary: CENTRAL=63, EAST=50, NORTH=72, SOUTH=72, WEST=112` (all `SRID=4326`, `with_geom=official`); point `(77.5946, 12.9716)` resolved to `('CENTRAL', 25, 'Ashokanagar', 'ಅಶೋಕನಗರ', 'ST_MultiPolygon')` |
| Live HTTP Endpoint Probes | `curl`/`urllib` (`127.0.0.1:8001`) on `/readyz`, `/api/v1/jurisdictions/corporations`, `/wards`, Kannada `/wards?q=ವಿನಾಯಕ`, `/agencies` | All `200 OK`; `/readyz` -> `jurisdiction_data="ok", official_wards=369, database_dialect="postgresql"`; `/corporations` -> `total_official_wards=369, total_ingested_wards=369`; `/agencies` -> 7 agencies (`GBA_CORP`, `BWSSB`, `BESCOM`, `BDA`, `BTP`, `KSPCB`, `SAKALA`) |
| Live Playwright Chromium Verification | `python3 verify_task06_playwright.py` (`127.0.0.1:8001/docs`, `127.0.0.1:5500/pages/login.html`, `127.0.0.1:5500/pages/officer-login.html`) | `ALL_PLAYWRIGHT_CHECKS_OK`: Swagger `Try it out` -> `Execute` on `GET /api/v1/jurisdictions/corporations` rendered `"total_ingested_wards": 369` cleanly; `page_errors=[]`, `server_5xx=[]` across Swagger and login portals |

---

## Task 05 — Standards-Based OIDC Identity, Admin MFA, Officer Onboarding, RBAC, Sessions & Zero Demo Credentials (2026-12-11)

| Check | Command | Observed Result |
| :--- | :--- | :--- |
| Full Backend & Security Suite | `cd backend && python3 -m pytest -v` | `21 passed in 34.66s` (`test_api.py` 2/2, `test_core_infrastructure.py` 5/5, `test_database_migrations_rls.py` 5/5 including Alembic `0004` upgrade/downgrade/reupgrade, `test_identity_rbac.py` 7/7 covering OIDC Discovery/JWKS/PKCE/tamper/external-RP tests, password policy + rate-limit + 5-strike lockout, admin MFA enrollment/challenge/backup codes, cookie/CSRF/refresh-reuse/recovery/revocation, officer onboarding + privilege-escalation/cross-citizen/cross-ward/cross-corp authorization matrix, and zero-prod-demo enforcement, plus `test_postgres_live.py` 2/2) |
| Backend Linter | `cd backend && python3 -m ruff check .` | `All checks passed!` |
| Backend Type Check | `cd backend && python3 -m mypy .` | `Success: no issues found in 58 source files` |
| Legacy JS Syntax | `node --check frontend/js/app.js && node --check frontend/js/officer-dashboard.js` | Exit code `0` |
| Config / Env Validator | `python3 run.py --check` | `Config OK \| app=CivicPulse Bengaluru env=development api=127.0.0.1:8001 legacy_web=5500 ai_sample=water/Critical` |
| Monorepo TS Typecheck | `npm run typecheck` | Passed cleanly across `@civicpulse/citizen-web`, `@civicpulse/gov-web`, `@civicpulse/mobile`, `@civicpulse/contracts`, `@civicpulse/design-tokens` |
| Docker Compose Config | `docker compose config -q` | Exit code `0` (`DOCKER_COMPOSE_OK`, including optional `keycloak` `oidc` profile) |
| Live Alembic Schema | `ALEMBIC_DATABASE_URL=postgresql+psycopg://... alembic current` | `0004_oidc_identity_rbac_mfa (head)` |
| Live PostgreSQL HTTP Probes | `curl --noproxy 127.0.0.1,localhost` (`/readyz`, `/.well-known/openid-configuration`, `/grievances/my/1`, `/api/v1/admin/officers`, dead demo login) | `/readyz` -> `database_dialect="postgresql"`; Discovery -> `RS256` / `S256`; unauth `/grievances/my/1` -> `401`; unauth `/api/v1/admin/officers` -> `401`; legacy `@smartgrievance.gov` login -> `401` (`active_demo_cit=0, active_demo_off=0`) |
| Live Playwright E2E (Cookie/CSRF/MFA) | `python3 verify_task05_playwright.py` against `127.0.0.1:5500` & `127.0.0.1:8001` | `citizen_cards=1, officer_admin_rows=4, cp_access_httponly=true, cp_refresh_httponly=true, citizen_ls_has_access_token=false, officer_ls_has_access_token=false, mfa_challenge_verified=true, page_errors=0, unexpected_http=[]` (Headless Playwright Chromium; Chrome DevTools MCP could not attach locally because Chrome was not running with `DevToolsActivePort`) |

---

## Task 04 — PostgreSQL + PostGIS + pgvector, Alembic Migrations, RLS, Runtime Cutover & Backup (2026-12-11)

| Check | Command | Observed Result |
| :--- | :--- | :--- |
| Full Backend Suite | `cd backend && python3 -m pytest -v` | `13 passed in 10.94s` (`test_api.py` 2/2, `test_core_infrastructure.py` 4/4, `test_database_migrations_rls.py` 5/5, `test_postgres_live.py` 2/2 verifying PostGIS `ST_Distance`, pgvector `<=>`, and live `NOBYPASSRLS` cross-org isolation under `civicpulse_app`) |
| Backend Linter | `cd backend && python3 -m ruff check .` | `All checks passed!` |
| Backend Type Check | `cd backend && python3 -m mypy .` | `Success: no issues found in 45 source files` |
| Config / Env Validator | `python3 run.py --check` | `Config OK \| app=CivicPulse Bengaluru env=development api=127.0.0.1:8001 legacy_web=5500 ai_sample=water/Critical` |
| Live Alembic Migrations | `ALEMBIC_DATABASE_URL=postgresql+psycopg://...@127.0.0.1:5432/civicpulse python3 -m alembic upgrade head` | Upgraded cleanly through `0003_legacy_under_review` (`alembic_version=0003_legacy_under_review`) |
| Legacy SQLite Cutover | `python3 -m app.db.migrate_legacy --source backend/grievance.db --target postgresql+psycopg://...` | Migrated `{citizens: 1, officers: 6, grievances: 3, attachments: 0, notifications: 3}` + baseline orgs (`9`), SLA policies (`36`), RBAC permissions (`13`), retention policies (`4`), and chained `AuditEvent` |
| Live Backup & Restore | `bash infra/scripts/backup_pg.sh ... && <insert canary> && bash infra/scripts/restore_pg.sh <dump>` | SHA-256 `OK`, `canary_before=1`, `canary_after=0`, `restored_grievances=3`, `alembic_rev=0003_legacy_under_review` |
| Live Readiness Probe | `curl --noproxy 127.0.0.1,localhost -sS http://127.0.0.1:8001/readyz` (+ `/api/v1/readyz`) | `{"status":"ready","database":"ok","database_dialect":"postgresql","ml_model":"loaded"}` |
| Live Playwright E2E (PostgreSQL Runtime) | `python3 verify_task04_playwright.py` against `127.0.0.1:5500` & `127.0.0.1:8001` | `recent_cards=3, cards=3, notifications=3, tracked_title="Burst water pipe near school gate" (In Progress), ai_banner="AI detected category: Water Supply", officer_admin_rows=3, officer_bwssb_rows=1, modal_button="Update Status", page_errors=0, api_failures=[]` (Headless Playwright Chromium; Chrome DevTools MCP could not attach locally because Chrome was not running with `DevToolsActivePort`) |

---

## Task 03 — Monorepo Workspace, Modular FastAPI, CI & Build Gate (2026-12-11)

| Check | Command | Observed Result |
| :--- | :--- | :--- |
| One-Command Env Validator | `python3 run.py --check` | `Config OK \| app=CivicPulse Bengaluru env=development api=127.0.0.1:8001 legacy_web=5500 ai_sample=water/Critical` |
| Backend Tests | `cd backend && python3 -m pytest -v` | `6 passed in 8.97s` (`test_api.py` 2/2 + `test_core_infrastructure.py` 4/4) |
| Backend Linter | `cd backend && ruff check .` | `All checks passed!` |
| Backend Type Check | `cd backend && mypy .` | `Success: no issues found in 26 source files` |
| AI Worker Health | `cd backend && python3 -m workers.ai_worker health` | `{"status": "ok", "sample_category": "water", "sample_priority": "Critical"}` |
| Legacy JS Syntax | `node --check frontend/js/app.js && node --check frontend/js/officer-dashboard.js` | Exit code `0` |
| TS Workspace Typechecks | `npm run typecheck` | Passed across `@civicpulse/citizen-web`, `@civicpulse/gov-web`, `@civicpulse/mobile`, `@civicpulse/contracts`, `@civicpulse/design-tokens` |
| Monorepo ESLint & Prettier | `npm run lint && npm run format:check` | Exit code `0` (`All matched files use Prettier code style!`) |
| Next.js Production Builds | `npm run build:web` | Both `apps/citizen-web` & `apps/gov-web` compiled and generated static pages (`103 kB` first-load JS) |
| Live Browser Regression | Playwright Chromium (`127.0.0.1:8001/healthz`, `127.0.0.1:5500`) | `cards=3, rows=3, page_errors=0`, `/healthz` status `ok` |
| Docker Compose Runtime | `docker compose` / `docker info` | Not run (`docker daemon` not running & `docker compose` plugin absent on host) |

---

## Task 02 — Architecture, Product Specs & 30-Task Plan Quality Gate (2026-12-10)

| Check | Command / Scope | Observed Result |
| :--- | :--- | :--- |
| Document & Task Count Verification | Python verification script over `AGENTS.md`, `docs/*.md`, `docs/adr/*.md`, `docs/TASKS.md` | `Docs verified: 17 core files, 8 ADRs, 30 sequential tasks (01..30)` |
| Backend Tests | `cd backend && python3 -m pytest -v` | `2 passed in 9.32s` |
| Linter | `ruff check backend` | `All checks passed!` |
| Type Check | `mypy backend --ignore-missing-imports` | `Success: no issues found in 14 source files` |
| Frontend JS Syntax | `node --check frontend/js/app.js && node --check frontend/js/officer-dashboard.js` | Exit code `0` |

---

## Task 01 — Exhaustive Repository Audit & Regression Baseline (2026-12-10)

### 1. Required Documentation Artifact Verification
Verified presence of all required deliverables:
- `AGENTS.md`, `docs/AUDIT_REPORT.md`, `docs/PRODUCT_VISION.md`, `docs/PRD.md`, `docs/SRS.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE_DESIGN.md`, `docs/SECURITY.md`, `docs/THREAT_MODEL.md`, `docs/DESIGN_SYSTEM.md`, `docs/BENGALURU_DATA_SOURCES.md`, `docs/IMPLEMENTATION_ROADMAP.md`, `docs/TASKS.md`, `docs/PROGRESS.md`, `docs/TEST_REPORT.md`
- `docs/adr/ADR-001` through `docs/adr/ADR-005`

### 2. Automated Backend, Static Analysis & JS Checks

| Check | Command | Observed Result |
| :--- | :--- | :--- |
| Backend Tests | `cd backend && python3 -m pytest -v` | `2 passed in 9.27s` (`test_end_to_end_citizen_and_officer_workflow`, `test_image_upload_and_department_scoping`) |
| Linter | `ruff check backend` | `All checks passed!` |
| Type Check | `mypy backend --ignore-missing-imports` | `Success: no issues found in 14 source files` |
| Frontend JS Syntax | `node --check frontend/js/app.js && node --check frontend/js/officer-dashboard.js` | Exit code `0` (`JS syntax ok`) |

### 3. Live API Security & Workflow Reproduction Evidence
- **In-Process `TestClient(main.app)` Unauthenticated Access Check:**
  - `GET /grievances/my/1` -> `200` (IDOR confirmed)
  - `GET /grievances/stats/1` -> `200` (IDOR confirmed)
  - `GET /grievances/track/1` -> `200` (IDOR confirmed)
  - `GET /grievances/notifications/1` -> `200` (IDOR confirmed)
  - `GET /grievances/officer/my-grievances` -> `401`
- **Playwright Live Screen & Accessibility Audit (`127.0.0.1:5500` & `127.0.0.1:8001`):**
  - **Citizen Login → Dashboard:** Rendered `"Welcome, Demo Citizen"`, stats (`total=3, pending=2, resolved=1, notifications=2`), `3` recent grievance cards; `localStorage.citizen` contained `access_token`.
  - **Dead Dashboard Button:** Clicking `.info-banner-button` (`"Contact Support"`) produced no navigation or UI action.
  - **Live AI Classification:** Entering open drainage complaint on `submit-grievance.html` displayed `"AI detected category: Sanitation & Drainage"`.
  - **Track Grievance:** `/pages/track-grievance.html?id=1` rendered title/status/priority (`In Progress` / `High`); bare `/pages/track-grievance.html` failed with `"No grievance ID was provided."`.
  - **Officer Portal:** `officer-login.html` → `officer-dashboard.html` rendered `3` rows under `"Municipal Administration (All Departments)"` and opened details modal; `localStorage.officer` contained `access_token`.
  - **DOM Accessibility & Console Errors:** `hasSkipLink: false` on all 10 pages; unlabeled inputs on `login.html` (`2`), `register.html` (`4`), `officer-login.html` (`2`), `officer-dashboard.html` (`3`); console error `"AI input field was not found."` logged twice on every non-submit page plus `/favicon.ico` 404 on `login.html`. Uncaught `page_errors`: `0`.

## Staff shell verification 2026-12-16

Playwright Chromium passed on the existing officer dashboard with local FastAPI, a fresh PostgreSQL database, an MFA administrator and two separately scoped ward officers. Telegram transport and the Kannada transcript used fixtures. No live messaging or paid inference ran.

1. Open the [Admin overview](evidence/staff-shell/admin.png). Collapse the navigation, reload and expand it. The saved rail preference persisted. Both roles opened Pending verification and In progress, navigated back, changed status to leave the shortcut and returned through the portal breadcrumb. Admin triage selected the routing filter. Municipal users had no triage shortcut or routing filter, including when opening the triage hash.
2. Switch themes and open the [profile](evidence/staff-shell/municipal-dark.png). Escape and outside click dismissed it. Logout returned the West officer to staff sign-in.
3. At 375px the drawer closed using Escape, close, backdrop and navigation. See the [Admin drawer](evidence/staff-shell/admin-drawer.png) and [Municipal queue](evidence/staff-shell/municipal-phone.png). The page and queue stayed within their bounds at 320, 390, 768 and 901px. Desktop captures use 1360px.
4. After confirmation, the administrator opened the [evidence](evidence/staff-shell/admin-triage.png), enlarged the photograph and closed it with Escape while preserving the details dialog. Routing to South exposed the same CP-BLR-2026-00001 record in the [Municipal overview](evidence/staff-shell/municipal.png). West received HTTP 403 for details, conversation and media. The South officer queued a reply, advanced through Assigned, In Progress and Pending Verification, and approved a resolution photo. [Admin saw the updated record](evidence/staff-shell/admin-verified.png).

The first visual pass caught a broken word in the status pill and an off-canvas transition during resizing. The second pass verified the fixes. This run covers Chromium and the staff workflows above. Other browsers and external services were outside this run.

## Bengaluru Admin command centre

Playwright Chromium exercised the current staff URL with FastAPI and PostgreSQL. The first pass inspected all eight views at 1360px and 390px. The final pass captured light and dark layouts and used 59 database-backed grievances to exercise charts and pagination. Telegram and transcription used fixtures. No live citizen data changed, and no paid calls ran.

| View | Observed result | Browser capture |
|---|---|---|
| Overview | The four counters and intake chart reflected the seeded cases. The chart groups reports by Bengaluru time. | [Desktop](evidence/admin-command-centre/overview-volume.png) · [Phone](evidence/admin-command-centre/officerOverview390.png) |
| Analytics | Changing the date range updated intake and the breakdowns for status, category, channel, ward and priority. | [Desktop](evidence/admin-command-centre/analytics-volume.png) · [Dark](evidence/admin-command-centre/analytics-night.png) · [Phone](evidence/admin-command-centre/analytics390.png) |
| Grievances | Search found the exact reference. Next and Previous moved through the 59 records. The same confirmed grievance appeared in the South Municipal queue after routing. Evidence, a reply, status transitions and resolution-photo approval were verified. | [Queue](evidence/admin-command-centre/officerQueue1360.png) · [Phone](evidence/admin-command-centre/officerQueue390.png) · [Approved photo](evidence/admin-command-centre/admin-verified.png) |
| Users | Search and access controls worked. The API accepted an onboarding rejection, session revocation and a role change on scratch accounts. | [Desktop](evidence/admin-command-centre/users1360.png) · [Phone](evidence/admin-command-centre/users390.png) |
| Departments | The organization registry and counts rendered. Opening an organization disclosed the active staff list. | [Desktop](evidence/admin-command-centre/departments1360.png) · [Phone](evidence/admin-command-centre/departments390.png) |
| Workers | The directory showed the field worker and the dispatched order count. Expanding the workload revealed the status breakdown. | [Populated directory](evidence/admin-command-centre/worker-volume.png) · [Phone](evidence/admin-command-centre/workers390.png) |
| Audit logs | Search and chain verification worked in the browser. Backend tests checked the older-event cursor and authorization. | [Desktop](evidence/admin-command-centre/audit1360.png) · [Phone](evidence/admin-command-centre/audit390.png) |
| Settings | Changes to table density, page size and theme took effect. The selected page size survived reload. Monitoring values came from FastAPI. | [Desktop](evidence/admin-command-centre/settings1360.png) · [Phone](evidence/admin-command-centre/settings390.png) |

All seven identity and RBAC tests passed. They include the Admin operations permission matrix and audit cursor. The West ward officer received HTTP 403 for the new Admin endpoint and the South grievance details, conversation and protected media. The running local API returned HTTP 401 for an anonymous request to the new endpoint. Ruff, the Admin router type check, JavaScript syntax and formatting checks passed.

The production UI derives analytics from the authorized grievance feed. Browser preferences are local, the system settings panel reports current configuration, and the department and worker views use the configured directory and work-order data.

## Municipal Portal operations

Playwright Chromium used FastAPI and a scratch PostgreSQL database. Telegram, the voice transcript and all photographs were test fixtures. The browser exercised the same complaint reference, CP-BLR-2026-00001, from citizen confirmation through officer resolution.

1. Admin routed the case to Bengaluru South. Its officer saw it appear through the portal's normal refresh, filtered it by its overdue deadline, and cleared the filters. The West officer could neither access case details, conversation or evidence nor see the work order in the West board. [Municipal queue](evidence/municipal-operations/queue.png)
2. The officer opened the case drawer, sent an authorized reply and assigned the case. Dispatch created a real work order for the fixture field crew. Assignment and transfer history stayed available in the same drawer. [Assignment drawer](evidence/municipal-operations/assignments.png)
3. Search in Work orders returned the expected empty state for a missing term. The Field workers view showed the assigned crew and linked back to the case. Starting and completing the work order advanced the grievance to In Progress and Pending Verification. The completed filter then showed the order on the board. [Work orders](evidence/municipal-operations/orders.png) · [Field workers](evidence/municipal-operations/workers.png) · [Mobile dark mode](evidence/municipal-operations/orders-phone-dark.png)
4. The officer enlarged the intake photo, closed the viewer with Escape and kept the case drawer open. The evidence drawer fit at 390px. The officer resolved the grievance and approved a resolution photo with Kannada and English summaries. The comparison slider reached both ends from the keyboard. Admin saw the approved photo on the same case. [Phone evidence drawer](evidence/municipal-operations/evidence-phone.png) · [Photo comparison](evidence/municipal-operations/approved.png) · [Admin verification](evidence/municipal-operations/admin-verified.png)

Twelve lifecycle and identity tests passed, including work-board visibility and cross-jurisdiction write denial. Ruff and mypy passed for the modified router. The local running API returned HTTP 401 for an anonymous work-board request. The Field workers view shows assignees from authorized work orders. Dispatch uses the existing eligible-officer roster.

## Grievance workspace and Telegram location

The live CivicHelp bot received a clearly labeled draft from Telegram Web on 2026-12-16. It displayed the GPS prompt and the locality or landmark fallback. The tester entered a Koramangala landmark and selected Use this location. The bot presented the draft for confirmation with Admin triage as the destination. The draft was canceled and the bot confirmed it had submitted nothing.

Chrome's Telegram Web location permission was changed from Ask to Allow on request. After reload and a fresh draft the web client still exposed the GPS button as disabled. The bot confirmed cancellation of that second draft as well. No device location was shared. Phone GPS permission and pin delivery still require a Telegram mobile app check.

Separately, Playwright used a scratch PostgreSQL database and the Telegram Bot API fixture to submit a report with text, a photograph, a Kannada voice transcript and GPS. The case stayed out of the database until confirmation. Admin routed it to South and the same reference appeared in the authorized Municipal queue through its existing polling. West could neither read its details, media or conversation nor see its work order. The walkthrough covered category, ward and evidence filtering, the selected row, keyboard dismissal, attachment viewing, assignment, work orders, replies, resolution approval and synchronization back to Admin. The fixture test incurred no charges.

[Wide-screen case workspace](evidence/grievance-workspace/split.png) · [Mobile evidence drawer](evidence/grievance-workspace/evidence-phone.png) · [Admin verification](evidence/grievance-workspace/admin-verified.png)

The Telegram channel, conversation and multimodal suites passed 38 tests and four subtests. A separate regression check verified the persistent location keyboard and landmark fallback before confirmation.

## Citywide Telegram ward coverage

The live PostgreSQL registry contains all 369 GBA wards across five corporations. Eight source polygons are invalid in PostGIS. Ward lookup now uses the spatial index to find candidates, repairs invalid candidate geometries for the lookup and requires a unique interior match for automatic Telegram routing. The original reference geometry remains unchanged. Boundary ambiguity and unmatched pins still go to staff review when the citizen confirms.

A read-only audit used one PostGIS-generated interior point per ward and ran the application resolver. Correct matches were Central 63/63, East 50/50, North 72/72, South 72/72 and West 112/112. These checks establish coverage of each ward and do not measure accuracy at every road or boundary.

The Telegram regression test confirms that an unmatched pin can be reviewed and registered with its original coordinates, without re-entering a landmark or assigning a guessed ward. Existing tests cover representative Bengaluru addresses, unauthorized routing and explicit citizen confirmation.

[Final ward map and gazette index](https://data.opencity.in/dataset/gba-wards-delimitation-2025)

### Task 5 location and concurrent updates

The dedicated [Location tab](evidence/grievance-workspace/location-tab.png) shows the reported location, shared GPS pin, ward and routing details. Admins use the existing routing form here. Photos and transcripts stay in Evidence. A shared pin without an identified ward is labeled as pending review.

Playwright Chromium verified the full seeded Telegram case workflow in PostgreSQL. While Admin held unsaved text in a reply, a South officer updated and resolved the same case. The [update notice](evidence/grievance-workspace/update-banner.png) appeared, preserved the Admin draft and loaded the latest resolution after the Admin chose to reload. The West officer continued to receive 403 for the case, conversation and media.

A separate read-only check of the live database found the existing Telegram test reference CP-BLR-2026-00262 resolved in South Ward 28 with saved GPS and one attachment. No additional live report or message was created in this round.
