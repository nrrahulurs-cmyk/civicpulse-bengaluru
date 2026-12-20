# ADR-005: Standards-First, Zero-Bloat Modular Web Frontend with PWA Support

- **Status:** Superseded by `ADR-009` (Task 03) — Retained for legacy `frontend/` refactoring reference during incremental migration
- **Date:** 2026-12-10

## Context

The existing frontend consists of standalone HTML pages, `css/style.css`, orphaned `css/professional.css`, `js/app.js` (4,970 lines with duplicate listeners and unescaped `innerHTML`), and `js/officer-dashboard.js`. Heavy SPA frameworks (e.g., React/Next.js) would introduce complex Node build toolchains, larger JS bundles for low-bandwidth citizens, and unnecessary migration churn.

## Decision

Refactor the frontend using **standards-compliant HTML5, layered Design-System CSS (`tokens.css`, `base.css`, `components.css`, `portals.css`), and clean ES Modules (`type="module"`)** with zero framework runtime overhead, an explicit **`en` / `kn` i18n dictionary layer**, **XSS-safe DOM construction (`textContent` / `createElement` only)**, **Leaflet** (or self-hosted OSM/local SVG ward viewer) for interactive ward maps, and a lightweight **Service Worker PWA** layer for offline asset caching and draft queuing.

## Consequences

- **Positive:** Near-instant page loads on 3G/4G connections, full native compatibility with GIGW 3.0 & WCAG 2.1 AA accessibility, zero npm runtime vulnerability surface, and immediate compatibility with `python3 -m http.server` / nginx / FastAPI static hosting.
- **Negative / Mitigation:** Requires disciplined ES module organization and automated Playwright E2E + i18n key-parity tests (Task 20 & Task 29) to prevent regressions.
