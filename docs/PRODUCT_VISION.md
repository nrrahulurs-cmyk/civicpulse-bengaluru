# Product Vision — CivicPulse Bengaluru

> **Status:** Updated by TG-01 (2026-12-14): Telegram replaces WhatsApp (`ADR-014`)  
> **Disclaimer:** CivicPulse Bengaluru is an independent, open-source-friendly civic technology platform engineered for future government pilot and procurement evaluation. It carries no official approval, endorsement, or certification from the Greater Bengaluru Authority (GBA), Government of Karnataka, or any municipal corporation.

## 1. Why CivicPulse Bengaluru Exists

Bengaluru's municipal governance transitioned under the **Greater Bengaluru Governance Act, 2024** (Karnataka Act No. 36 of 2025, effective May 15, 2025; GBA constituted August 26, 2025; five City Corporations notified September 2, 2025) from a single unified BBMP into a two-tier metropolitan structure:

- **Apex Coordinating Body:** Greater Bengaluru Authority (GBA)
- **Five City Corporations (369 total wards per final delimitation):**
  1. Bengaluru West City Corporation (112 wards)
  2. Bengaluru North City Corporation (72 wards)
  3. Bengaluru South City Corporation (72 wards)
  4. Bengaluru East City Corporation (50 wards)
  5. Bengaluru Central City Corporation (63 wards)

Meanwhile, citizens must navigate municipal corporations alongside parastatal agencies (**BWSSB** `1916`, **BESCOM** `1912`, **BDA**, **Sahaaya 2.0** `1533`, **Sakala** `1902`). Requiring citizens to install yet another standalone smartphone app creates adoption friction and excludes everyday residents.

## 2. Realigned Vision Statement

**CivicPulse Bengaluru** meets citizens where they already communicate: a **Telegram and web, bilingual (Kannada & English), ₹0-additional-budget civic governance platform** built on hardened PostgreSQL/PostGIS/pgvector, OIDC/MFA/RBAC governance security, local Apple Silicon AI inference, an **accessible Citizen Web alternative**, a **Government Command Centre**, and an **offline-capable Field Worker PWA**.

## 3. Core Stakeholder Experience

| Stakeholder | Primary Interface | Core Value Delivered |
| :--- | :--- | :--- |
| **Citizens (`citizen`)** | **CivicHelp Telegram bot and Citizen Portal** | File text, photo, location-pin, or Kannada/English voice-note complaints in under 60 seconds without installing a new app; receive live status alerts, photographic proof of work, and 7-day reopen/rating controls. |
| **Field Workers (`field_worker`)** | **Responsive Offline-Capable PWA** | Work on low-bandwidth `375px` mobile browsers with offline IndexedDB queues, ward-scoped assigned work orders, and EXIF-stripped before/after proof photo uploads. |
| **Ward & Dept Officers / Supervisors** | **Government Command Centre (`gov-web`)** | Ward- and corporation-scoped grievance queues, SLA countdowns, human-in-the-loop review of local AI predictions, two-way citizen updates sent to Telegram, and escalation management. |
| **Corp & GBA Administrators (`corp_admin`, `gba_admin`)** | **GBA Executive Command Centre (MFA-Enforced)** | 5-Corporation comparative dashboards, SLA heatmaps, approved officer onboarding, multi-scope RBAC management, and parastatal referral oversight. |
| **Authorized Auditors (`auditor`)** | **Auditor Verification Console (Read-Only)** | Cryptographic SHA-256 audit-chain verification, AI override inspection, DPDP erasure oversight, and sanitized CSV/JSON exports. |
