# Database Design & ERD — CivicPulse Bengaluru

> **Version:** 5.2 (TG-02B, 2026-12-14). The diagram was generated from the models' foreign keys.  
> **Current migration:** `0018_grievance_intake_key` (PostgreSQL 16, PostGIS, pgvector).

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ ORGANIZATIONS : parent_of
    ORGANIZATIONS ||--o{ JURISDICTIONS : governs
    ORGANIZATIONS ||--o{ WARDS : serves
    ORGANIZATIONS ||--o{ OFFICERS : employs
    ORGANIZATIONS ||--o{ STAFF_SCOPES : limits
    ORGANIZATIONS ||--o{ OFFICER_ONBOARDING_REQUESTS : receives
    ORGANIZATIONS ||--o{ SLA_POLICIES : sets
    ORGANIZATIONS ||--o{ GRIEVANCES : handles
    ORGANIZATIONS ||--o{ ASSETS : owns
    JURISDICTIONS ||--o{ WARDS : contains
    JURISDICTIONS ||--o{ GRIEVANCES : covers
    WARDS ||--o{ GRIEVANCES : locates
    WARDS ||--o{ ASSETS : locates
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : granted_by
    OFFICERS ||--o{ STAFF_SCOPES : holds
    OFFICERS ||--o{ ASSIGNMENTS : receives
    OFFICERS ||--o{ WORK_ORDERS : carries_out
    OFFICERS ||--o{ NOTIFICATIONS : receives
    SLA_POLICIES ||--o{ GRIEVANCES : sets_deadline
    CITIZENS ||--o{ GRIEVANCES : submits
    CITIZENS ||--o{ APPEALS : files
    CITIZENS ||--o{ NOTIFICATIONS : receives
    CITIZENS ||--o{ WHATSAPP_SESSIONS : talks_in
    GRIEVANCES ||--o{ GRIEVANCES : duplicate_of
    GRIEVANCES ||--o{ ATTACHMENTS : has
    GRIEVANCES ||--o{ AI_EVALUATIONS : has
    GRIEVANCES ||--o{ APPEALS : has
    GRIEVANCES ||--o{ GRIEVANCE_STATUS_HISTORY : has
    CITIZENS ||--o{ GRIEVANCE_STATUS_HISTORY : owns
    ORGANIZATIONS ||--o{ GRIEVANCE_STATUS_HISTORY : owns
    GRIEVANCES ||--o{ NOTIFICATIONS : causes
    GRIEVANCES ||--o{ ASSIGNMENTS : has
    GRIEVANCES ||--o{ WORK_ORDERS : has
    GRIEVANCES ||--o{ WHATSAPP_MESSAGES : discussed_in
    WHATSAPP_SESSIONS ||--o{ WHATSAPP_MESSAGES : contains
    ASSETS ||--o{ WORK_ORDERS : needs

    GRIEVANCES {
        int grievance_id PK
        string tracking_code UK
        int citizen_id FK
        int org_id FK
        int ward_id FK
        string category_code
        string priority
        string status
        string source_channel "web or telegram, whatsapp for old records"
        float latitude
        float longitude
        datetime sla_due_at
    }
    WHATSAPP_SESSIONS {
        int session_id PK
        string channel "telegram, whatsapp for old records"
        string phone_hmac UK "keyed hash of the Telegram user ID"
        string business_user_id_encrypted "encrypted Telegram user ID"
        int citizen_id FK
        string current_state
        json draft_json
        bool status_updates_opted_in
        bool language_chosen
    }
    WHATSAPP_MESSAGES {
        int message_id PK
        int session_id FK
        int grievance_id FK
        string wa_message_id UK "blocks repeats"
        string direction
        string delivery_status
        json dispatch_spec_json "queued reply"
    }
```

`audit_events`, `user_sessions`, `account_recovery_tokens`, `oidc_auth_requests`, `retention_policies`, `whatsapp_webhook_events` and `telegram_updates` have no foreign keys, so they are not in the diagram. The `whatsapp_*` names are kept on purpose ([ADR-014](adr/ADR-014-telegram-replaces-whatsapp.md)).

**Row rules are not active in the running app.** It connects as `civicpulse`, a superuser. The restricted user `civicpulse_app` is tested but not used yet (`TG-08`). `assignments`, `work_orders` and `assets` are empty, and no feature writes to them.

---

## 2. Currently Implemented Tables (28)

| # | Table | Migration | Key Purpose & Security Controls |
| :-: | :--- | :---: | :--- |
| 1 | `organizations` | `0001` | GBA apex, 5 City Corporations (`WEST`, `NORTH`, `SOUTH`, `CENTRAL`, `EAST`), parastatals (`BWSSB`, `BESCOM`, `BDA`) |
| 2 | `jurisdictions` | `0001` | Corporation/authority spatial boundaries (`geom` `MultiPolygon, 4326`), `official_ward_count`, `dataset_version` |
| 3 | `wards` | `0001` | Bengaluru ward polygons & bounding boxes + dataset provenance (`source_dataset`, `dataset_version`) |
| 4 | `citizens` | `0001` + `0004` | Resident accounts + OIDC `(oidc_issuer, oidc_subject)`, DPDP erasure flags, lockout counters, `is_demo` |
| 5 | `officers` | `0001` + `0004` | Staff accounts + role, org/ward, OIDC identity, `mfa_enabled`, `mfa_secret_encrypted` (`Fernet`), `approved_by_officer_id` |
| 6 | `staff_scopes` | `0004` | Multi-scope `(org_id, jurisdiction_id, ward_id, role_code)` grants per officer |
| 7 | `officer_onboarding_requests` | `0004` | Admin-gated staff onboarding queue with single-use `activation_token_hash` |
| 8 | `account_recovery_tokens` | `0004` | Anti-enumeration hashed `15m` password recovery tokens (`used_at`, `expires_at`) |
| 9 | `oidc_auth_requests` | `0004` | Persisted OIDC `PKCE S256` state, nonce, and single-use authorization code hashes |
| 10 | `permissions` | `0001` | Normalized RBAC action catalog (`13` core permissions) |
| 11 | `role_permissions` | `0001` | Role-to-permission scopes (`own`, `assigned`, `ward`, `org`, `all`) across all 8 roles |
| 12 | `user_sessions` | `0001` + `0004` | `HttpOnly` cookie session ledger, `token_family_id` & `previous_refresh_token_hash` reuse guard, `csrf_token_hash`, `amr_json`, `mfa_verified` |
| 13 | `grievances` | `0001` + `0003` + `0007` + `0009` + `0014` + `0017` + `0018` | Core civic grievance record + PostGIS `location_geom`, `pgvector` `embedding(384)`, `sla_due_at`, `routing_disposition`, `source_channel` (`web`/`telegram`/`whatsapp`/`field_pwa`/`import`), `intake_dedup_hash`, `help_requested_at` (set when a Telegram citizen messages the staff, cleared by an officer reply), `intake_key` (unique, `tg:<session>:<summary code>`, so one confirmed Telegram summary files once), **PostgreSQL RLS** |
| 14 | `attachments` | `0001` + `0008` | Photo, video, audio and document evidence (`sha256_checksum`, `exif_stripped`, `media_kind`, transcript fields), **PostgreSQL RLS** |
| 15 | `assignments` | `0001` | Officer & field-worker active assignment history, **PostgreSQL RLS** |
| 16 | `work_orders` | `0001` | Dispatched field tasks & completion tracking, **PostgreSQL RLS** |
| 17 | `sla_policies` | `0001` | Category × priority SLA hours and L1/L2 escalation thresholds (`sla_hours > 0`) |
| 18 | `appeals` | `0001` | Citizen reopen/escalation/rejection appeal records, **PostgreSQL RLS** |
| 19 | `notifications` | `0001` | Bilingual EN/KN alerts + delivery status |
| 20 | `assets` | `0001` | Municipal spatial infrastructure assets (`location_geom`), **PostgreSQL RLS** |
| 21 | `ai_evaluations` | `0001` | Advisory AI classifications, `confidence`, attribution, and officer override fields, **PostgreSQL RLS** |
| 22 | `audit_events` | `0001` | Append-only SHA-256 hash-chained `prev_hash` / `entry_hash` governance audit log |
| 23 | `retention_policies` | `0001` | DPDP legal-basis retention & anonymization schedules |
| 24 | `whatsapp_sessions` | `0005`, `0006`, `0011`, `0012`, `0014`, `0017` | One conversation per citizen and channel: hashed and encrypted identity, language, `language_chosen` (the citizen picked it, so it no longer follows their messages), state, draft (encrypted, `enc1:` prefix, since TG-04), update opt-in. `phone_encrypted`, `chaos_config_json`, `is_interrupted` and `last_cloud_inbound_at` are no longer used |
| 25 | `whatsapp_messages` | `0005`, `0009` to `0013` | Message history and outbox. Unique `wa_message_id` and `officer_request_key` block repeats |
| 26 | `whatsapp_webhook_events` | `0005`, `0012`, `0013` | Retired. 49 simulated rows remain. Old failed payloads are cleared automatically |
| 27 | `grievance_status_history` | `0015` | Every status a complaint has had: from, to, who (type and ID), note and time. The app user can add and read rows, not change or delete them. **PostgreSQL RLS**. Filled for older complaints from their filing time and the audit log only |
| 28 | `telegram_updates` | `0016` | Inbox. Unique by bot and `update_id`, with status, attempts and last error. The content is encrypted, erased once processed, and kept at most 7 days after a failure |

---

## 3. Planned Schema Additions (Remaining Tasks)

| Planned Table | Task | Purpose |
| :--- | :---: | :--- |
| `interop_outbox` | `Task 09` | Parastatal/Open311 referral payloads (`INTEROP_MODE=dry_run`, no fake external IDs) |
| `grievance_feedback` | `Task 13` | Citizen 1–5 closure rating |
| `consent_records` | `Task 11` | Versioned EN/KN DPDP consent & legal-basis records (web and Telegram) |
| `ai_overrides` | `Task 16` | Structured immutable audit log for officer overrides of AI category/priority |
