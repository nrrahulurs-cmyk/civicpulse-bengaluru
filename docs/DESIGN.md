# CivicPulse AI — Design System & UI Architecture (`DESIGN.md`)

> **Tagline:** *Smarter Cities. Stronger Communities.*
> **Workspace:** `civicpulse-ai` (`frontend/src/styles/`, `frontend/src/components/`, `frontend/public/brand/`)

---

## 1. Visual Direction & Brand Identity

CivicPulse AI pairs warm editorial civic transparency with calm, high-contrast municipal operations tooling.

- **Aesthetic Ethos:** Clean off-white paper canvas (`#f6f7f2`) paired with deep forest greens (`#16493d`, `#0b3028`) and crisp lime highlights (`#d9ec74`, `#dff36b`) for primary focus cues, active states, and verification badges.
- **Restraint Principles:** Flat crisp hairline borders (`1px solid var(--line)`), subtle elevation only on interactive cards and floating panels, zero neon glows or decorative gradients, and consistent spacing across public transparency views and role dashboards.

### 1.1 Vector Brand Mark (`BrandLogo.js`)
Implemented in `frontend/src/components/common/BrandLogo.js` (`BrandMark` & `BrandLogo`), uniting three core symbols inside a `64x64` vector frame:
1. **Location Pin** — Geotagged field accountability.
2. **Three-Tower Skyline** — Urban civic infrastructure with minimal window cutouts.
3. **Pulse Waveform** — Live civic telemetry and operational responsiveness.

### 1.2 Brand & PWA Icon Assets (`frontend/public/`)
| Asset Path | Purpose |
| :--- | :--- |
| `brand/civicpulse-logo.svg` | Primary forest-green color mark |
| `brand/civicpulse-logo-light.svg` | Light-on-dark mark for dark sidebars, CTAs, and footers |
| `brand/civicpulse-logo-mono-dark.svg` | Single-color dark mark |
| `brand/civicpulse-logo-mono-light.svg` | Single-color light mark |
| `brand/civicpulse-logo-transparent.png` | Transparent PNG raster mark (light backgrounds) |
| `brand/civicpulse-logo-light-transparent.png` | Transparent PNG raster mark (dark backgrounds) |
| `favicon.svg`, `favicon.ico` | Browser vector and multi-size fallback favicons |
| `logo-192.png`, `logo-512.png`, `apple-touch-icon.png` | Maskable PWA icons and Apple touch icon |

---

## 2. Color Tokens & Theme System

Themes are controlled by `ThemeContext.js` (`ThemeToggle.js`), toggling `data-theme="dark"` on the root element. Light tokens live in `frontend/src/styles/variables.css`, and dark overrides are enforced in `frontend/src/styles/polish.css` (`:root[data-theme="dark"]`).

### 2.1 Core Palette Tokens
| Token | Light Theme | Dark Theme | Semantic Role |
| :--- | :--- | :--- | :--- |
| `--ink` | `#132620` | `#ecf2ef` | Primary text and headings |
| `--green` | `#16493d` | `#389479` | Primary brand actions and active accents |
| `--green-deep` | `#0b3028` | `#071915` | Sidebars, footers, CTAs, AI dock header |
| `--green-2` | `#1f5e4d` | `#48ad90` | Secondary forest tone |
| `--lime` | `#d9ec74` | `#d9ec74` | Focus rings, brand pulse, chart/slider accent |
| `--lime-bright` | `#dff36b` | `#dff36b` | High-contrast lime CTA & avatar badge |
| `--paper` | `#f6f7f2` | `#0c1512` | Application canvas background |
| `--surface` | `#ffffff` | `#13201c` | Cards, panels, inputs, dropdowns |
| `--surface-2` | `#eef2eb` | `#1a2b25` | Muted panels, well containers, hover states |
| `--muted` | `#5a6c65` | `#9eb2aa` | Secondary copy, eyebrows, table headers |
| `--line` | `#d5ddd6` | `#273f36` | Hairline borders and dividers |
| `--danger` | `#a43c32` | `#f08074` | Critical severity, breached SLA, errors |
| `--warning` | `#9a5b13` | `#eab354` | Duplicate warnings, at-risk SLA, pending stream |
| `--success` | `#1f6746` | `#5cd094` | Resolved statuses, on-track SLA, verification |

### 2.2 Status, SLA & AI Mode Badges
- **Lifecycle Statuses (`.status`):**
  - `.resolved`, `.officer-approved`: Green pill (`#dcefe3` / `#1f6746` in light; `#163d2d` / `#8ee5b6` in dark).
  - `.critical`, `.proof-rejected`, `.reopened`: Alert pill (`#f7dfdc` / `#983d34` in light; `#3b1e1c` / `#f7a49c` in dark).
- **SLA Indicators (`.sla-pill`):** `.sla-breached`, `.sla-at-risk`, `.sla-on-track`, `.sla-met`.
- **AI Transparency Pills (`.ai-mode-pill`):** `.live` (live Gemini execution) vs `.fallback` (deterministic fallback), accompanied by `.review-flag-tag` when human officer verification is recommended.
- **Live SSE Telemetry (`.stream-dot`):** `.stream-connected` (`#59a832` with translucent ring), `.stream-connecting` / `.stream-reconnecting` (`#d9822b`), `.stream-disconnected` (`var(--muted)`).

---

## 3. Typography

Loaded in `frontend/src/styles/global.css` from Google Fonts:
- **Display & Headings:** `'Manrope', sans-serif` (weights `500`, `600`, `700`, `800`) — used for `h1`, `h2`, `h3`, `.cp-brand-title`, KPI counters, and `.profile-avatar`.
- **Body & Interface:** `'DM Sans', sans-serif` (weights `400`, `500`, `600`, `700`) — used for paragraphs, form controls, tables, metadata, and captions.

| Text Role | Font & Weight | Size & Tracking |
| :--- | :--- | :--- |
| Public Hero `<h1>` | `Manrope` `800` | `clamp(46px, 6vw, 82px)`, line-height `1.03`, tracking `-0.055em` |
| Workspace Hero `<h1>` | `Manrope` `800` | `clamp(32px, 3vw, 48px)`, line-height `1.06`, tracking `-0.04em` |
| Page Title `<h1>` | `Manrope` `800` | `38px` |
| Section Heading `<h2>` | `Manrope` `700`–`800` | `26px` (dashboards) / `clamp(36px, 4vw, 56px)` (landing) |
| KPI Counter (`stat-card > b`) | `Manrope` `700` | `36px` |
| Standard Body & Nav | `DM Sans` `400`–`600` | `13px`–`15px` |
| Eyebrows & Badges | `DM Sans` `700`–`800` | `9.5px`–`11px`, uppercase, tracking `0.08em`–`0.16em` |

---

## 4. Shape, Elevation & Spacing

- **Border Radii (`variables.css` & `polish.css`):**
  - Inputs: `8px`, Buttons: `9px`, Small cards/thumbnails (`--radius-sm`): `10px`, Standard cards/panels (`--radius`): `16px`, Hero & Profile banners (`--radius-lg`): `24px`, Badges/Pills: `99px`.
- **Elevation Shadows:**
  - Cards/Panels: `0 2px 8px rgba(16, 51, 42, 0.04)` + `1px solid var(--line)`
  - `--shadow-soft`: `0 10px 28px rgba(16, 51, 42, 0.08)` (dark: `rgba(0, 0, 0, 0.35)`)
  - `--shadow`: `0 22px 60px rgba(19, 50, 42, 0.1)` (dark: `rgba(0, 0, 0, 0.45)`)
  - `--shadow-lift`: `0 24px 60px rgba(16, 51, 42, 0.14)` (dark: `rgba(0, 0, 0, 0.55)`)
- **Workspace Geometry:**
  - Sidebar width: `282px` sticky full-height (`linear-gradient(165deg, #123e33 0%, #0b3028 100%)`).
  - Main content canvas: `max-width: 1640px`, horizontal padding `clamp(18px, 3.5vw, 56px)`, bottom clearance `72px`.

---

## 5. Layout Shells & Navigation (`App.js` & `DashboardSidebar.js`)

1. **Public & Authentication Flows:**
   - **Public Shell:** Sticky `82px` `PublicNavbar` (responsive drawer button at `<= 900px`), landing hero (`1.1fr 0.9fr` split), transparent workflow/tracking pages (`/`, `/about`, `/how-it-works`, `/track`, `/contact`), and `--green-deep` footer.
   - **Auth Split Screen (`/login`, `/register`, `/verify-email`):** `1fr 1fr` grid pairing a dark green civic narrative column with a centered form card (`min(500px, 86%)`), password visibility toggle, and development-only quick-role selector.
2. **Role-Based Operational Workspaces:**
   - Guarded by `RoleRoute`, each authenticated shell mounts `DashboardSidebar`, `DashboardHeader` (live SSE stream dot, theme toggle, notification badge, profile chip), main workspace outlet, and the floating `CivicAssistantWidget` dock (`right: 20px; bottom: 20px`).
   - **Citizen (`/citizen/*`):** Dashboard, Report issue (mobile-first form + AI smart draft + voice + offline drafts), My complaints, Complaint details & timeline, Resolution review, Notifications, Profile.
   - **Worker (`/worker/*`):** Dashboard, Assigned tasks, Task details, Start work, Upload resolution proof, Completed work, Notifications, Profile.
   - **Officer (`/officer/*`):** Operations, All complaints, Assignments (with smart worker ranking), Verify evidence (before/after comparison slider), City intelligence (heatmaps/clusters/wards/SLA), Fleet map, Field workers, Notifications.
   - **Admin (`/admin/*`):** Command center, City intelligence, Complaints, Users, Departments, Workers, Vehicles, Audit trail, Persistent Settings, Profile.

---

## 6. Component Inventory

### 6.1 Common UI Primitives (`frontend/src/components/common/`)
- `BrandLogo.js`, `Button.js`, `Icon.js` (28 inline stroke glyphs rendered on a `24x24` `1.8px` stroke grid), `Modal.js`, `Pagination.js`, `StatusBadge.js`, `PriorityBadge.js`, `Loader.js`, `Skeleton.js` (animated shimmer placeholders via `@keyframes skel`), `EmptyState.js`, `ErrorMessage.js`, `ErrorBoundary.js`, `ToastContainer.js` (fixed top-right stack via `ToastContext`), `ThemeToggle.js`, `PwaInstallBanner.js`.

### 6.2 Charts, Maps & Evidence Components
- **SVG Analytics (`components/charts/CivicCharts.js`):**
  - `StatusDonutChart`, `HorizontalBarChart`, and `TrendBarChart` using palette `['#16493d', '#78a92f', '#2f8a6e', '#d9ec74', '#c47454', '#567168', '#9ab9ae']` with `aria-label` roles.
- **Interactive Maps (`components/maps/`):**
  - `CityIntelligenceMap.js`, `ComplaintMap.js`, `LocationSelector`, and `VehicleMonitoringPage` use Leaflet + OpenStreetMap tiles with `zoomAnimation: false`, `fadeAnimation: false`, and safe disposal guards.
  - Heatmap radius scales by `priorityScore` (`>= 80` crimson `#b9382c`, `>= 60` amber `#d9822b`, default emerald `#2f8a6e`); multi-report clusters render in `#d9ec74` with `#0b3028` strokes.
- **Evidence Comparison Slider (`ResolutionComparison`):**
  - Interactive drag/range stage (`320px` desktop / `240px` mobile) clipping Before vs After evidence with a circular `var(--lime)` handle (`compare-handle`) plus side-by-side comparison toggle.
- **Smart Civic Controls:**
  - `VoiceReporter.js` (multilingual voice-to-text controls), `offlineDrafts.js` (local draft chip recovery), `CivicAssistantWidget.js` (floating conversational civic assistant with live/fallback labels), and `.duplicate-warning` callout cards.

---

## 7. Responsive Rules, Accessibility & PWA

- **Breakpoints (`polish.css` & `global.css`):**
  - `<= 1100px`: Workspace hero, two-column charts, profile layout, and intelligence filters collapse to single column.
  - `<= 900px`: Public navbar links fold into expandable panel; desktop sidebar becomes an off-canvas `276px` slide-in drawer with backdrop (`left: -300px` -> `0`); form submit and search rows stack; verification grids step down to 2 columns.
  - `<= 600px`: KPI grid compresses to `1fr 1fr`; verification/AI matrices stack to 1 column; profile chip hides text label; comparison stage sets `height: 240px`; AI assistant dock anchors `12px` from screen edges.
- **Accessibility:**
  - Universal `:focus-visible` ring (`3px solid var(--lime)`, `2px` offset).
  - Semantic landmarks, `aria-label` attributes on SVG charts/maps/drawers, `40px`+ hit targets on icon triggers, and `@media (prefers-reduced-motion: reduce)` motion suppression (`0.01ms`).
- **PWA (`frontend/public/manifest.json` & `sw.js`):**
  - `display: "standalone"`, `theme_color: "#0b3028"`, `background_color: "#f6f7f2"`, registered service worker (`index.js`), and quick launch shortcuts for `/citizen/submit-complaint` and `/track`.
