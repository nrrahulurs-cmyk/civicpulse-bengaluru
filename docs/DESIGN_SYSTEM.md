# CivicPulse AI design system

[DESIGN.md](DESIGN.md) defines the visual identity. The implementation follows the existing application structure across nine HTML pages and the Citizen and Government Next.js apps.

## Source of truth

| Area | Implementation |
| --- | --- |
| Palette and themes | [tokens.css](../frontend/css/tokens.css) defines the light and dark values for ink, forest, lime, surfaces, semantic states and elevation. |
| Typography | Manrope for headings and counters, DM Sans for interface copy, and Noto Sans Kannada for Kannada glyphs. All are served locally with the accompanying font licenses. |
| Shared HTML styles | [style.css](../frontend/css/style.css) loads tokens, [base styles](../frontend/css/base.css), [components](../frontend/css/components.css) and [portal layouts](../frontend/css/portals.css) in that order. |
| Shared Next.js styles | The [design tokens package](../packages/design-tokens/src) consumes the same palette and fonts and provides the workspace styles for both apps. |
| Logo | The [vector assets](../frontend/css/brand) combine a location pin, three-tower skyline and pulse waveform. |
| Theme selection | The [HTML theme controller](../frontend/js/theme.js) and [Next.js header](../packages/design-tokens/src/workspace-header.tsx) use the system preference by default and store an explicit choice under `civicpulse-theme`. |

## Existing portal patterns

- Citizen workflows share a 282 px sidebar with a mobile drawer at 900 px. The Admin and Municipal views use the existing role-scoped staff page and the same shell.
- Authentication uses a split layout, labeled inputs and keyboard-operable password visibility. Inline messages retain their existing live regions.
- Controls share 8 px input and 9 px button radii. Cards use 16 px radii and hairline borders. Hero panels use 24 px radii.
- Text labels identify grievance and routing states. The modal and evidence viewer have separate Escape actions and restore keyboard focus.
- Known Kannada text uses a 1.75 line height. This update styles bilingual content already present in the project. Full interface translation remains tracked separately.

[Playwright walkthrough and verification](TEST_REPORT.md#civicpulse-ai-design-foundation-2026-12-16)
