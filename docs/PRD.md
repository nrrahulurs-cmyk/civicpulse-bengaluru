# Product Requirements Document (PRD) — CivicPulse Bengaluru

> **Version:** 4.0 (Telegram messaging, ₹0 budget. Updated by TG-01, 2026-12-14)  
> **Jurisdiction Scope:** Exclusive to Bengaluru under the Greater Bengaluru Governance Act, 2024 (Karnataka Act No. 36 of 2025)  
> **Budget Constraint:** Strictly ₹0 additional external spend (free Telegram Bot API, local Ollama/Whisper/scikit-learn AI, OSM/Nominatim, self-hosted PostgreSQL/Docker).  
> **Delivery status:** What exists today is in the [TG-01 audit](TG-01_AUDIT.md#3-what-works-and-what-does-not). This document describes the target.  
> **Disclaimer:** Independent open-source engineering platform for government pilot evaluation; zero official government endorsement claimed.

---

## 1. Strategic Product Objectives

1. **Telegram and Web as Equal Citizen Channels:** Citizens report issues with photos, video, voice notes and a location, receive a tracking code, check status and reopen complaints through the CivicHelp Telegram bot or the Citizen Portal. Both follow the same complaint rules and reach the same officers (`ADR-014`).
2. **Zero Native Mobile App Overhead:** Native Android/iOS (`apps/mobile`) and native field apps are **cancelled**. Citizens retain an **accessible, GIGW 3.0 / WCAG 2.1 AA Citizen Web alternative**, and field workers operate via a **responsive, offline-capable Field Worker PWA**.
3. **Bengaluru-Exclusive Governance (GBA + 5 Corporations + Parastatals):** Enforce spatial/ward routing across West (112), North (72), South (72), Central (63), and East (50) City Corporations plus explicit municipal vs. parastatal (`BWSSB`, `BESCOM`, `BDA`, `BTP`, `KSPCB`, `Sakala`) handoff advisories.
4. **Enterprise Security & Identity Preserved (Tasks 01–05):** Retain OIDC (`RS256` JWKS + PKCE + Keycloak readiness), mandatory admin TOTP MFA, approved officer onboarding, `HttpOnly` cookie + CSRF + refresh-reuse sessions, 8-role jurisdiction RBAC, rate limiting/lockout, and zero production demo credentials.
5. **Local-Only Explainable Bilingual AI (`en` / `kn`):** Run deterministic fast classification (`scikit-learn`), semantic duplicates (`pgvector`), local async drafting/vision/summarization (`Ollama` `gemma3:4b`/`llama3.2:1b`), and local voice-note transcription (`openai-whisper` + `ffmpeg`) strictly on developer/self-hosted hardware.

---

## 2. Stakeholder Interfaces & Channels

| Channel | Target Audience | Scope & Capabilities | Implementation Basis |
| :--- | :--- | :--- | :--- |
| **Telegram bot** | **Citizens** | Bilingual EN/KN conversation: text, photo, video, voice, document and location, privacy notice, tracking, reopening, opted-in status updates, officer replies. Planned: rating, reopen limits | `app/telegram/` + `app/messaging/` (built) |
| **Citizen Portal** | **Citizens** | Accessibility-first web filing, linking a Telegram account, interactive OSM Bengaluru ward map, DPDP export & erasure, WCAG 2.1 AA / GIGW 3.0 | `apps/citizen-web` / `frontend/` (`Task 21`) |
| **Government Command Centre** | **Ward/Dept Officers, Supervisors, Corp/GBA Admins, Auditors** | OIDC + Admin MFA login, ward/corp-scoped triage & AI overrides, approved onboarding & `staff_scopes`, 5-Corp SLA command analytics, two-way Telegram updates, audit hash-chain verifier | Municipal Portal in `frontend/` (built). Admin Portal: APIs only (`TG-05B`) |
| **Field Worker PWA (Offline-Capable)** | **Field Workers** (`field_worker`) | Responsive `375px` mobile web app, Service Worker shell caching, IndexedDB offline inspection/proof draft queue, EXIF-stripped camera upload, background sync | `apps/field-pwa` / PWA module (`Task 25`) |

---

## 3. Eight Operational Roles & Jurisdiction Scope Matrix

*(Preserved from Task 02/05 implementation in `app/db/rbac_seed.py` & `app/auth/rbac.py`)*

| Role Code | Scope | Key Operational Rights | Restricted / Excluded |
| :--- | :--- | :--- | :--- |
| `citizen` | Own (`user_id` / hashed Telegram identity) | Submit/track/reopen (`<=7d`, `<=2x`), rate, notifications, DPDP export/erasure (via web or Telegram) | Staff queues, AI overrides, admin APIs, audit logs |
| `field_worker` | Assigned grievances/work orders (`Field Worker PWA`) | Read assigned items, transition `Field Inspection` / `Pending Verification`, upload field proof | Cross-ward items, `Resolved` final close, `Rejected`, analytics, admin |
| `ward_officer` | Assigned `ward_id`(s) in 1 Corporation | Triage, validate/override AI, assign `field_worker`, verify closure (`Resolved`), view ward analytics | Cross-ward items, `Rejected`, staff/admin APIs, audit logs |
| `dept_officer` | Assigned `org_id` + optional ward/jurisdiction | Category triage/assign/work/resolve within org | Cross-org items, `Rejected`, admin APIs |
| `supervisor` | Assigned `org_id` / division | Reassign SLA breaches, approve `Rejected` (`remarks >= 15 chars`), corp analytics | Cross-corp mutations, admin staff management |
| `corp_admin` | Single City Corporation (MFA Required) | Approved officer onboarding (corp-bounded, non-admin roles), `staff_scopes`, corp SLA & audit reads | Cross-corp actions, granting `gba_admin`/`auditor` |
| `gba_admin` | All 5 Corporations & Agencies (MFA Required) | Authority-wide oversight, cross-corp onboarding, rejection, admin revocation, audit read | Must pass TOTP MFA; cannot falsify audit logs |
| `auditor` | Read-only Metropolitan | View all grievances, corporation metrics, AI overrides, and verify SHA-256 `audit_events` | Zero write/mutation permissions (`403` everywhere) |

---

## 4. Key Workflows

1. **Telegram complaint (built):** The citizen opens the bot, accepts the bilingual privacy notice, describes the issue and adds evidence. A location inside one Bengaluru ward is required. The bot shows a summary with category, agency and evidence. Nothing is registered until the citizen confirms that exact summary. The reply contains the tracking code, ward and status.
2. **Web complaint (built):** The same service creates the complaint from the Citizen Portal form. Saving coordinates and detecting duplicates are planned (`TG-04B`).
3. **Officer handling (built):** The officer sees web and Telegram complaints in one list, changes the status in a fixed order with an optional note to the citizen, approves a repair photo with an English and Kannada summary, and can reply to Telegram citizens.
4. **Reopening (built):** The citizen can reopen a resolved complaint on the web or in Telegram within 7 days, at most twice.
5. **Closed loop (planned):** Assignment, field proof, citizen rating and automatic escalation (`TG-06`).

## 5. Out of Scope

- WhatsApp and other messaging services. Old WhatsApp records stay readable.
- Native mobile apps.
- Any paid service.
