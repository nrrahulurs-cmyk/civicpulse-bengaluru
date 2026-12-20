# ADR-003: HttpOnly Cookie Sessions, CSRF Defense, and Granular RBAC

- **Status:** Accepted (Task 01)
- **Date:** 2026-12-10

## Context

Our Task 01 security audit identified critical flaws:
1. Citizen grievance/stats/notification endpoints enforce zero server-side authentication (IDOR).
2. Both citizen and officer frontends store `access_token` in `localStorage` (vulnerable to XSS exfiltration).
3. Authorization relies on a binary `is_admin` flag rather than Bengaluru's 8 operational roles across GBA, 5 City Corporations, and 369 wards.

## Decision

1. Migrate authentication to **server-tracked sessions** (`user_sessions` table) delivered via **`HttpOnly`, `SameSite=Lax` cookies** paired with **CSRF token verification** (`X-CSRF-Token`) on mutating requests.
2. Maintain a short transitional compatibility window if needed while migrating all frontend callers away from `localStorage` tokens.
3. Enforce a centralized **RBAC + Jurisdiction Scope Policy** (`role` × `corporation_id` × `ward_id` × `department_id`) via FastAPI dependencies on every route.

## Consequences

- **Positive:** Eliminates IDOR across citizen routes, neutralizes token theft via XSS, enables instant session revocation and lockout, and supports all 8 civic governance roles cleanly.
- **Negative / Mitigation:** Frontend `fetch()` calls must send `credentials: "include"` and the CSRF header; covered systematically in Tasks 05 and 22–26.
