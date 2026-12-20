# ADR-011: Standards-Based OIDC Identity, TOTP MFA, Jurisdiction RBAC & Session Lifecycle

- **Status:** Accepted (Task 05)
- **Date:** 2026-12-11
- **Supersedes:** Custom base64-HMAC token signing (`backend/routers/security.py`, `backend/secrets/auth.key`)

## Context

Task 01 identified critical weaknesses in the initial authentication layer:
1. Custom base64-HMAC token signing/verification with a file-based symmetric secret (`auth.key`), no asymmetric JWKS discovery, and no OIDC standard compliance (`sub`, `iss`, `aud`, `nonce`, `PKCE`, `amr`).
2. `len(password) >= 4` policy, zero rate limiting, zero lockout, no account recovery, and no session revocation table usage.
3. Unauthenticated citizen endpoints (`IDOR`), binary `is_admin` checks instead of 8-role Bengaluru jurisdiction-scoped RBAC, no officer onboarding approval gate, no administrator MFA, and hardcoded `@smartgrievance.gov` demo credentials seeded without strict environment isolation.

## Decision

1. **Standards-Based OIDC Provider & Relying Party Architecture:**
   - Adopt **Keycloak** (`infra/oidc/civicpulse-realm.json`, `docker-compose.yml` profile `oidc`) as the reference open-source, vendor-independent OIDC Provider supporting OAuth 2.1 Authorization Code + **PKCE (`S256`)**, OpenID Discovery (`/.well-known/openid-configuration`), **RS256 JWKS** signature verification (`PyJWT` + `cryptography`), TOTP MFA, and session/backchannel revocation.
   - Configure `OIDC_MODE` in `Settings`:
     - **`external` (Mandatory when `APP_ENV=production`):** FastAPI acts purely as an OIDC Relying Party + BFF Session Gateway against external `OIDC_ISSUER_URL` / `OIDC_JWKS_URI` (Keycloak or authorized e-Pramaan/Jan Parichay OIDC federation).
     - **`embedded_dev` (`development` / `test` only):** Mounts standards-compliant local OIDC Discovery, RS256 JWKS, Authorize (`PKCE S256` + `state` + `nonce`), Token, UserInfo, and Revocation endpoints backed by PostgreSQL/SQLAlchemy so cryptographic RS256 JWT validation, PKCE verification, refresh rotation, and session revocation run end-to-end offline using the exact same verifier pipeline.
2. **Backend-for-Frontend (`HttpOnly`) Cookies + DB Session Lifecycle (`user_sessions`):**
   - Store zero access or refresh tokens in `localStorage`. Deliver `cp_access` (`15 min`, `RS256` OIDC JWT) and `cp_refresh` (`7 day`, opaque secret stored hashed) via `HttpOnly`, `SameSite=Lax`, `Path=/` cookies paired with `X-CSRF-Token` validation (`cp_csrf`).
   - Track `token_family_id` and `previous_refresh_token_hash` in `user_sessions` to enforce single-use refresh rotation and automatic full-family revocation upon replay detection.
3. **Mandatory Administrator MFA (`RFC 6238` TOTP + Encrypted Secret + Backup Codes):**
   - Require TOTP MFA (`amr=["pwd", "otp"]`) for `gba_admin` and `corp_admin` prior to accessing protected operational or administrative APIs. Encrypt TOTP secrets at rest with `Fernet` and hash backup recovery codes with `SHA-256`.
4. **Approved Officer Onboarding & Jurisdiction-Scoped RBAC (`staff_scopes`):**
   - Route new staff signups through `officer_onboarding_requests` requiring explicit admin approval (corporation-scoped for `corp_admin`, restricted from creating `gba_admin`/`auditor`) and single-use activation tokens.
   - Enforce normalized DB permissions (`permissions`, `role_permissions`) + multi-scope assignments (`staff_scopes`: `org_id`, `jurisdiction_id`, `ward_id`) + PostgreSQL RLS on every protected endpoint.
5. **Hardened Recovery, Rate Limiting & Zero Production Demo Credentials:**
   - Provide anti-enumeration single-use recovery (`account_recovery_tokens`) that revokes all active sessions upon reset, enforce sliding-window rate limits + 5-strike 15-minute lockouts, enforce `bcrypt` (`cost >= 12`) + `>= 10`-char complexity, and block startup/seeding if demo credentials or dev defaults appear in `staging`/`production`.

## Consequences

- **Positive:** Standards-aligned OIDC portability (Keycloak / e-Pramaan ready), elimination of IDOR and privilege escalation across citizen/ward/corporation boundaries, XSS-resistant cookies, instant revocation, and deterministic security verification.
- **Negative / Mitigation:** All web frontend callers (`frontend/js/*`) and tests must pass `credentials: "include"` + `X-CSRF-Token` (or valid OIDC Bearer tokens bound to active sessions); updated atomically in Task 05.
