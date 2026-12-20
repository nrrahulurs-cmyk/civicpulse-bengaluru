# Security & Privacy Specification — CivicPulse Bengaluru

> **Version:** 3.3 (TG-09, 2026-12-16). Open risks are in the [audit](TG-01_AUDIT.md#5-security-risks-and-production-blockers)  
> **Standards Reference:** OpenID Connect 1.0 / OAuth 2.1 (PKCE S256, RS256 JWKS), RFC 6238 TOTP MFA, OWASP ASVS 4.0 Level 2, GIGW 3.0 Cybersecurity Chapter, DPDP Act 2023, CERT-In Logging & Incident Readiness  
> **Disclaimer:** Alignment is an engineering target for procurement readiness; internal security testing is **not** official government approval or STQC/CERT-In certification.

---

## 1. Standards-Based OIDC Identity, MFA, Session & Recovery Architecture (`ADR-011`)

1. **OIDC Provider & Asymmetric Verification (`app/auth/oidc.py`, `infra/oidc/civicpulse-realm.json`):**
   - Replaced custom symmetric HMAC token signing (`auth.key`) with standards-compliant OIDC Discovery (`/.well-known/openid-configuration`), **PKCE (`S256`)**, and **RS256 JWKS** verification (`PyJWT` + `cryptography`).
   - Production (`APP_ENV=production`) mandates `OIDC_MODE=external` (Keycloak / e-Pramaan HTTPS issuer) and forbids embedded dev IdP endpoints (`404`).
2. **Password Storage (`app/auth/passwords.py`):** `bcrypt` cost `>= 12`; minimum `10` characters requiring uppercase, lowercase, digit, special character, non-email-substring, and common-password rejection.
3. **Administrator MFA (`app/auth/mfa.py`):** Mandatory **RFC 6238 TOTP** (`Fernet`-encrypted secret at rest + 8 `SHA-256` single-use backup recovery codes) for `gba_admin` and `corp_admin`; un-enrolled admins are blocked from all protected admin/operational APIs (`403`) until verified.
4. **Approved Officer Onboarding (`officer_onboarding_requests`):** Self-registered citizens receive strictly `citizen` role; staff accounts require administrative approval (`corp_admin` bounded to own corporation and non-admin/non-auditor roles; `gba_admin` authority-wide) plus single-use time-limited activation tokens.
5. **Session Cookies, Rotation & Revocation (`user_sessions`):**
   - `cp_access` (`15 min`, RS256 OIDC/BFF JWT) & `cp_refresh` (`7 day` opaque secret, `SHA-256` hashed) delivered as `HttpOnly`, `SameSite=Lax`, `Path=/` (`Secure` in `production`); `X-CSRF-Token` validated on cookie-authenticated mutations.
   - `token_family_id` + `previous_refresh_token_hash` detect refresh token replay and revoke the entire session family (`401`). Explicit logout, `logout-all`, self-service session deletion, and admin forced revocation immediately invalidate sessions.
6. **Account Recovery & Brute-Force Protection:** Single-use `15-minute` `account_recovery_tokens` with anti-enumeration responses (`202`) revoke all active sessions on reset; sliding-window rate limiter + `5`-strike `15-minute` account lockout return `429` with `Retry-After`.
7. **Zero Production Demo Credentials (`seed_dev.py`, `config.py`):** Hardcoded demo passwords removed from seeding/runtime modules; `APP_ENV=staging|production` blocks `SEED_DEMO_DATA=true`, validates secret entropy (`AUTH_SECRET`, `MFA_ENCRYPTION_KEY`), and deactivates any leftover `is_demo=True` accounts.

---

## 2. Granular RBAC & Jurisdiction Scope Guards

Every protected route derives identity exclusively from verified `current_user` (never from URL `citizen_id` or client-supplied role flags):
- `citizen`: `grievance.citizen_id == current_user.user_id`
- `field_worker`: `grievance.assigned_field_worker_id == current_user.user_id`
- `ward_officer`: `grievance.ward_id in caller_ward_ids` and `grievance.corporation_id in caller_corp_ids`
- `dept_officer`: `grievance.corporation_id in caller_corp_ids` and `grievance.department_id in caller_dept_ids` (plus ward filter if assigned)
- `supervisor` / `corp_admin`: `grievance.corporation_id in caller_corp_ids`
- `gba_admin` / `auditor`: full metropolitan visibility (`auditor` strictly read-only on operational state).

---

## 3. HTTP Security Headers & Transport Hygiene

| Where | Content security policy |
| :--- | :--- |
| API | Nothing may load. Uploaded files may show only themselves |
| Citizen and officer pages (`frontend/serve.py`) | Scripts only from the site's own files. Connections only to the API and OpenStreetMap |
| Next.js apps | Own files, plus the inline scripts that Next.js adds |

- All three also send `nosniff`, `X-Frame-Options: DENY` and a referrer policy.
- The API sends `Strict-Transport-Security` in staging and production.
- Inline styles are still allowed, because the pages use style attributes.
- A production web server for the pages must send the same headers (`TG-08`).
- **CORS:** an explicit list (`ALLOWED_ORIGINS`), never `*`, which staging and production refuse.

**Caller addresses.** `X-Forwarded-For` is believed only from the addresses in `TRUSTED_PROXIES`. Sign-in limits are kept in memory and reset on restart. The lock after five failed attempts is in the database and stays.

**Audit log.** Writers take turns, so the hash chain cannot fork. `GET /api/v1/audit/verify` finds changed, removed or inserted events. It cannot detect removal of the newest events, or a full rewrite by someone who controls the database. Events from before TG-02 do not cover the actor ID, organisation or request ID.

**Telegram.** The bot token is only in the git-ignored `.env`. The logger removes anything shaped like a token, and errors never contain a request address. Received updates are encrypted until processed. Webhook mode checks a secret before reading the request.

---

## 4. Media Upload & DPDP Act 2023 Compliance

- **Upload Pipeline:** `10 MB` cap, Pillow `verify()` + full image re-encode removing all EXIF/XMP/IPTC tags, `sha256` integrity hash, randomized UUID path, non-executable storage.
- **DPDP Consent & Notice (planned, `TG-07`. Telegram already records acceptance of its notice, now version `telegram-privacy-v2`):** Bilingual Kannada/English consent notice recorded in `consent_records` with `policy_version`, `purpose`, `granted_at`, and hashed IP.
- **Right to Access & Erasure (planned, `TG-07`):** Self-service JSON export (`/api/v1/privacy/export`) and password-confirmed account erasure (`/api/v1/privacy/erase`) that anonymizes citizen PII while preserving aggregate civic stats and hash-chained `audit_logs`.

---

## 5. TG-09 Production Hardening, Abuse Defense & Prompt-Injection Controls (2026-12-16)

- **`FREE_ONLY=true` Cost & Endpoint Enforcement (`app/core/config.py`, `app/telegram/client.py`, `app/ai/hosted_reader.py`):** Startup validation blocks non-local `LOCAL_LLM_BASE_URL` and `:cloud`/`-cloud` tags; Telegram Bot API client hard-blocks `allow_paid_broadcast` and Stars/invoice methods (`ValueError`); optional Workers Free AI verifies empty `/subscriptions` before every request.
- **Citizen Data Minimization (`app/services/redaction.py`, `app/messaging/conversation.py`):** Telegram is treated strictly as an external communication channel. Aadhaar, PAN, UPI IDs, Luhn-validated payment cards, IFSC codes, bank account numbers, emails, and phone numbers are redacted **before** persisting `WhatsAppMessage` rows or invoking AI; citizens who accidentally paste ID/financial credentials receive a bilingual privacy warning reiterating that CivicHelp never requests Aadhaar or financial credentials.
- **Prompt-Injection Defense (`app/services/redaction.py`, `app/ai/civic_ai.py`):** `sanitize_for_llm()` strips control characters, prompt-override directives (`ignore previous instructions`, chat-template delimiters, role prefixes), and XML tag escapes before enclosing untrusted citizen text inside `<citizen_report>...</citizen_report>` tags; model outputs remain strictly advisory and allow-list validated against `CATEGORIES` and `HAZARDS`.
- **Telegram Abuse & Flood Protection (`app/telegram/webhook.py`, `app/telegram/inbox.py`):** Webhook endpoint enforces IP sliding-window rate limiting (`429` + `Retry-After`) prior to body parsing; inbox processor enforces per-sender sliding-window flood limits (`TELEGRAM_USER_RATE_LIMIT_MAX`, default `30/60s`), shedding excess bursts without exhausting DB/AI and sending at most one bilingual cooldown notice per window.
- **Monitoring, Tracing & Audit Verification (`app/core/monitoring.py`, `app/core/middleware.py`, `routers/admin.py`):** W3C `traceparent` + `X-Request-ID` propagated on every request; `GET /api/v1/audit/verify` and `GET /api/v1/admin/monitoring/summary` restricted to city-wide `gba_admin` / `auditor` (`audit:read`). See [Production Deployment Guide](PRODUCTION_DEPLOYMENT.md) for deployment, backup-restore verification, secret rotation, rollback, and Indian regulatory review.
