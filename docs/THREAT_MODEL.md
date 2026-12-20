# Threat Model — CivicPulse Bengaluru (STRIDE & OWASP API Top 10)

> **Version:** 4.0 (TG-01, 2026-12-14: Telegram channel added, WhatsApp threats closed by removal, control status corrected)

---

## 1. Trust Boundaries

1. **TB-1 (Telegram Bot API ↔ Telegram worker):** Untrusted messages and files, repeated updates, prompt injection in complaint text, loss or theft of the bot token. By default the app calls Telegram, and nothing public receives messages. Webhook mode adds one public route that needs a secret.
2. **TB-2 (Citizen Web / Gov Command Centre / Field PWA ↔ FastAPI API Gateway):** Unauthenticated requests, XSS payloads, CSRF vectors, offline IndexedDB tampering, BOLA/IDOR & privilege escalation attempts.
3. **TB-3 (FastAPI Domain Layer ↔ PostgreSQL/PostGIS/pgvector & Local Storage):** Multi-corporation cross-tenant reads (`NOBYPASSRLS`), polyglot file uploads, GPS EXIF privacy leaks, audit log tampering.
4. **TB-4 (FastAPI ↔ External Nominatim / Local Ollama & Whisper):** Out-of-bounds coordinates, SSRF, excessive reverse-geocode bursts, prompt injection / malformed JSON from local LLMs.

---

## 2. STRIDE + OWASP API Top 10 Threat Register

| Threat ID | Category / OWASP | Attack Vector | Control & Status | Verification Task |
| :--- | :--- | :--- | :--- | :---: |
| **TM-01** | Disclosure / **API1 BOLA (IDOR)** | Cross-citizen / unauthenticated grievance, notification, stats, or upload access | **Closed (Task 05):** `get_current_principal` + `authorize_grievance_scope` + guarded `/uploads/*` (`401`/`403`) | **Verified T05** + T26 |
| **TM-02** | Elevation / **API5 BFLA** | Lower-role officer rejecting tickets, accessing another Corp/Ward, or `corp_admin` granting `gba_admin` | **Closed (Task 05):** DB `RolePermission` + `staff_scopes` + PostgreSQL RLS + `_assert_corp_admin_boundary` | **Verified T05** + T26 |
| **TM-03** | Tampering / **Stored XSS** | Script in complaint text runs in a portal page | **Fixed (TG-02):** all portal text is escaped, and the page policy blocks inline scripts | **TG-02** |
| **TM-04** | Spoofing / **CSRF** | Cross-origin state mutation using cookie auth | **Closed (Task 05):** `SameSite=Lax` + `X-CSRF-Token` validated against `user_sessions.csrf_token_hash` | **Verified T05** |
| **TM-05** | Spoofing / **API2 Broken Auth** | Weak HMAC tokens, 4-char passwords, brute force, stale tokens post-logout/reset, prod demo logins | **Closed (Task 05):** OIDC RS256 JWKS + PKCE, Admin TOTP MFA, `>= 10`-char complexity, 5-strike lockout, refresh family revocation, demo creds purged | **Verified T05** |
| **TM-06** | Disclosure / **EXIF Leak** | A photo reveals the citizen's home or device | **Closed:** web and Telegram photos are re-encoded without metadata, and `/uploads` needs access to the complaint | **Verified** `test_media_and_ai.py`, `test_telegram_channel.py` |
| **TM-07** | Tampering / **Polyglot Upload** | A disguised file sent by web or Telegram | **Closed:** content is decoded and checked, not the name. Served with `nosniff` | **Verified** `test_grievance_channels.py` |
| **TM-08** | Repudiation / **Audit Tamper** | Changing a status or deleting records without a trace | **Mostly fixed (TG-02):** writers take turns, and `/api/v1/audit/verify` finds changes. A database owner could still rewrite the whole chain | **TG-02** |
| **TM-09** | Integrity / **AI Misrouting** | `"no live wire"` triggers Critical or prompt injection alters routing | Negation-aware scorer + `advisory_only=True` + strict JSON validation on local `gemma3:4b`/`llama3.2:1b` | Tasks 16–18 |
| **TM-10** | Privacy / **External Map Service** | The browser sends the citizen's coordinates to OpenStreetMap | **Partly fixed (TG-02):** coordinates are sent only after a notice and a button press. A server-side proxy is still planned | Task 08, **TG-02** |
| **TM-11** | Spoofing / **Forged Messages** | Someone posts fake messages as a citizen | **Closed:** polling has no public endpoint. The webhook needs a secret of at least 32 characters, compared in constant time, and is `404` when off. Each ID is processed once | **Verified** `test_telegram_infrastructure.py` |
| **TM-12** | Injection / **LLM Prompt Injection** | Instructions hidden in a complaint or transcript | Local model has no tools or database access, its output is validated, and it only advises | `test_media_and_ai.py`, Task 18 |
| **TM-13** | Spoofing / **Account Link Hijack** | Reading another citizen's complaint from Telegram | **Closed for tracking:** lookup is limited to the sender's own complaints. Linking web and Telegram accounts is not built and will need proof of both | **Verified** `test_grievance_channels.py`, Task 12 |
| **TM-14** | Disclosure / **Bot Token Theft** | A stolen token lets someone read and send as the bot | Token only in git-ignored settings, removed from every log line, entered by hidden prompt. Revoke it with @BotFather if exposed | **Verified** `test_telegram_channel.py` |
| **TM-15** | Disclosure / **Identity Key Loss** | Loss or change of `MESSAGING_IDENTITY_KEY` disconnects every conversation. A leak weakens the hashed identities | Production refuses a short or missing key. Back it up separately from the database | **Verified** `test_core_infrastructure.py` |
| **TM-16** | Elevation / **Database Superuser** | A query flaw reads all tables, because the app's login skips row rules | **Open, production blocker.** `civicpulse_app` exists and is tested but is not used by the running app | **TG-08** |
| **TM-17** | Denial / **Rate Limit Bypass** | A caller fakes `X-Forwarded-For` to avoid sign-in limits | **Fixed (TG-02):** only addresses in `TRUSTED_PROXIES` may report a caller's address | **TG-02** |
| **TM-18** | Tampering / **Third-Party Script** | A changed CDN file runs in the complaint form | **Fixed (TG-02):** `exifr` 7.1.3 is served from `frontend/vendor/` | **TG-02** |
| **TM-22** | Tampering / **Double Filing** | Repeated taps or a repeated delivery create duplicate complaints | **Closed:** a unique `intake_key` per confirmed summary, a lock on the citizen's session during each turn, and updates processed once | **Verified** `test_telegram_registration.py`, and 12 parallel users on PostgreSQL (`test_telegram_registration_live.py`) |
| **TM-23** | Information / **Draft Exposure** | A database reader sees unfinished reports with text and map pins | **Mitigated:** drafts are encrypted with the messaging key and expire after a day. Filed complaints and message history are readable by the app, as before | **Verified** `test_telegram_registration.py`, live database |
| **TM-20** | Information / **Wrong Helpline** | The bot gives a wrong or outdated emergency number | **Mitigated:** numbers come only from `helplines.py`, each with its official source and check date, and a test checks that every number has a source. Unconfirmed numbers are left out | **Verified** `test_telegram_conversation.py`. Recheck the sources every six months |
| **TM-21** | Information / **Name in Messages** | The citizen's Telegram first name is shown to staff | **Accepted:** the name is used to greet the citizen and is not saved as a field. It is inside the bot's saved greeting replies, which staff can read in the conversation | `TG-07` to review |
| **TM-19** | Denial / **Outage Loses Messages** | Telegram keeps unread messages for at most 24 hours | An update is saved before it is acknowledged, so a crash loses nothing. An outage over 24 hours is accepted for the project. Hosting that stays on is needed for production | **TG-08** |
