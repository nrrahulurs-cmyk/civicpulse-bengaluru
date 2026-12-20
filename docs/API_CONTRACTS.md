# API Contracts — CivicPulse Bengaluru

> **Version:** 3.3 (TG-02B, 2026-12-14). Sections 1 to 6 list every route in the running app. Section 7 lists routes that do **not** exist yet.  
> The running app serves exact request and response shapes at `/docs`, in development only.  
> **Sign-in:** `HttpOnly` cookie `cp_access`, plus the `X-CSRF-Token` header on changes, or a bearer token.  
> **Common errors:** `401` not signed in, `403` outside your role or area, `404` not found, `422` invalid input, `429` too many attempts.

## 1. Health

| Route | Access | Purpose |
| :--- | :--- | :--- |
| `GET /healthz`, `/api/v1/healthz` | Public | The process is running |
| `GET /readyz`, `/api/v1/readyz` | Public | Database, model and ward data are ready, otherwise `503` |

## 2. Sign-in and accounts (`/api/v1/auth`)

| Route | Purpose |
| :--- | :--- |
| `POST /register` | Citizen account: `name`, `email`, `phone`, `password`, `preferred_lang` |
| `POST /login`, `POST /staff-login` | Password sign-in. Staff with two-factor get a challenge token |
| `POST /mfa/enroll`, `/mfa/verify-enrollment`, `/mfa/challenge` | Two-factor setup and sign-in |
| `POST /refresh`, `GET /me`, `GET /sessions`, `DELETE /sessions/{session_id}` | Session handling |
| `POST /logout`, `POST /logout-all` | End sessions |
| `POST /recovery/request`, `POST /recovery/confirm` | Password recovery |
| `POST /officer-onboarding/request`, `POST /officer-onboarding/activate` | Staff account request and activation |
| `/oidc/login`, `/oidc/authorize`, `/oidc/token`, `/oidc/callback`, `/oidc/userinfo`, `/oidc/jwks`, `/oidc/.well-known/openid-configuration` | OIDC with PKCE. The built-in provider is for development only |

Older aliases also work: `/auth/register`, `/auth/login`, `/auth/officer-login`, `/auth/logout`, `/oidc/*`.

## 3. Administration

| Route | Permission |
| :--- | :--- |
| `GET /api/v1/admin/officer-onboarding?status=` | `admin:staff` |
| `POST /api/v1/admin/officer-onboarding/{request_id}/approve`, `.../reject` | `admin:staff` |
| `GET /api/v1/admin/officers` | `admin:staff` |
| `PATCH /api/v1/admin/officers/{officer_id}/permissions` | `admin:staff` |
| `POST /api/v1/admin/users/{subject_type}/{subject_id}/revoke-sessions` | `admin:staff` |
| `GET /api/v1/audit/logs?limit=` (up to 200) | `audit:read` |
| `GET /api/v1/audit/verify` | `audit:read` for the whole city. Returns `valid`, `checked`, `first_invalid_audit_id`, `problem` |

No page uses these yet (`TG-05B`).

## 4. Complaints

| Route | Access | Notes |
| :--- | :--- | :--- |
| `POST /api/v1/grievances`, `/grievances/submit` | `grievance:create`, citizens | Form: `title`, `category`, `location`, `description`, optional `org_code`, `ward_id`, `image`. Returns `tracking_code`, `priority`, `category`, `status` |
| `GET /api/v1/grievances` | `grievance:read` | Only complaints the caller may see. No paging |
| `GET /api/v1/grievances/{id}`, `/grievances/track/{id}` | `grievance:read` | One complaint, with `can_reopen`, `reopen_until` and `status_history` (`status`, `status_kn`, `changed_by`, `remark`, `at`). The history never names the officer. `at` is empty when an old change was not recorded |
| `POST /api/v1/grievances/{id}/reopen` | `grievance:reopen`, owner | `{"reason": "..."}`, 10 to 500 characters. Resolved complaints only, within 7 days, at most twice. Otherwise `400` |
| `GET /grievances/my/{citizen_id}`, `/grievances/stats/{citizen_id}` | Owner | |
| `GET /grievances/notifications/{citizen_id}`, `PUT /grievances/notifications/read/{notification_id}` | Owner | |
| `GET /grievances/officer/my-grievances` | Staff | Web and Telegram complaints together, with `source_channel` |
| `GET /grievances/officer/grievances/{id}` | Staff, in scope | Evidence and transcripts included. `next_statuses` lists what this officer may choose now, and `status_history` what happened |
| `PUT /grievances/officer/grievances/{id}/status` | Staff, by status | `{"status": "In Progress", "remark": "..."}`. The citizen sees `remark` (up to 500 characters, at least 15 when rejecting). `400` when the [status order](LLD.md#2-grievance-status-rules) forbids the change. Returns `delivery_status`: `queued`, or `on_demand` when no message is sent |
| `POST /grievances/officer/grievances/{id}/resolution-evidence` | `grievance:resolve` | `photo`, `summary_en`, `summary_kn` |
| `GET /uploads/{file_path}` | Access to the complaint | Supports partial requests for audio and video |

## 5. Messages with citizens

| Route | Permission | Notes |
| :--- | :--- | :--- |
| `GET /grievances/officer/grievances/{id}/conversation?latest=30&before=` | `grievance:read`, staff | `original_message`, `original_is_transcript`, `masked_phone`, `can_reply`, `reply_block`, `messages`, `next_before` |
| `POST /grievances/officer/grievances/{id}/conversation/replies` | `grievance:work`, staff | `{"request_id": "<uuid>", "text": "..."}`. Repeating a `request_id` sends nothing new. Different text with the same ID, or a citizen who cannot be reached, returns `409` |
| `GET /grievances/officer/messaging/health` | `grievance:read`, staff | `telegram` (`state`, `mode`, `username`, `last_check_at`), `last_activity`, `last_reply_failed`, and counts of waiting and failed updates and replies |

**Type needs checking.** Officer lists and details include `ai_needs_review`: `true` when the AI was unsure of the type (confidence below 0.60, or "Other") and no officer has changed it yet. It is advice only.

**Waiting citizens.** Complaint lists and details include `help_requested`: `true` after a Telegram citizen used "Message the staff", until an officer replies. A reply reaches the citizen as "Message from the staff about <code>" with a Reply button in their language.

**Telegram.** By default the app polls `getUpdates` and `POST /api/v1/webhooks/telegram` returns `404`. With `TELEGRAM_MODE=webhook` that route needs the header `X-Telegram-Bot-Api-Secret-Token`. It answers `200` after the update is saved, `403` for a wrong secret and `503` when the update could not be saved, so Telegram sends it again.

**Changed by TG-01:** `.../whatsapp` became `.../conversation`, `.../whatsapp/replies` became `.../conversation/replies`, `/whatsapp/health` became `/messaging/health`, and `whatsapp_delivery_status` became `delivery_status`. `/api/v1/webhooks/whatsapp` and `/api/v1/simulator/whatsapp/*` return `404`.

## 6. AI and jurisdictions

| Route | Access | Notes |
| :--- | :--- | :--- |
| `POST /api/v1/ai/classify`, `/ai/classify` | Signed in | `{"complaint_text": "..."}`. Advice only |
| `GET /api/v1/jurisdictions/corporations` | Public | Five corporations |
| `GET /api/v1/jurisdictions/wards?corporation_code=&q=&limit=&offset=` | Public | 369 wards |
| `GET /api/v1/jurisdictions/agencies` | Public | Agencies and helplines |

## 7. Planned, not built

| Routes | Planned in |
| :--- | :--- |
| `POST /api/v1/grievances/{id}/feedback` | Task 13 |
| `/api/v1/geo/resolve-point`, `/api/v1/geo/reverse`, coordinates on submission, paging | TG-04B |
| Assignment and work orders | TG-06 |
| `/api/v1/privacy/*` | TG-07 |
| `/api/v1/analytics/*` | Task 23 |
| `/api/v1/ai/duplicates`, `/api/v1/grievances/{id}/ai-override` | Tasks 16, 17 |
| `/api/v1/interop/*` (`dry_run`) | Task 09 |
