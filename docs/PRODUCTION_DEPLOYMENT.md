# Production Deployment, Operations & Compliance Guide — CivicPulse Bengaluru (CivicHelp)

> **Version:** 1.0 (TG-09, 2026-12-16)  
> **Scope:** Reliable, continuously available, zero-cost (`FREE_ONLY=true`) public Telegram & web civic operations independent of Antigravity or any interactive IDE/terminal session.  
> **Non-Certification Disclaimer:** Internal engineering verification, threat modeling, and automated security testing described in this repository are **NOT** official Indian government approval, STQC certification, CERT-In empanelled audit certification, or NIC/MeghRaj hosting clearance. Any government pilot or public launch requires independent formal audit, legal review, and explicit operator approval.

---

## 1. Hosting & Infrastructure Options Evaluation

CivicPulse Bengaluru retains its existing modular stack (**FastAPI + PostgreSQL 16/PostGIS/pgvector + standalone/embedded Telegram worker + Nginx reverse proxy + local Whisper/Ollama**) with zero vendor lock-in.

| Option | Monthly Cost | Persistent PostgreSQL + Uploads | Continuous 24/7 Telegram | Limitations & Trade-Offs | Recommended Use |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **A. Free PaaS Tiers** (Render Free, Fly Free, Railway Trial, Koyeb Free) | ₹0 (temporary / capped) | Ephemeral local disk; free Postgres expires/sleeps or caps at 256 MB–1 GB | **Poor** — instances sleep after idle timeout (drops polling; cold-start timeouts break webhooks); no local Ollama/Whisper RAM | Strict RAM (512 MB), ephemeral filesystem wipes `/uploads`, DB expiry, foreign data residency (outside India) | **Not recommended** for continuous government civic operations |
| **B. Self-Hosted Local Workstation (MacBook Air M4 / Always-On Mini PC)** | ₹0 (existing hardware) | Full local PostgreSQL 16 + PostGIS + pgvector & NVMe evidence storage | **Good while powered/online** via `launchd` (`infra/launchd/in.bengaluru.civicpulse.api.plist`) or Docker `restart: unless-stopped`; independent of Antigravity | Stops if laptop sleeps, lid closes, power/ISP drops; consumer residential uplink; `16 GiB` RAM + low free disk requires careful retention & Ollama `keep_alive=5m`; polling mode avoids exposing home IP | **Best ₹0 pilot & local soak-test setup** (never depends on Antigravity remaining open) |
| **C. Existing Linux Server / Free-Tier Always-On ARM VM** (e.g., Oracle Cloud Always Free A1 in Mumbai/Hyderabad region, or university/civic org Linux host) | ₹0 (if already provisioned) | Full persistent block volume, automated `pg_dump` backups, systemd or Docker Compose | **Strong** — `systemd` or `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d` with permanent TLS HTTPS webhook (`443`) via Nginx/Caddy | Cloud free tiers have reclaim policies for idle accounts, no SLA, CPU-only inference (slower Whisper/LLM unless quantized or disabled), operator must manage OS patches | **Best ₹0 public pilot** when explicit operator approval is granted |
| **D. Government Pilot Infrastructure (NIC / MeghRaj / Karnataka State Data Centre — KSDC)** | Government-provisioned | Managed PostgreSQL HA, encrypted object storage, Indian data residency, STQC/CERT-In audit path | **Production-grade** — HA API replicas behind Gov load balancer + leased `telegram-worker` + external e-Pramaan/Keycloak OIDC | Requires formal departmental sponsorship, procurement approval, STQC/CERT-In VAPT, and authorized agency integration | **Target architecture for official GBA/municipal deployment** |

> **Approval Policy:** No paid services are purchased and no public internet deployment is executed without explicit operator approval.

---

## 2. Architecture for Continuous Operation (Independent of Antigravity)

The Telegram bot and API must **never** depend on Antigravity or an interactive shell remaining open. Three supervised topologies are provided out of the box:

### 2.1 Production Docker Compose (`docker-compose.yml` + `docker-compose.prod.yml`)
- **`postgres`**: PostgreSQL 16 + PostGIS + pgvector with persistent `pgdata` volume, `restart: unless-stopped`, `json-file` log rotation (`10m × 5`), and `pg_isready` healthcheck.
- **`api`**: FastAPI server with `APP_ENV=production`, `FREE_ONLY=true`, `ENABLE_EMBEDDED_TELEGRAM_WORKER=false`, `SEED_DEMO_DATA=false`, `no-new-privileges:true`, and `/readyz` healthcheck.
- **`telegram-worker`**: Dedicated supervised process (`python -m workers.telegram_worker_main`) holding PostgreSQL advisory `BotLease` (`pg_try_advisory_lock`), processing durable `telegram_updates` inbox rows, draining rate-limited outbox replies, running 60-second SLA escalation sweeps, and writing `/tmp/civicpulse_worker_alive` heartbeats for Docker healthchecks.
- **`nginx`**: Reverse proxy on fixed internal `edge` network (`172.30.250.2`) trusted via `TRUSTED_PROXIES`.

Validate configuration without starting containers:
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml config -q
```

### 2.2 Linux `systemd` Supervision (Existing Server / VPS / KSDC VM)
Ready-to-use hardened unit templates (`NoNewPrivileges=true`, `PrivateTmp=true`, `ProtectSystem=strict`, `Restart=always`):
- [`infra/systemd/civicpulse-api.service`](../infra/systemd/civicpulse-api.service)
- [`infra/systemd/civicpulse-telegram-worker.service`](../infra/systemd/civicpulse-telegram-worker.service)

### 2.3 macOS `launchd` Supervision (Existing MacBook / Mac Mini)
Ready-to-use `LaunchAgent` template (`RunAtLoad=true`, `KeepAlive` on crash, independent of Antigravity or Terminal):
- [`infra/launchd/in.bengaluru.civicpulse.api.plist`](../infra/launchd/in.bengaluru.civicpulse.api.plist)

---

## 3. Telegram Receiving Modes: Polling vs Permanent HTTPS Webhook

Configured via a single mutually-exclusive variable (`TELEGRAM_MODE=polling|webhook`) so both can never run simultaneously:

1. **Supervised Long Polling (`TELEGRAM_MODE=polling`):**
   - Calls `deleteWebhook(drop_pending_updates=False)` on startup and persists updates to `telegram_updates` BEFORE advancing the polling `offset`.
   - Zero public inbound ports required (ideal behind residential NAT or private networks).
2. **Permanent HTTPS Webhook (`TELEGRAM_MODE=webhook`):**
   - Requires `TELEGRAM_WEBHOOK_URL=https://<public-host>/api/v1/webhooks/telegram` (ports `443`, `80`, `88`, or `8443` only) and `TELEGRAM_WEBHOOK_SECRET` (`32–256` URL-safe chars).
   - `POST /api/v1/webhooks/telegram` enforces IP sliding-window rate limiting (`429` + `Retry-After`), constant-time `X-Telegram-Bot-Api-Secret-Token` validation (`403`), `1 MiB` body cap (`413`), and durable database commit BEFORE returning `200 OK` (returns `503` on DB failure so Telegram retries safely).

---

## 4. `FREE_ONLY` Hard Mode (₹0 Cost Guarantee)

`FREE_ONLY=true` is enabled by default in `Settings`, `.env.example`, `docker-compose.yml`, `docker-compose.prod.yml`, and all OS supervisor units:
1. **Local LLM Guard (`app/core/config.py`, `app/ai/civic_ai.py`):** Rejects any non-local `LOCAL_LLM_BASE_URL` (must be `127.0.0.1`, `::1`, `localhost`, `ollama`, or `host.docker.internal`) and forbids `:cloud` / `-cloud` model tags at startup.
2. **Hosted Free-Tier Guard (`app/ai/hosted_reader.py`):** Optional Cloudflare Workers AI opt-in is disabled by default (`CLOUDFLARE_AI_ENABLED=false`) and dynamically checks `GET /subscriptions` for an empty subscription list (`total_count == 0`, `result == []`) prior to every inference call.
3. **Telegram Zero-Spend Guard (`app/telegram/client.py`):** Hard-blocks `allow_paid_broadcast` and all Telegram Stars/invoice APIs (`sendInvoice`, `createInvoiceLink`, `sendPaidMedia`, `refundStarPayment`, `getStarTransactions`, `editUserStarSubscription`) with `ValueError` before any HTTP call is made.
4. **Runtime Visibility:** `/healthz`, `/readyz`, and `/api/v1/admin/monitoring/summary` explicitly report `"free_only": true`.

---

## 5. Health Checks, Monitoring, Tracing & Error Alerts

- **Liveness:** `GET /healthz` (`/api/v1/healthz`) -> `200 OK` with `service`, `version`, `environment`, and `free_only`.
- **Readiness:** `GET /readyz` (`/api/v1/readyz`) -> verifies live PostgreSQL `SELECT 1`, writable evidence `upload_dir`, ML classifier model file, Bengaluru SHA-256 ward manifest (`369` official wards), `free_only`, and `telegram_worker` state (`503` if degraded).
- **Structured JSON Logs & Tracing (`app/core/logging.py`, `app/core/middleware.py`):** Every HTTP request emits structured JSON logs with `request_id` (`X-Request-ID`) and W3C `trace_id` (`traceparent` header propagated/minted) while automatically redacting any Telegram bot-token shaped strings.
- **Monitoring & Error Alerts (`app/core/monitoring.py`, `GET /api/v1/admin/monitoring/summary`):** Restricted to city-wide `gba_admin` / `auditor` (`audit:read`). Reports uptime, HTTP request/5xx/429 totals, p50/p95 latency, Telegram inbox/outbox queue depths, unreachable chat counts, open grievances, total audit events, and sanitized recent alerts. Optional `ALERT_WEBHOOK_URL` dispatches sanitized JSON alerts asynchronously without PII or tokens.

---

## 6. Deployment, Backup/Restoration, Secret Rotation & Rollback Runbooks

### 6.1 Deploy & Rollback
- **Deploy:** `bash infra/scripts/deploy_prod.sh` — validates `FREE_ONLY=true` and Compose config, records rollback commit in `.deploy_state/previous_commit`, creates a pre-deploy SHA-256 verified PostgreSQL backup, starts services, runs `alembic upgrade head`, and polls `/readyz`.
- **Rollback:** `bash infra/scripts/rollback_prod.sh [--alembic-target <rev>] [--restore-db <dump_file>]` — restores previous recorded commit, optionally downgrades Alembic or restores verified dump via `restore_pg.sh`, rebuilds containers, and verifies `/readyz`.

### 6.2 Backups & Automated Restore Verification
- **Backup:** `bash infra/scripts/backup_pg.sh ./backups` -> PostgreSQL custom-format dump (`--format=custom --no-owner`, preserving PostGIS, pgvector, and RLS policies) + `.sha256` manifest.
- **Restore:** `bash infra/scripts/restore_pg.sh <dump_file>` -> verifies SHA-256 checksum prior to `pg_restore`.
- **Automated Restore Drill:** `bash infra/scripts/verify_backup_restore.sh` -> takes live backup, validates SHA-256, restores into an isolated scratch PostgreSQL database, verifies exact row-count parity (`organizations`, `wards`, `grievances`, `audit_events`) and cryptographic `audit_events` digest parity, then drops the scratch DB and removes temporary files. Set `STRICT_AUDIT_CHAIN=true` in production to fail if any historical link break exists.

### 6.3 Secret Management & Token Rotation
- Never commit `.env` or secret files. Store production secrets in mode-`0600` files or a secret manager (HashiCorp Vault / systemd `LoadCredential` / Docker secrets).
- **Rotatable secrets (`AUTH_SECRET`, `TELEGRAM_WEBHOOK_SECRET`):**
  ```bash
  bash infra/scripts/rotate_secrets.sh --target all-rotatable
  ```
  Restart `api` and `telegram-worker` after updating `.env`; `telegram-worker` automatically calls `setWebhook` with the new secret. Existing API sessions will require fresh login after `AUTH_SECRET` rotation.
- **Bot token (`TELEGRAM_BOT_TOKEN`):** Rotate via `@BotFather` (`/revoke`), update `.env`, and restart `api` + `telegram-worker`.
- **Non-rotatable / migration-gated keys:**
  - `MESSAGING_IDENTITY_KEY`: **Never** change in place without a planned re-keying migration — changing it disconnects existing citizen Telegram digests.
  - `MFA_ENCRYPTION_KEY`: Requires a maintenance window re-encrypting `officers.mfa_secret_encrypted` using old + new key.

---

## 7. Outage Recovery (Telegram & AI)

- **Telegram Outage:** Inbound updates are durably stored in `telegram_updates` before acknowledgment; interrupted claims (`claimed_at`) are released on worker startup (`release_claims`) or after `_CLAIM_TIMEOUT` (10 min). Outbound replies experiencing network errors (`ConnectError`/`ConnectTimeout`) or `429 Too Many Requests` remain `queued` with exponential backoff (`dispatch_ready_at`, honoring `retry_after`) and deliver automatically when Telegram recovers. Permanent `403`/`400` blocked/deleted chats are marked unreachable gracefully and re-enabled automatically if the citizen messages again.
- **AI Outage (Ollama / Whisper / Optional Workers AI):** All AI modules are strictly advisory (`advisory_only=true`). If Ollama or hosted free-tier AI times out or returns 5xx/429, `civic_ai.py` and `intake_extractor.py` transparently fall back to the local deterministic TF-IDF/rule classifier with zero lost complaints. If Whisper is unavailable, audio evidence is retained securely and citizens are prompted for a short text description.

---

## 8. Indian Privacy, Cybersecurity & Government Deployment Review

> **Important:** The checklist below tracks engineering alignment against applicable Indian frameworks. It does **not** constitute legal advice or official government certification.

| Framework / Requirement | Implemented Engineering Controls | External / Pre-Launch Prerequisites |
| :--- | :--- | :--- |
| **DPDP Act 2023** (Digital Personal Data Protection Act) | Explicit bilingual Kannada/English consent (`telegram-privacy-v2`) recorded before saving complaint content; citizen data minimization (Telegram never requests Aadhaar, PAN, bank accounts, or card credentials; accidental pastes are redacted **before** DB storage and AI inference with a bilingual privacy warning); encrypted citizen identifiers & transient drafts; bounded evidence/update retention (`expire_updates`, `expire_staged_evidence`). | Publish formal Data Fiduciary Privacy Notice, appoint Grievance Officer/DPO contact, complete self-service web `/api/v1/privacy/{export,erase}` (`Task 11`), and obtain legal sign-off. |
| **CERT-In Directions (28 Apr 2022)** | Structured JSON logs with UTC ISO-8601 timestamps, `request_id`, `trace_id`, and sanitized alerts; SHA-256 hash-chained append-only `audit_events` with city-wide tamper detection (`GET /api/v1/audit/verify`). | Configure host NTP sync to NIC/NPL IST/UTC time servers, ship logs to immutable central storage with **180-day** Indian retention, and establish a 6-hour CERT-In incident reporting runbook. |
| **GIGW 3.0 & OWASP ASVS L2** | Mandatory admin RFC 6238 TOTP MFA (`Fernet`-encrypted secrets), approved officer onboarding, 8-role RBAC + PostgreSQL `NOBYPASSRLS` row-level security, CSP/HSTS/`nosniff`/`DENY` headers, EXIF-stripping Pillow re-encode + ClamAV support, per-IP and per-sender abuse rate limiting, prompt-injection sanitization + XML data fencing (`<citizen_report>`). | Independent CERT-In empanelled VAPT audit, GIGW 3.0 / WCAG 2.1 AA accessibility audit, and STQC quality certification prior to official government branding. |
| **NIC / MeghRaj & Data Residency** | Containerized, vendor-independent open-source stack (`PostgreSQL 16`, `FastAPI`, `Keycloak/e-Pramaan` external OIDC in production). | Host PostgreSQL, uploads, backups, and external OIDC inside India (MeghRaj / KSDC / Indian region) and note explicitly in privacy notices that Telegram Bot API relays messages through Telegram's global infrastructure. |

---

## 9. Known Limitations of Free Hosting & Local Hardware

1. **Telegram External Channel Boundary:** Telegram is an external consumer messaging service whose servers operate outside Indian government networks. Citizens are explicitly warned not to send Aadhaar numbers, banking details, or sensitive personal records over Telegram.
2. **Local Hardware Constraints (MacBook Air M4, 16 GiB RAM):** Running PostgreSQL, FastAPI, Whisper `turbo`, and Ollama `gemma3:4b` concurrently on a single laptop requires short `LOCAL_LLM_KEEP_ALIVE=5m` and strict disk monitoring (low free disk can halt PostgreSQL WAL writes or backup dumps). A laptop also halts when asleep, offline, or rebooted without power.
3. **Free Cloud VM / PaaS Constraints:** Free cloud tiers offer no uptime SLA, may reclaim idle VMs, lack GPUs (making local 4B LLM inference slow on CPU), and may reside outside India unless explicitly provisioned in Mumbai/Hyderabad regions.
4. **In-Memory Rate Limiters:** Sliding-window HTTP and per-sender Telegram flood counters reset on process restart (5-strike login lockouts and `telegram_updates` deduplication persist in PostgreSQL). Multi-replica horizontal scaling should back rate limits with shared Redis/PostgreSQL if deployed behind a load balancer.
5. **ClamAV Signatures:** Malware scanning requires current ClamAV virus definitions mounted at `CLAMAV_DATABASE_PATH` in production containers.
