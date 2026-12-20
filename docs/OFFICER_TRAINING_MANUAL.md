# CivicHelp Bengaluru — Municipal Officer & Administrator Training Manual

> **Portal URL (Local / Pilot):** `officer-login.html` → `officer-dashboard.html`  
> **Target Audience:** GBA Administrators (`gba_admin`), Corporation Administrators (`corp_admin`), Supervisors (`supervisor`), Department Officers (`dept_officer`), Ward Officers (`ward_officer`), Field Workers (`field_worker`), and Auditors (`auditor`).

---

## 1. Account Security & Sign-In

1. **Approved Onboarding Only:** Municipal staff cannot self-register directly into operational roles. Submit an onboarding request; once approved by your Corporation Admin or GBA Admin, activate your account with the single-use activation token and set a strong password (`>= 10` characters with uppercase, lowercase, digit, and symbol).
2. **Mandatory Administrator MFA:** All `gba_admin` and `corp_admin` accounts must enroll an RFC 6238 authenticator app (TOTP) and store their 8 single-use backup codes securely. Unenrolled administrators cannot access operational or admin endpoints.
3. **Brute-Force & Session Controls:** Five failed login attempts lock an account for 15 minutes. Always click **Logout** on shared workstations.

---

## 2. Role Boundaries & Jurisdiction Isolation

CivicPulse enforces strict **role-based and organization/ward-scoped access** at both the API and PostgreSQL Row-Level Security (`NOBYPASSRLS`) layers:

| Role | Visibility Scope | Permitted Actions |
| :--- | :--- | :--- |
| **`gba_admin`** | Citywide (`GBA` + all 5 City Corporations + 369 wards) | Triage unassigned complaints, `Correct routing` across corporations/wards, review appeals, manage staff onboarding, verify hash-chained audit logs (`/api/v1/audit/verify`), view system monitoring (`/api/v1/admin/monitoring/summary`) |
| **`corp_admin` / `supervisor`** | Own City Corporation only (`NORTH`, `SOUTH`, `EAST`, `WEST`, or `CENTRAL`) | Oversee corporation grievances, dispatch/manage field work orders, review escalations/appeals within corporation, message citizens on assigned complaints |
| **`ward_officer` / `dept_officer`** | Assigned Corporation & Ward/Department only | Inspect evidence, advance grievance status, create/update work orders, upload & approve resolution evidence, message citizens within scope |
| **`field_worker`** | Explicitly assigned grievances & work orders only | Update field work orders and submit repair proof |
| **`auditor`** | Citywide read-only | Inspect grievances, audit logs, and cryptographic audit verification; zero operational write access |

> Attempting to access a grievance, attachment, or Telegram thread outside your authorized corporation/ward returns **`HTTP 403 Forbidden (ERR_FORBIDDEN_SCOPE)`** and is recorded in the immutable audit log.

---

## 3. Daily Operational Workflow

### Step A — Queue Triage (GBA Admin)
1. Sign in and confirm **Department: `Citywide oversight`** and **`Telegram: connected`** in the top bar.
2. Filter by **Source: `Telegram`** and **Routing: `Unassigned triage`** (the queue refreshes automatically every 10 seconds while visible).
3. Click **View Details** on an incoming complaint to inspect:
   - Citizen description (Kannada/English) and masked identity (`Telegram citizen` — raw Telegram IDs are never shown).
   - **Shared GPS Location & Ward** (`Open Map Pin ↗` opens OpenStreetMap).
   - **Supporting Evidence:** Click photo thumbnails to open the full-resolution lightbox; play voice notes and read the local Whisper transcript.
   - **AI Recommendations (Advisory Only):** If tagged **`Type needs checking`**, verify the category manually — AI suggestions never override human judgment.
4. Open **Correct routing**, search for the exact Bengaluru ward (e.g., `Kormangala East · SOUTH · 28`), choose the target City Corporation and eligible ward officer, enter a short justification, and click **Save routing**. The citizen is automatically notified on Telegram and the transfer is logged in **Assignment and Transfer History**.

### Step B — Field Execution & Work Orders (Municipal Staff)
1. Sign in to your scoped Corporation dashboard (`Bengaluru South/North/East/West/Central City Corporation`).
2. Open the assigned grievance and click **View Details**.
3. Use **Field Work Orders** to dispatch a crew (`Dispatched` → `In Progress` → `Completed` with completion notes).
4. Advance grievance status only along valid workflow transitions:
   - `Submitted` → `Under Review` / `Assigned`
   - `Assigned` → `In Progress`
   - `In Progress` → `Pending Verification` / `Resolved`
   - `Rejected` requires supervisor-level authority and a mandatory justification (`>= 15` characters).

### Step C — Recording Approved Resolution Evidence
1. Before marking a complaint resolved (or right upon resolution), open **Approve resolution evidence**.
2. Upload the post-repair photograph (EXIF camera/GPS metadata is stripped automatically on upload).
3. Enter concise, factual **English** and **Kannada** work-done summaries (e.g., `"Road pothole patched cleanly."` / `"ರಸ್ತೆ ಗುಂಡಿಯನ್ನು ಸರಿಪಡಿಸಲಾಗಿದೆ."`).
4. Check **Approve & share with citizen** and click **Approve photo**. The approved photo, summaries, and interactive **1 ★–5 ★** rating buttons are dispatched automatically to the citizen's Telegram chat.

### Step D — Citizen Communication, Appeals & SLA Escalations
- **Direct Replies:** Use the **Communication History** reply box inside the grievance modal to request clarification or share factual updates. Never request Aadhaar numbers, OTPs, bank accounts, or fees from citizens.
- **Citizen Satisfaction:** Never assume an unrated complaint is satisfied; the dashboard explicitly states *"Not rated by citizen (non-response is never treated as satisfied)."*
- **Appeals & SLA Breaches:** Monitor overdue tickets escalated by the automatic SLA engine (Level 1 supervisory alert, Level 2 escalation) and record formal `upheld` / `dismissed` decisions with explanatory notes on citizen appeals.

---

## 4. Incident & Audit Verification (GBA Admin / Auditor)
- **Verify Audit Chain Integrity:** `GET /api/v1/audit/verify` recomputes every SHA-256 hash link across `audit_events` to detect tampering, deletion, or insertion.
- **Inspect Operational Health:** `GET /api/v1/admin/monitoring/summary` displays Telegram inbox/outbox queue depths, unreachable chat counts, HTTP latency (`p50`/`p95`), `free_only` enforcement state, and sanitized recent alerts.
- **Outbox/Inbox Recovery:** Use `python3 backend/scripts/telegram_ops.py status` or `retry-failed` if Telegram experienced a prolonged outage.
