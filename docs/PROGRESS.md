# Transformation Progress Tracker — CivicPulse Bengaluru

- **Direction:** Telegram and web complaints in Kannada and English, one grievance service, ₹0 budget (`ADR-014`)
- **Completed:** Tasks 01–07, Task 11 (DPDP Privacy), TG-01, TG-02, TG-03, TG-03B, TG-04, TG-07, TG-08, and TG-09. Always-on local macOS `launchd` services (`api` + `web`) and Docker PostgreSQL `unless-stopped` installed and running independent of Antigravity. TG-10 Independent Final Quality Audit remains honest **`PARTIAL PASS`** strictly for external/government-approval items (`B1` public HTTPS host, `B2` 2nd smartphone/account, `B4` external IdP + formal GBA/STQC/CERT-In clearances).
- **Current:** Ready for continuous local/pilot operation; remaining external gates are operator/government provisioned (`B1`, `B2`, `B4`). ([audit report](TG10_FINAL_QUALITY_AUDIT.md))

## CivicPulse AI design foundation (2026-12-16)

Applied the design specification to the existing citizen and staff pages and both Next.js apps. Consolidated styles, added locally hosted fonts and persistent light and dark themes, and verified responsive layouts and staff workflows in Playwright. [Implementation](DESIGN_SYSTEM.md) · [Verification and screenshots](TEST_REPORT.md#civicpulse-ai-design-foundation-2026-12-16)

## TG-10 CivicHelp Public Production Launch & Final Quality Audit (2026-12-16)

- **Audit Verdict: `PARTIAL PASS`** — Engineering, local live Telegram workflow, existing Admin & Municipal portals, security/resilience controls, and backup-restore verified; public government production launch remains gated on explicit blockers `B1`–`B5` ([TG10_FINAL_QUALITY_AUDIT.md](TG10_FINAL_QUALITY_AUDIT.md)).
- Verified live registered bot `@CivicHelpBengaluruBot` (`ID 9114338494`, `https://t.me/CivicHelpBengaluruBot`) and generated OpenCV-verified ISO/IEC 18004 QR code ([PNG](assets/civichelp_telegram_qr.png), [SVG](assets/civichelp_telegram_qr.svg)).
- Executed live end-to-end Chrome + real Telegram Web audit (`CP-BLR-2026-00262`, `#262`, bilingual Kannada+English + Ward 28 coordinates → automatic Admin Portal appearance → Admin MFA routing → Municipal South Ward 28 resolution + EXIF-stripped approved repair photo → live Telegram notification & inline photo → citizen `5/5` rating & `/status` verification → `WEST` `HTTP 403` isolation), archived PII-free screenshots in `docs/evidence/tg10-audit/`, and deactivated temporary audit accounts.
- Verified all 14 alternative/failure scenarios (`149 passed, 143 subtests passed`, `TG04_LIVE=1`), HTTP latency benchmark (`p50=1.38ms`, `p95=3.26ms`, `p99=3.37ms`), frontend JS/TS/lint/format/config gates, and Chrome WCAG 2.1 AA accessibility checks across 4 legacy portal pages.
- Authored launch documentation pack: [Citizen User Manual](CITIZEN_USER_MANUAL.md), [Officer Training Manual](OFFICER_TRAINING_MANUAL.md), [Government Pilot Proposal](GOVERNMENT_PILOT_PROPOSAL.md), and [Final Quality Audit Report](TG10_FINAL_QUALITY_AUDIT.md). [Verification details](TEST_REPORT.md#tg-10-public-production-launch-and-final-quality-audit-2026-12-16)

## TG-09 Government-Grade Production Deployment and Security (2026-12-16)

- Implemented `FREE_ONLY=true` startup & runtime guards (`app/core/config.py`, `app/ai/hosted_reader.py`, `app/telegram/client.py`) blocking non-local LLM URLs, `:cloud`/`-cloud` tags, paid Telegram broadcasts, and Telegram Stars/invoice methods.
- Hardened citizen data minimization & AI boundaries: Luhn payment-card, IFSC, and bank-account redaction added alongside Aadhaar/PAN/UPI/phone/email (`app/services/redaction.py`); accidental ID/financial pastes in Telegram trigger a bilingual privacy warning (`privacy_pii_warning`) and are stripped before DB storage; `sanitize_for_llm()` strips prompt-injection overrides and wraps citizen text in `<citizen_report>` XML tags in `civic_ai.py`.
- Added W3C `traceparent` + `X-Request-ID` tracing, thread-safe operational telemetry & sanitized alert dispatch (`app/core/monitoring.py`, `GET /api/v1/admin/monitoring/summary`), enriched `/healthz` & `/readyz`, webhook IP sliding-window rate limiting (`app/telegram/webhook.py`), and per-sender Telegram flood protection (`app/telegram/inbox.py`).
- Delivered reproducible production deployment & continuous supervision independent of Antigravity: `docker-compose.prod.yml`, standalone `backend/workers/telegram_worker_main.py`, `infra/systemd/civicpulse-{api,telegram-worker}.service`, `infra/launchd/in.bengaluru.civicpulse.api.plist`, and operational scripts (`deploy_prod.sh`, `rollback_prod.sh`, `rotate_secrets.sh`, `verify_backup_restore.sh`).
- Documented hosting evaluations (free PaaS vs self-hosted workstation vs free Linux VM vs NIC/MeghRaj), explicit hardware/free-tier limits, and Indian regulatory alignment (DPDP Act 2023, CERT-In, GIGW 3.0, NIC/MeghRaj/STQC — explicitly disclaiming that internal tests are not official government certification) in [`docs/PRODUCTION_DEPLOYMENT.md`](PRODUCTION_DEPLOYMENT.md) and [`docs/SECURITY.md`](SECURITY.md).
- Verified via `tests/test_tg09_production_security.py` (`10/10`), full `TG04_LIVE=1 pytest -q` (`141 passed, 143 subtests passed`), `ruff check`, `mypy`, `run.py --check`, `docker compose -f docker-compose.yml -f docker-compose.prod.yml config -q`, `plutil -lint`, and live PostgreSQL backup-and-restore parity drill (`verify_backup_restore.sh`). [Verification details](TEST_REPORT.md#tg-09-government-grade-production-deployment-and-security-2026-12-16)

## TG-08 Complete Telegram Grievance Lifecycle (2026-12-16)

- Applied Alembic `0019_tg08_lifecycle` adding explicit nullable satisfaction ratings (`1..5`, `NULL` never inferred as satisfied), SLA delay notification levels, granular `notification_prefs_json`, `bot_unreachable_reason`/`bot_unreachable_at`, and unique `notification_dedup_key`.
- Connected work orders (`work_order:manage`), citizen escalations & formal appeals (`escalation`, `rejection_review`, `reopen`), appeal review decisions, and a single-leader leased SLA sweep (`app/services/sla_engine.py`) directly to the existing staff modal (`officer-dashboard.js`) and Telegram outbox.
- Added free-tier-only Telegram Bot API guards forbidding `allow_paid_broadcast` and Stars/invoice methods, conservative per-chat (`<=1 msg/s`) & global (`<=20 msg/s`) pacing, DB deduplication, granular `/notifications` preferences, and graceful `403`/`400` blocked/deactivated/missing-chat handling with automatic recovery when a citizen messages again.
- Verified end-to-end with **real Telegram messages** on `@CivicHelpBengaluruBot` (`CP-BLR-2026-00252`, `#252`) across intake, tracking, `/notifications`, escalation, Admin routing & appeal approval, Municipal work-order dispatch/completion, status resolution + approved repair photo, West `403` cross-jurisdiction isolation, and explicit `5/5` satisfaction rating + comment. [Walkthrough & verification](TEST_REPORT.md#tg-08-complete-telegram-grievance-lifecycle-2026-12-16)

## TG-07 Telegram staff portal integration (2026-12-15)

- Added Telegram details, routing review, assignment and transfer history, communications, and automatic refresh to the existing role-scoped officer page.
- Verified in live Google Chrome via the Antigravity browser agent across both Admin (`Citywide oversight`) and scoped Municipal (`Bengaluru Central City Corporation`, Ward 3 Vasanth Nagar) views on grievance `CP-BLR-2026-00129` (`#129`), including the evidence viewer (GPS map pin, `320x213` thumbnail + `900x600` lightbox, Ogg voice playback + Whisper transcript), `Correct routing` / `Unassigned triage` filter, and cross-jurisdiction denial (`WEST` officer saw `0` rows and `HTTP 403`; unauthenticated media returned `HTTP 401`). Backend regression passed `126` tests and `143` subtests (including `TG04_LIVE=1` PostgreSQL concurrency). [Walkthrough](TEST_REPORT.md#tg-07-telegram-in-the-existing-staff-portals)

## TG-06 Bengaluru geospatial routing (2026-12-15)

- Reused the manifest-verified boundary bundle and PostGIS ward resolution. Telegram accepts pins and written locations, and an unmatched location can still enter the admin triage queue after confirmation.
- Routing is constrained to approved municipal staff scopes and real configured SLA policies. Administrators can correct a ward or transfer an open complaint through the existing dashboard, with an audit entry.
- The government web workspace shows the verified ward layer in MapLibre. [Routing walkthrough, provenance and sample results](BENGALURU_ROUTING.md)

## TG-05 Telegram multimodal intelligence (2026-12-15)

- Telegram accepts evidence in any order and uses the existing draft and explicit submission step. Queued album items share a prompt. Later items refresh the preview.
- Local Whisper, Gemma vision and multilingual text, and Qwen embeddings extend the existing classifier and priority rules. Image and hazard results are recommendations. Nearby similar reports can share an internal incident reference while retaining independent ownership and status.
- A local Kannada IndicConformer pilot scored 17.7% word error rate on 16 human-read FLEURS clips. A real Ogg inference run through the Telegram inbox preserved the report and evidence after confirmation. Vision filters now block unsupported categories and hazards a photo cannot establish.
- Compared three local speech models on 32 held-out Kannada recordings and six synthetic mixed-language complaints. Shruti is available as a mixed-language pilot. Telegram asks for staff review when a written locality conflicts with the map pin. [Model comparison](TEST_REPORT.md#kannada-and-mixed-language-model-comparison)
- Benchmarked Koyal Kannada INT8 at 14.90% word error on the Kannada holdout and 20.83% on the noisy Ogg subset. The evaluation stayed separate from the Whisper-only configuration. [Comparison and limitations](TEST_REPORT.md#koyal-kannada-comparison)
- Added optional Workers Free GPT-OSS text and Gemma 4 vision with per-report consent and local recovery. Whisper remains the voice engine. The isolated local model walkthrough passed. Live hosted verification needs a Cloudflare account and scoped API token. [Verification](TEST_REPORT.md#tg-05-free-tier-ai-and-local-fallback)
- Size checks, malware inspection, metadata removal, text redaction, private evidence storage and authorized thumbnails use the existing media pipeline.
- [Benchmarks and walkthrough](TEST_REPORT.md#tg-05-telegram-multimodal-intelligence-2026-12-15) · [Setup](TELEGRAM_SETUP.md#multimodal-evidence-and-local-ai)

## TG-04 Telegram registration engine (2026-12-15)

- A confirmed summary carries a key that the database keeps unique, so pressing Confirm twice, typing yes again or Telegram delivering the update twice files one complaint. A late press answers "already registered" with the number.
- The complaint, the replies and the processed mark are committed together. A failure leaves no complaint and no message, and the saved update is tried again.
- The summary shows the office and a suggested priority with its reason. When the AI is unsure of the type, the citizen is told and the staff portal shows "Type needs checking".
- Unfinished reports are encrypted in the database. A private chat is accepted only when the chat is the sender's own.
- "Add photo or voice note" on an open complaint adds evidence through the grievance service.
- Fixed on the way: with SQLite, a failed turn could keep the incoming message row, so its retry was skipped.
- The live database is on `0018`, after a backup.
- [Observed results](TEST_REPORT.md#tg-04-telegram-registration-engine-2026-12-15)

## TG-03B Telegram conversation (2026-12-15)

The request called this TG-03. It is TG-03B here because TG-03 is the complaint rules.

- Citizens can describe a problem, ask about a complaint or ask for a person in their own words, in Kannada or English. The 9 commands are shortcuts.
- The welcome is Kannada first. The bot answers in the citizen's language until they choose one with `/language`.
- A keyboard under the text box has Report, My complaints, Services and Help. Buttons on the summary let the citizen edit the details, location or type. Back, cancel and start over work at every step, and side questions do not lose a report.
- "Message the staff" marks the complaint on the officer dashboard. The officer's reply comes back with a Reply button.
- Danger words get 112 and the fitting helpline first. Every number has an official source in `helplines.py`.
- The live database is on `0017`, after a backup. All earlier complaints are unchanged.
- [Decision](adr/ADR-016-telegram-conversation.md) · [Commands](TELEGRAM_SETUP.md#talking-to-the-bot) · [Observed results](TEST_REPORT.md#tg-03b-telegram-conversation-2026-12-15)

## TG-02B Telegram infrastructure (2026-12-14)

The request called this TG-02. It is TG-02B here because TG-02 is the security step.

- Each Telegram update is saved before it is acknowledged, then processed by background workers with retries.
- One setting selects polling or webhook. A database lock lets only one server run the bot.
- Failed messages can be queued again with `telegram_ops.py`. The officer dashboard shows waiting and failed counts.
- The existing bot `@CivicHelpBengaluruBot` has its CivicHelp picture, descriptions and commands in English and Kannada. No new bot was made.
- The live database is on `0016`, after a backup.
- [Decision](adr/ADR-015-telegram-infrastructure.md) · [Setup and recovery](TELEGRAM_SETUP.md) · [Observed results](TEST_REPORT.md#tg-02b-telegram-infrastructure-2026-12-14)

## TG-03 complaint rules (2026-12-14)

- One table decides which status can follow which. The officer dashboard offers only the allowed choices, and the server refuses the rest.
- Officers can add a note for the citizen. Rejecting a complaint requires one.
- Citizens can reopen a resolved complaint on the web as well as in Telegram, within 7 days and at most twice.
- Every status is kept with its time and shown to the officer and the citizen. The tracking page shows this real history instead of a fixed five-step picture.
- The live database is on `0015`, after a backup. All 7 complaints are unchanged.
- [Rules](LLD.md#2-grievance-status-rules) · [Observed results](TEST_REPORT.md#tg-03-complaint-rules-2026-12-14)

## TG-02 security fixes (2026-12-14)

- Citizen Portal text is escaped, and page scripts moved from the HTML into files so that the browser can block injected ones.
- The photo location library is served locally. Coordinates go to OpenStreetMap only when the citizen presses **Find address**.
- A faked address header no longer avoids sign-in limits.
- Simultaneous audit events can no longer break the hash chain, and an endpoint checks the whole log. All 31 live events are valid.
- API documentation is hidden in staging and production. Docker services listen on this computer only.
- [Observed results](TEST_REPORT.md#tg-02-security-fixes-2026-12-14). Production blockers S1, S2 and S3 are still open.

## TG-01 audit and WhatsApp removal (2026-12-14)

- Audited the portals, backend, database, AI, GIS, sign-in and Telegram. [Findings, matrix and plan](TG-01_AUDIT.md).
- Removed the WhatsApp webhook, Cloud API client, simulator, scripts, settings and guides. Telegram keeps the shared code in `app/messaging/`.
- Live records are unchanged. The database stays on `0014`.
- The Admin Portal has no screens, and the system is not ready for production.
- Meta settings were removed from `.env.example`, `docker-compose.yml` and `.env.production`, and `.env.whatsapp-test` was deleted. Copies are only in the private TG-01 backup.

Older WhatsApp entries below are history.

## Verified Completed Tasks (`01`–`07`)

- **`[x]` Task 01 (2026-12-10):** Exhaustive Repository Audit & Regression Baseline (`docs/AUDIT_REPORT.md`).
- **`[x]` Task 02 (2026-12-10):** Comprehensive PRD, SRS, HLD, LLD, ERD, API Contracts, Threat Model & ADRs (`ADR-001`–`008`). *(Updated post-Task 05 to v3.0/v4.0 for WhatsApp-first & `₹0` budget alignment.)*
- **`[x]` Task 03 (2026-12-11):** Monorepo Workspace, Modular FastAPI Core, Packaging, Docker, CI & `run.py` (`ADR-009`).
- **`[x]` Task 04 (2026-12-11):** PostgreSQL 16.16 + PostGIS 3.7 + pgvector 1.0.0 Schema (`19` core tables), Alembic `0001`–`0003`, `NOBYPASSRLS` RLS isolation, retention, zero-loss SQLite migration & verified `backup_pg.sh`/`restore_pg.sh` (`ADR-010`).
- **`[x]` Task 05 (2026-12-11):** Standards-Based OIDC (`RS256` JWKS + PKCE `S256` + Keycloak realm), Admin TOTP MFA (`Fernet` + RFC 6238), Approved Officer Onboarding, `HttpOnly` Cookie + CSRF + Refresh-Reuse Sessions, 8-Role RBAC + `staff_scopes`, Account Recovery, Rate Limiting/Lockout, Authorization on Every Protected Endpoint/Upload & Removal of Production Demo Credentials (`ADR-011`, Alembic `0004`).
- **`[x]` Task 06 (2026-12-11):** Retired cancelled `apps/mobile` Expo workspace; downloaded SHA-256 verified OpenCity/Bharatlas `CC0-1.0` GBA 5-Corporation & 369-ward delimitation polygons (`WEST=112, NORTH=72, SOUTH=72, CENTRAL=63, EAST=50`), bilingual registry & verified civic agencies (`GBA_CORP`, `BWSSB`, `BESCOM`, `BDA`, `BTP`, `KSPCB`, `SAKALA`); implemented `app/jurisdiction` SHA-256 loader & `/api/v1/jurisdictions/{corporations,wards,agencies}` endpoints + `/readyz` manifest guard; synced all `369` PostGIS `SRID=4326` `MultiPolygon` wards into live PostgreSQL and updated `@civicpulse/contracts`.
- **`[x]` Task 07 (2026-12-11):** Built Complete Local WhatsApp Simulator (`app/whatsapp/` + `app/services/grievance_service.py` + Alembic `0005`): provider-agnostic `MessagingAdapter` (`SimulatorMessagingAdapter` `₹0` offline), `X-Hub-Signature-256` HMAC webhook gateway with strict `wa_message_id` idempotency, bilingual EN/KN conversation engine (`text`, buttons, lists, images, synthesized/uploaded voice notes, documents, GPS ward lookup via Task 06 boundaries, tracking & citizen reopen), fault/chaos harness (duplicates, `502->200` webhook retries, delayed delivery, provider failures, session interruption), 3-pane browser WhatsApp Simulator UI (`/pages/whatsapp-simulator.html`), and production `404` / startup guardrails.
- **`[~]` Task 12 / WhatsApp Grievance Pipeline (2026-12-11):** Implemented official Meta WhatsApp Cloud API `v22.0` Graph outbound client (`CloudApiMessagingAdapter` incl. `send_template`), Graph API media downloader (`media_client.py` + SHA-256 check), Fernet MSISDN encryption (`Alembic 0006` + `security.py`), `WHATSAPP_APP_SECRET` alias & fail-closed `cloud_api` config guards, `.env.example`/`docker-compose.yml` wiring, free Cloudflare Tunnel tooling (`infra/scripts/start_whatsapp_tunnel.sh`), bilingual EN/KN complaint slot & ward extractor (`intake_extractor.py`), missing-slot clarification + confirmation + duplicate prevention + `source_channel` (`Alembic 0007`, shared `create_grievance_record`), existing `officer-dashboard.html` `WhatsApp`/`Web` badge + `#sourceFilter`, and `test_whatsapp_grievance_pipeline.py` + `test_whatsapp_cloud_api.py`. Live recipient connectivity test remains pending your Meta credentials & `cloudflared` tunnel launch.

## WhatsApp evidence intake (2026-12-13)

- Signed Cloud API webhooks enter a database-backed inbox. The worker validates and sanitizes images and media before linking them, and uses free, locally hosted Whisper and the existing bilingual classifier.
- Citizens can send evidence in any order. The latest bilingual preview requires explicit confirmation. Confirmed photo, audio, video, and GPS evidence appears on the existing grievance detail, with new evidence retained if the submission matches an open ticket.
- Live Meta and cross-channel OTP verification remain pending under Task 12. See the setup and walkthrough (removed in TG-01) and [test results](TEST_REPORT.md#whatsapp-multimodal-evidence-intake-2026-12-13).

## WhatsApp acknowledgment and tracking (2026-12-13)

- Receipts follow the grievance commit. Kannada and English status requests and complaint references resolve against the linked citizen's records.
- Authorized officers can approve a resolution photo and bilingual summaries in the existing dashboard. Citizens can receive updates by opting in and request the approved photo on demand.
- The Cloud API transport requires a verified service window and Meta-confirmed fee exemption. Templates are blocked. See the setup and walkthrough (removed in TG-01).
- Applied PostgreSQL migration `0009_whatsapp_free_tracking` to the local `civicpulse` database and verified the simulator flows against isolated PostgreSQL databases. [Test results](TEST_REPORT.md#live-postgresql-verification)

## Officer WhatsApp dashboard (2026-12-13)

The existing grievance queue now refreshes while visible. The details panel shows the masked contact, original message and delivery history, with scoped, audited replies. The browser agent verified automatic intake and a simulator reply without sending to Meta. [Verification walkthrough](TEST_REPORT.md#whatsapp-dashboard-walkthrough-2026-12-13)

## CH-01 production WhatsApp integration (2026-12-13)

- Implemented business-scoped WhatsApp identity, explicit bilingual privacy acceptance, Bengaluru pin validation, committed outbound intents, and suspension on a billable callback. Local PostgreSQL is on revision `0011`.
- Production acceptance is pending the verified Meta sender account and the Admin and Municipal Portal source mapping. See Cloud API setup (removed in TG-01) and the [verification report](TEST_REPORT.md#ch-01-production-whatsapp-integration-2026-12-13).

## CH-02 production WhatsApp integration

- Implemented durable Cloud conversation replies, scoped webhook deduplication, per-citizen delivery ordering, bounded retries, and a read-only sender and token preflight. The local database is on `0012`.
- 2026-12-14: Replies no longer require a fee-exempt account. Ordinary accounts send within a local monthly cap (950 of Meta's 1,000 free). Added recovery by Meta error code, spaced inbox retries with retained payloads, 3 MB webhooks, automatic preflight retry, and `scripts/whatsapp_ops.py`. The local database is on `0013`.
- No live Meta message has been sent. Production remains disabled until the legal owner, registered number and system-user token exist and `connectivity` prints `VERIFIED`. See the activation runbook (removed in TG-01).

## CH-03 Telegram channel (2026-12-14)

- Added Telegram as a second free channel because Meta locked the WhatsApp account (`ADR-013`). It shares the WhatsApp conversation, outbox and officer dashboard.
- The local `civicpulse` database is on `0014`, after a backup. `civichelp_prod` and `civichelp_test` are still on `0013` and need `alembic upgrade head` before use.
- 2026-12-14: the real bot `@CivicHelpBengaluruBot` registered test complaint `CP-BLR-2026-00128`. It was answered and moved to "In Progress" from the officer dashboard ([setup](TELEGRAM_SETUP.md)).
- 2026-12-14: test complaint `CP-BLR-2026-00129` was made from a photo, a transcribed audio file and pasted coordinates. All three appeared on the officer dashboard. Voice-only complaints now show their transcript as the original complaint.
- Telegram on a computer cannot send a pin, so the bot also accepts coordinates copied from Google Maps.

## Baseline Hardware & Verification Snapshot (Observed 2026-12-11)

- **Workstation:** MacBook Air **Apple M4**, `16 GiB` unified RAM (`17,179,869,184` bytes), `664 MiB` free on `/dev/disk3s5` (`228 GiB` volume).
- **Local AI Assets Installed:** `/opt/homebrew/bin/ollama` (`5.5 GiB` cached models: `gemma3:4b`, `qwen2.5-coder:1.5b`, `llama3.2:1b`, `nomic-embed-text`), `/opt/homebrew/bin/ffmpeg`, `openai-whisper 20250625`, `scikit-learn 1.7.1`, `torch 2.7.1`, `pillow 11.3.0`.
- **Verified Status (`01`–`07` + Cloud API + WhatsApp Grievance Pipeline):** `pytest` `33/33` passing (`26.24s`), `ruff check .` passing, `mypy .` `80` source files clean, `npm run typecheck` (4 active workspaces), `npm run lint`, `npm run format:check`, `npm run build:web`, `docker compose config -q`, live PostgreSQL Alembic `0007_grievance_source_dedup (head)`, and live headless Chromium E2E (`Simulator` -> `CP-BLR-2026-00085` -> `Officer Dashboard` with `WhatsApp` badge & `#sourceFilter`) passing with `0` unexpected console/page/5xx errors.

## Active Blockers & Open Decisions

- **B-01 (Disk Headroom on Host):** `/dev/disk3s5` currently has `664 MiB` free. Do not pull multi-GB images without clearing disk space first.
- **B-02 (Resolved in Task 06):** Verified `CC0-1.0` OpenCity/Bharatlas GBA 5-corporation and 369-ward GeoJSON datasets ingested into PostGIS `SRID 4326`.
- **B-03 (Closed by TG-01):** WhatsApp is retired.
- **B-04:** Production blockers S1, S2 and S3 in the [audit](TG-01_AUDIT.md#5-security-risks-and-production-blockers).

### 2026-12-16 · Staff navigation

Redesigned the shared authenticated Admin and Municipal shell. Preserved the dashboard URL and existing fragments, added role-aware queue shortcuts, compact navigation, breadcrumbs, a profile disclosure and responsive table rows. [Playwright walkthrough](TEST_REPORT.md#staff-shell-verification-2026-12-16)

### Bengaluru Admin command centre

Built the citywide workspace into the existing staff portal. Verified the eight views on desktop and phone, then exercised routing, evidence, permissions and audit against PostgreSQL. [Browser walkthrough](TEST_REPORT.md#bengaluru-admin-command-centre)

### Municipal Portal operations

Redesigned the officer queue and case drawer, added deadline filters and scoped field operations, and verified that the existing workflow carries an authorized case from dispatch to resolution and photo approval. [Playwright walkthrough](TEST_REPORT.md#municipal-portal-operations)

### Grievance workspace and Telegram location

Added side-by-side case inspection and advanced filters to the existing staff queue. Verified the live Telegram landmark fallback, documented the desktop GPS limitation and exercised the confirmed GPS intake workflow in Playwright with an isolated database. [Verification](TEST_REPORT.md#grievance-workspace-and-telegram-location)

### Citywide ward coverage

Verified the 369-ward registry with PostGIS, repaired invalid geometry at lookup time and retained unmatched GPS pins through confirmed registration in Admin triage. [Coverage verification](TEST_REPORT.md#citywide-telegram-ward-coverage)

### Task 5 location and concurrent updates

Added a Location tab with authorized routing controls and a notice that protects unsaved changes when another officer updates the same case. [Playwright verification](TEST_REPORT.md#task-5-location-and-concurrent-updates)

### 2026-12-16 · GIS, City Intelligence, Analytics, Collapsible AI Dock & Full-Route `DESIGN.md` Transformation

Completed full `DESIGN.md` transformation across the 369-ward MapLibre GIS workspace (`apps/gov-web`), Government Command Centre analytics (`StatusDonutChart` SVG + custom horizontal `.cp-bar-track` bars), non-intrusive collapsible AI Assistant dock (`civic-assistant.js` wired to live `POST /api/v1/ai/classify` & staff queue triage), public landing page (`frontend/index.html`), DPDP privacy controls (`dashboard.html`), Next.js `apps/citizen-web`, and all remaining auth/citizen routes. Verified via multi-viewport Playwright (`1440×900`, `768×1024`, `390×844`) in light and dark themes with zero console/page errors and zero overlay collisions. [Playwright verification](TEST_REPORT.md#gis-city-intelligence-analytics-collapsible-ai-dock--full-route-designmd-transformation-2026-12-16)
