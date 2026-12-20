# ADR-007: Greater Bengaluru Authority (GBA), Five Corporations, and Parastatal Agency Routing

- **Status:** Accepted (Task 02)
- **Date:** 2026-12-10

## Context

The current schema collapses all civic complaints into 7 flat departments (`database.py`) and lacks awareness of Bengaluru's 2025 governance restructuring under the Greater Bengaluru Governance Act, 2024 (GBA + 5 City Corporations + 369 wards) as well as independent parastatal utilities (BWSSB, BESCOM, BDA).

## Decision

1. Separate **spatial jurisdiction** (`corporations` + `wards`) from **institutional responsibility** (`agencies` + `departments`).
2. Model all five City Corporations (`NORTH`, `SOUTH`, `EAST`, `WEST`, `CENTRAL`) and verified ward metadata under `backend/data/bengaluru/` with an explicit SHA-256 `manifest.json`.
3. Tag grievances in parastatal domains (BWSSB water/sewage, BESCOM electrical, BDA layout planning) with `routing_disposition = "external_referral_advisory"`, surfacing verified official portals/helplines (`1916`, `1912`, `1533`, `1902`) to citizens alongside municipal tracking and `dry_run` outbox logging—never fabricating live inter-agency API calls.

## Consequences

- **Positive:** Accurately reflects real Bengaluru civic governance, eliminates municipal vs parastatal misrouting confusion, and remains 100% honest about external integration boundaries.
- **Negative / Mitigation:** Requires verified ward GeoJSON ingestion in Task 04; falls back explicitly to manual ward selection if polygon boundaries are absent rather than inventing spatial data.
