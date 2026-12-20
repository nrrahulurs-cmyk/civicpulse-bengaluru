# Government Pilot Proposal — CivicPulse Bengaluru (CivicHelp)

> **Prepared For:** Greater Bengaluru Authority (GBA) & Bengaluru's Five City Corporations (North, South, East, West, Central)  
> **Proposal Type:** Open-Source, Zero-Licensing-Cost (`₹0` SaaS/API) Bilingual Civic Grievance & Municipal Intelligence Pilot  
> **Non-Affiliation Disclaimer:** CivicPulse Bengaluru (CivicHelp) is an independent engineering prototype and pilot candidate. It currently carries **no** official Government of Karnataka, GBA, or BBMP endorsement, affiliation, or STQC/CERT-In certification. Official branding, production hosting, and departmental integrations will proceed strictly upon formal government approval and independent security audit.

---

## 1. Executive Summary

Citizens in Bengaluru frequently hesitate to download dedicated municipal apps, struggle with English-only web forms, and lose visibility once a complaint is filed. **CivicHelp Bengaluru** solves this through a **messaging-first, Kannada-and-English civic grievance platform** backed by a single PostgreSQL/PostGIS municipal database and role-scoped government command dashboards:

- **Zero Citizen App Friction:** Citizens report potholes, garbage, drainage, water, streetlight, and public health issues directly via **Telegram (`@CivicHelpBengaluruBot`)** or an accessible web portal using plain Kannada, English, Kanglish, photos, voice notes, and GPS pins.
- **Bengaluru-Native Jurisdiction Intelligence:** Built on SHA-256-verified **369-ward delimitation boundaries** across **GBA + 5 City Corporations** (`WEST=112`, `NORTH=72`, `SOUTH=72`, `CENTRAL=63`, `EAST=50`) with PostGIS spatial ward lookup and agency routing guidance (`GBA`, `BWSSB`, `BESCOM`, `BDA`, `BTP`, `KSPCB`, `SAKALA`).
- **Human-in-the-Loop Local AI (`₹0` Paid AI APIs):** Local speech transcription (Whisper), bilingual classification, priority heuristics, and optional local Ollama (`gemma3:4b`) assist intake and triage strictly as **advisory recommendations** subject to human officer review.
- **Government-Grade Security & Transparency:** Standards-based OIDC (`RS256` JWKS / PKCE / Keycloak-ready for e-Pramaan federation), mandatory Admin TOTP MFA, 8-role RBAC + PostgreSQL `NOBYPASSRLS` row-level security, SHA-256 hash-chained tamper-evident audit logs, EXIF-stripped evidence handling, and DPDP Act 2023 data minimization.

---

## 2. Target Production Architecture

```mermaid
flowchart LR
    Citizen["Citizen (Telegram App / Web)"] -->|Kannada / English / Photo / Voice / GPS| TG["Telegram Bot API (Free Tier Only)"]
    TG -->|HTTPS Webhook or Supervised Polling| Worker["Supervised Telegram Worker (BotLease + Durable Inbox/Outbox + SLA Engine)"]
    CitizenWeb["Accessible Citizen Web"] --> Nginx["TLS Reverse Proxy (Nginx / Gov LB)"]
    StaffWeb["Admin & 5-Corp Municipal Portals"] --> Nginx
    Nginx --> API["FastAPI Modular Backend (OIDC + Admin MFA + 8-Role RBAC + FREE_ONLY)"]
    API --> PG[("PostgreSQL 16 + PostGIS + pgvector (RLS + SHA-256 Audit Chain)")]
    Worker --> PG
    API --> Storage[("Private Evidence Storage (EXIF-Stripped + ClamAV)")]
    Worker --> Storage
    Worker -.->|Advisory Only + Fallback| LocalAI["Local AI (Whisper + TF-IDF + Ollama Local)"]
    API -->|External OIDC RS256| OIDC["Keycloak / e-Pramaan IdP"]
```

### End-to-End Resolution Lifecycle

```mermaid
sequenceDiagram
    participant C as Citizen (Telegram)
    participant B as CivicHelp Worker & AI
    participant A as GBA Admin (MFA)
    participant M as Municipal Ward Officer
    C->>B: Report in Kannada/English + Photo/Voice + GPS
    B->>B: Redact PII, strip EXIF, resolve PostGIS Ward, advisory AI classify
    B->>C: Bilingual summary card (requires explicit "Yes, submit")
    C->>B: Taps "Yes, submit"
    B->>A: Durably commits Grievance + Audit Hash (auto-appears in Admin Portal)
    A->>M: Verifies/routes to Corporation & Ward Officer
    B-->>C: Automatic Telegram assignment notification
    M->>M: Dispatches Work Order, fixes issue, uploads Approved Resolution Photo (EN/KN)
    B-->>C: Automatic Resolved notification + Approved Photo + 1-5 Star Rating buttons
    C->>B: Rates 1-5 Stars OR clicks "Not fixed, reopen" / Escalates
```

---

## 3. Budget & Total Cost of Ownership (`₹0` Software & Messaging Licenses)

| Component | Solution | Licensing / Per-Message Cost |
| :--- | :--- | :--- |
| Citizen Messaging Channel | Official Telegram Bot API (`FREE_ONLY=true` blocks paid broadcasts & Stars) | **₹0** |
| Backend, Database, GIS & Vector | Python FastAPI, PostgreSQL 16, PostGIS 3.7, pgvector | **₹0** (Open Source) |
| Identity & MFA | Keycloak / e-Pramaan OIDC + RFC 6238 TOTP | **₹0** (Open Source) |
| Local AI & Speech | scikit-learn TF-IDF, local Whisper, local Ollama (`gemma3:4b`) | **₹0** |
| Hosting (Pilot Phase) | Existing Karnataka State Data Centre (KSDC) / NIC MeghRaj VM | Uses existing government compute |

---

## 4. Proposed 8-Week Pilot Execution Plan

1. **Weeks 1–2 — Infrastructure & Security Readiness:**
   - Provision isolated PostgreSQL + API + `telegram-worker` inside KSDC / NIC MeghRaj with TLS HTTPS webhook, NTP time sync, 180-day CERT-In log forwarding, ClamAV signature updates, and external Keycloak/e-Pramaan OIDC.
   - Complete independent CERT-In empanelled VAPT audit, WCAG 2.1 AA / GIGW 3.0 accessibility remediation, and legal approval of the DPDP Act 2023 Data Fiduciary Privacy Notice.
2. **Weeks 3–4 — Officer Onboarding & Training:**
   - Select **2 pilot wards** (e.g., Bengaluru South Ward 28 Kormangala East and Bengaluru Central Ward 3 Vasanth Nagar) with 10–15 authorized officers and supervisors.
   - Conduct half-day hands-on training using [`OFFICER_TRAINING_MANUAL.md`](OFFICER_TRAINING_MANUAL.md) and dry-run drills.
3. **Weeks 5–8 — Controlled Citizen Pilot & Evaluation:**
   - Publish official QR posters (`https://t.me/CivicHelpBengaluruBot` or an officially provisioned GBA bot handle) at ward offices and bus stops.
   - Track KPIs weekly with GBA leadership:
     - Median time to first acknowledgment (`< 30 seconds`)
     - Ward auto-routing accuracy (`>= 90%`)
     - SLA adherence rate & Level 1/2 escalation closure time
     - Explicit citizen satisfaction rating (`1–5 ★`, never inferring satisfaction from non-response)
     - Reopen rate & audit-chain verification (`100% valid`)

---

## 5. Mandatory Pre-Launch Governance Gates

Before public government rollout:
1. Formal written authorization from Greater Bengaluru Authority / Department of Urban Development.
2. Independent STQC / CERT-In empanelled security & accessibility certification.
3. Official KSDC / MeghRaj Indian data-residency hosting & 180-day immutable log archival.
4. Completion of self-service web DPDP export/erasure endpoints (`Task 11`) and legacy portal WCAG 2.1 AA form-label remediation identified in [`TG10_FINAL_QUALITY_AUDIT.md`](TG10_FINAL_QUALITY_AUDIT.md).
