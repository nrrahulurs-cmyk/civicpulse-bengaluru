# ADR-012: WhatsApp-First Citizen Channel, Offline Field Worker PWA & Zero-Budget Local AI Architecture

- **Status:** Accepted (Strategic Realignment after Task 05)
- **Superseded in part by:** [ADR-014](ADR-014-telegram-replaces-whatsapp.md), for everything about WhatsApp
- **Date:** 2026-12-11
- **Supersedes / Updates:** `ADR-009` (native React Native/Expo mobile app `apps/mobile` cancelled) and `ADR-004` (expanded with local Ollama & Whisper pipelines)

## Context

Following verified completion of Tasks 01–05, the product strategy realigned around three constraints:
1. **WhatsApp-First Citizen Reach:** Bengaluru citizens should submit, track, upload evidence, and verify closures directly via WhatsApp without installing a standalone app, complemented by an accessible web alternative (`citizen-web` / `frontend/`).
2. **Strict ₹0 Additional Development Budget:** No paid AI APIs (OpenAI/Anthropic/Gemini), paid map APIs (Google Maps), hosted PaaS/cloud databases, native app-store developer accounts, or third-party WhatsApp BSP fees.
3. **Target Developer Workstation Constraints:** Verified Apple MacBook Air **M4** with **16 GiB** unified RAM, `/opt/homebrew/bin/ollama` + `/opt/homebrew/bin/ffmpeg` installed, `5.5 GiB` existing Ollama model cache (`gemma3:4b`, `qwen2.5-coder:1.5b`, `llama3.2:1b`, `nomic-embed-text`), `openai-whisper`, and constrained free storage (`1.3 GiB` free on `/dev/disk3s5`).

## Decision

1. **Cancel Native Android/iOS App (`apps/mobile`) & Field Mobile Native Builds:**
   - Retire `@civicpulse/mobile` (`apps/mobile`) in Task 06 cleanly. Replace native field apps with a responsive, mobile-first (`375px`), offline-capable **Field Worker PWA** (`Service Worker` + `IndexedDB` + background sync) requiring `$0` Play Store / App Store distribution cost.
2. **Official Meta WhatsApp Cloud API + Unlimited Free Internal Simulator:**
   - Build a unified `app/whatsapp/` message processor behind strict `X-Hub-Signature-256` HMAC webhook verification and `message_id` idempotency.
   - Integrate directly with existing Task 04/05 FastAPI grievance/auth/notification/database services (`PostgreSQL`, `Grievance`, `Attachment`, `Notification`, `AuditEvent`).
   - Run **unlimited free local testing** via an internal **WhatsApp Simulator** (`WHATSAPP_MODE=simulator`, strictly disabled when `APP_ENV=production`) generating valid signed webhook events, interactive buttons/lists, media uploads, and voice notes; switch seamlessly to the authorized **Meta WhatsApp Cloud API** test environment via `WHATSAPP_MODE=cloud_api` without code rewrites.
3. **Local-Only AI & Free Open Geospatial Stack (`$0` Marginal Cost):**
   - Keep real-time intake fast via cached **scikit-learn bilingual TF-IDF** (`< 25 ms`).
   - Run async heavy reasoning on locally cached **`gemma3:4b`** (primary multimodal + Kannada/English drafting/summarization) and **`llama3.2:1b`** (lightweight extraction fallback), **`nomic-embed-text`** / TF-IDF embeddings for duplicates, and local **`openai-whisper`** (`tiny`/`base`) + `ffmpeg` for WhatsApp voice notes—avoiding large `> 4.5 GB` model downloads to respect the `16 GiB` RAM and `1.3 GiB` free storage headroom.
   - Use verified local ward polygons (`backend/data/bengaluru/`), OSM + cached/throttled Nominatim proxy (`<= 1 req/s`), and open-source Leaflet tiles (`$0` map APIs).

## Consequences

- **Positive:** Eliminates app-install friction for citizens, removes `$0`-violating API/store dependencies, reuses existing M4 local models without exhausting storage, and leverages all Tasks 01–05 security/RBAC/PostgreSQL controls untouched.
- **Negative / Mitigation:** Requires clear separation between simulator mode (`development`/`test`) and Meta Cloud API mode (`production`), enforced at config/startup level and covered by webhook/simulator security tests.
