# ADR-006: Versioned `/api/v1` API with Transitional Compatibility Aliases

- **Status:** Accepted (Task 02)
- **Date:** 2026-12-10

## Context

The existing frontend (`app.js`, `officer-dashboard.js`, `officer-login.html`) calls unversioned routes (`/auth/login`, `/auth/officer-login`, `/grievances/submit`, `/grievances/my/{citizen_id}`, `/ai/classify`), whereas government-grade platforms require structured `/api/v1` versioning, consistent error envelopes, and mandatory pagination.

## Decision

1. Define canonical endpoints cleanly under `/api/v1/...` (`API_CONTRACTS.md`) with standardized `{detail, detail_kn, code, request_id}` error responses and paginated collection envelopes.
2. Maintain thin transitional legacy route aliases (`/auth/*`, `/grievances/*`, `/ai/*`) during Tasks 03–21 while enforcing the new security/session rules cleanly once frontend auth switches in Task 22, and deprecate/remove insecure unauthenticated citizen ID paths once Tasks 22–24 complete.

## Consequences

- **Positive:** Preserves existing tests and incremental verifiability at every task boundary without a "big bang" break.
- **Negative / Mitigation:** Temporary route aliases must share the exact same underlying service/dependency guards so security checks cannot be bypassed via legacy paths.
