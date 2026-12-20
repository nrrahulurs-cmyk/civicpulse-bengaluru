# TG-01: Architecture and Telegram Integration Audit

**Date:** 2026-12-14. Everything here was observed in the repository, the local database or the running app on that day.

## 1. Result

- Both working portals and Telegram use one grievance service and one database. A test files the same complaint by web and by Telegram and compares the results.
- WhatsApp and Meta code is removed. All 7 grievances, 4 conversations and 8 attachments are intact.
- The system is **not ready for production**. Section 5 lists what blocks it.
- The Admin Portal has working APIs but **no screens**.

## 2. Architecture

A web request or a Telegram message becomes a grievance through `create_grievance_record` in [grievance_service.py](../backend/app/services/grievance_service.py). It sets the category, priority, agency, ward, deadline, notification and audit event. [Diagrams](ARCHITECTURE.md).

| Check | Web | Telegram |
| :--- | :--- | :--- |
| Entry point | `routers/grievances.py` `submit_grievance` | `app/messaging/conversation.py` `_finalize_grievance_submission` |
| Service and tables | `create_grievance_record`, `grievances` | The same |
| Officer list, status and evidence | The same endpoints | The same endpoints |
| Coordinates saved | **No** | Yes |
| Duplicate open complaint detected | **No** | Yes |
| Language recorded | **No**, default is used | Yes |

Evidence: `test_web_and_telegram_complaints_get_the_same_treatment` in [test_grievance_channels.py](../backend/tests/test_grievance_channels.py). It compares category, priority, reason, status, agency, jurisdiction, ward, routing and deadline length.

## 3. What works and what does not

| Area | Complete | Incomplete or missing |
| :--- | :--- | :--- |
| **Citizen Portal** (`frontend/`) | Register, sign in, submit with photo, track, notifications | Saving coordinates, reopening, Kannada, data export and erasure |
| **Municipal Portal** (`frontend/`) | Two-factor sign-in, filtered list, evidence, transcript, status change, approved photo, conversation, replies | Assignment, work orders, deadline view, paging |
| **Admin Portal** | APIs for onboarding, permissions, session revocation and audit logs | **Every screen.** No page calls these APIs |
| `apps/citizen-web`, `apps/gov-web` | Build and link to the working portals | Two landing pages (81 lines in total) |
| Field worker app | Nothing | `apps/field-pwa` does not exist |
| **Backend** | Sign-in, roles, grievances, evidence, jurisdictions, health | Status order rules, escalation, privacy, analytics, audit check |
| **Database** | 26 tables, migration `0014`, row rules on 7 tables | The app connects as a superuser, so the row rules are not applied |
| **AI** | Category classifier, keyword priority, local speech recognition | Kannada priority keywords, measured accuracy, similarity search. The model file is read again on each call |
| **GIS** | 369 ward polygons, point-in-ward lookup | `/api/v1/geo/*`, server-side address lookup, map for officers |
| **Authentication** | OIDC sign-in, two-factor, lockout, 8 roles, 13 permissions | External staff identity provider. Only 1 of 7 officers has two-factor on |
| **Telegram** | Text, photo, video, audio, documents, location, confirmation, tracking, reopening, updates, replies | Real checks of a phone map pin, recorded voice note, spoken Kannada, video and documents |

## 4. Broken or weak behaviour

| # | Finding | Evidence |
| :-: | :--- | :--- |
| B1 (fixed) | Any ticket can be reopened, at any time, without limit. The requirement is resolved tickets, 7 days, twice. | `grievance_service.py` `reopen_grievance_by_citizen` |
| B2 (fixed) | An officer can move a complaint between any two statuses. | `routers/grievances.py` `update_grievance_status` |
| B3 | Web complaints lose the coordinates the page collects. | `submit_grievance` has no such fields |
| B4 (fixed) | Citizens can reopen by Telegram but not on the web. | No web route |
| B5 | List endpoints return every row. | `routers/grievances.py` |
| B6 | The tables `assignments`, `work_orders` and `assets` are never filled by the app. | No write in `backend/` |
| B7 | The old API document described many routes that do not exist. | Corrected in [API_CONTRACTS.md](API_CONTRACTS.md) |

**Update:** B1, B2 and B4 were fixed in TG-03 ([results](TEST_REPORT.md#tg-03-complaint-rules-2026-12-14)). The table records what the audit found.

## 5. Security risks and production blockers

> **Update, TG-02 (2026-12-14):** S4 to S9, S11 and S12 are fixed. S1, S2, S3, S10 and S13 are still open. [Evidence](TEST_REPORT.md#tg-02-security-fixes-2026-12-14). The table below is the original finding.

| # | Severity | Finding | Evidence |
| :-: | :--- | :--- | :--- |
| S1 | **Blocker** | The app's database user is a superuser that skips row rules. Only the application checks protect data. | `pg_roles`: `civicpulse` has `SUPERUSER` and `BYPASSRLS` |
| S2 | **Blocker** | Production staff sign-in needs an external HTTPS identity provider. None is set up. | `config.py` production guard |
| S3 | **Blocker** | No public HTTPS hosting and no off-site backup. The bot stops when this Mac sleeps. | Runs on `127.0.0.1` |
| S4 | Medium | The citizen portal puts unescaped text into the page. It is mostly the citizen's own text, which limits the harm, but project rules forbid it. | `frontend/js/app.js` lines 1341, 2053 and 3055 |
| S5 | Medium | Sign-in limits trust an address header that a caller can fake, and they reset on restart. | `auth/rate_limit.py:23` |
| S6 | Medium | Two simultaneous audit events can break the hash chain, and nothing checks it. | `auth/audit.py:30` |
| S7 | Medium | A page loads an unpinned script from a public CDN. | `submit-grievance.html:364` |
| S8 | Medium | Citizen coordinates go from the browser to OpenStreetMap without a notice. | `app.js` lines 4079 and 4791 |
| S9 | Medium | No content security policy or HSTS header. | `core/middleware.py` |
| S10 | Medium | `npm audit` reports 2 problems (1 high, 1 moderate) in `postcss`, through Next.js. The fix is a breaking upgrade. | `npm audit --omit=dev` |
| S11 | Low | API documentation pages are public. | `factory.py` |
| S12 | Low | Keycloak, both Next.js apps and Nginx listen on all network addresses. | `docker-compose.yml` ports |
| S13 | Not checked | Python packages were not scanned. `pip_audit` is not installed. | |

## 6. Retain, refactor, replace, remove

| Component | Decision | Reason |
| :--- | :--- | :--- |
| `app/services/grievance_service.py` | **Retain** | One set of rules for every channel |
| `app/auth/`, `app/jurisdiction/`, `app/media/`, `app/telegram/` | **Retain** | Working and tested |
| Tables, data and migrations `0001` to `0014` | **Retain** | Hold live records |
| `frontend/` citizen and municipal pages | **Retain** | The only complete portals |
| `tzdata` | **Retain** | Also used by the PostgreSQL driver |
| Conversation, outbox, evidence, speech and identity code | **Refactored** in TG-01 | Moved to `app/messaging/`, Telegram only |
| Officer conversation routes and dashboard wording | **Refactored** in TG-01 | Neutral names |
| Status and reopen rules | **Refactored** in TG-03 | B1, B2, B4 |
| Web submission | **Refactor** next | B3 |
| Rate limiter, audit writer | **Refactor** next | S5, S6 |
| `whatsapp_*` table names | **Refactor** later, optional | No effect on users. See [ADR-014](adr/ADR-014-telegram-replaces-whatsapp.md) |
| WhatsApp as the main channel | **Replaced** by Telegram | ADR-014 |
| `WHATSAPP_PHONE_HMAC_SALT` | **Replaced** by `MESSAGING_IDENTITY_KEY` | The old name still works |
| Superuser database login | **Replace** before production | S1 |
| CDN script | **Replace** with a local copy | S7 |
| `webhook_router`, `simulator_router`, `production`, `graph_errors`, `free_policy` | **Removed** | Only WhatsApp used them |
| Cloud API and simulator senders, Meta media download | **Removed** | Only WhatsApp used them |
| 3 operator scripts, 2 tunnel scripts, Cloudflare example, webhook rule in Nginx | **Removed** | Telegram needs no public address |
| Simulator page, script and styles | **Removed** | Test tool for WhatsApp |
| 17 settings in `.env.example` and 17 in `docker-compose.yml` | **Removed** | Meta only |
| `.env.whatsapp-test`, Meta lines in `.env.production` | **Removed** | Neither held an access token or app secret |
| WhatsApp setup guide and owner letter | **Removed** | Obsolete |
| Four WhatsApp test files | **Removed** | Shared behaviour was moved to Telegram tests first |

Backups made before any change: `Civic/backups/before-TG-01-source.tgz` and `before-TG-01-civicpulse.sql`. The first holds old settings files, so keep it private.

## 7. Regression baseline

| Check | Before | After |
| :--- | :--- | :--- |
| `pytest` | 63 passed | 47 passed |
| `ruff`, `mypy` | Clean (109 files) | Clean (100 files) |
| JavaScript, TypeScript, ESLint, Prettier | Pass | Pass |
| `run.py --check`, `docker compose config` | Pass | Pass |
| Messaging code, WhatsApp and Telegram | 6,228 lines | 3,229 lines |
| Live grievances / conversations / attachments | 7 / 4 / 8 | 7 / 4 / 8 |

There are fewer tests because the 26 in the WhatsApp files are gone. Before any removal, the behaviour they shared with Telegram was rewritten as Telegram tests and passed against the old code. [Full results](TEST_REPORT.md#tg-01-audit-and-whatsapp-removal-2026-12-14).

## 8. Implementation plan

Each step groups existing tasks from [TASKS.md](TASKS.md) and is finished and tested before the next.

| Step | Work | Closes | Done when |
| :--- | :--- | :--- | :--- |
| **TG-02** Security fixes | Escape citizen portal text, host the photo script locally, add browser security headers, fix the rate limiter and audit chain, hide API docs in production | S4 to S9, S11, S12 | A script in a complaint title shows as text, and a changed audit row is detected |
| **TG-03** Complaint rules | Allowed status order, reopen limits, web reopening, status history | B1, B2, B4 (Task 10) | Forbidden changes return `400` on every channel |
| **TG-04B** Web and Telegram parity (renumbered on 2026-12-15) | Save web coordinates and language, detect duplicates, Kannada notifications, paging | B3, B5 (Tasks 08, 21) | The parity test also compares coordinates and language |
| **TG-05B** Admin Portal (renumbered on 2026-12-15) | Screens for onboarding, officers, permissions and audit logs | Task 23, part of 24 | An administrator approves an officer in the browser |
| **TG-06** Assignment and deadlines | Assign officers, work orders, escalation | B6 (Tasks 10, 22) | An overdue complaint escalates once |
| **TG-07** Privacy | Consent records, export and erasure on web and Telegram | Task 11 | An erased citizen has no personal data left |
| **TG-08** Production | Restricted database login, external staff sign-in, two-factor for staff, HTTPS hosting, off-site backup | S1, S2, S3 (Tasks 15, 27) | Row rules hold for the running app, and a restore is proven |

TG-02 comes first because it is small and protects everything after it. Nothing in the plan needs a new architecture or a paid service.
