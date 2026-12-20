# Bengaluru Verified Governance & Data Sources

> **Verification Policy:** No official ward boundary, corporation mapping, officer roster, or agency data may be fabricated. Every external dataset integrated into CivicPulse Bengaluru must carry a verifiable source URL, license, retrieval date, and SHA-256 checksum in `backend/data/bengaluru/manifest.json`.

## 1. Verified Legal & Governance Baseline

1. **Greater Bengaluru Governance Act, 2024 (Karnataka Act No. 36 of 2025)**
   - **Enactment / Gazette:** Governor's assent April 23, 2025; gazetted April 24, 2025.
   - **Effective Date:** Came into force May 15, 2025, superseding the BBMP Act, 2020.
   - **Operational Establishment:** Greater Bengaluru Authority (GBA) constituted August 26, 2025; formal dissolution of unified BBMP and operationalization of five City Corporations notified September 2, 2025.
   - **Verified Structural Breakdown (369 total wards per final delimitation):**
     - **Bengaluru West City Corporation:** 112 wards
     - **Bengaluru North City Corporation:** 72 wards
     - **Bengaluru South City Corporation:** 72 wards
     - **Bengaluru East City Corporation:** 50 wards
     - **Bengaluru Central City Corporation:** 63 wards
   - **Reference Sources:**
     - PRS Legislative Research bill/act tracker (`prsindia.org`)
     - Government of Karnataka / BBMP transition notifications (`bbmp.gov.in`)

## 2. Bengaluru Civic Agencies & Helplines (For Advisory Citizen Guidance)

| Agency | Civic Domain | Verified Public Portal / Helpline |
| :--- | :--- | :--- |
| **GBA / City Corporations (Sahaaya 2.0)** | Municipal roads, potholes, solid waste, streetlights, stormwater drains, municipal public health | `nammabengaluru.org.in` / Helpline **1533** |
| **BWSSB** (Bangalore Water Supply and Sewerage Board) | Drinking water supply, water contamination, underground drainage (UGD), sewage overflow, manholes | `cms.bwssb.gov.in` / Helpline **1916** |
| **BESCOM** (Bangalore Electricity Supply Company) | Power outages, snapped/live overhead wires, transformer faults, billing/metering | `bescom.co.in` / Helpline **1912** |
| **BDA** (Bangalore Development Authority) | Master planning, BDA layouts, land/site allotments | Official BDA portal |
| **Sakala** (Karnataka Guarantee of Services to Citizens) | Statutory time-bound service guarantees & delayed-service appeals | `sakala.kar.nic.in` / Praja Seve Helpline **1902** |

## 3. Open Spatial & Ward Boundary Data Sources

| Dataset | Publisher / Community Mirror | Formats | Planned Ingestion Strategy (Task 04) |
| :--- | :--- | :--- | :--- |
| **GBA 369-Ward Boundaries & Corporation Mapping** | OpenCity Bengaluru / Bharatlas (`opencity.in` / `bharatlas.com`) & Karnataka Gazette Delimitation Notifications | GeoJSON, Parquet, KML | Download & verify official open-licensed GeoJSON (`CC0` / `ODbL`), store exact checksum + metadata in `backend/data/bengaluru/manifest.json`. |
| **BBMP Historical Ward Layers (198 / 243 wards)** | OpenCity / DataMeet GitHub (`github.com/datameet`) | GeoJSON / TopoJSON | Reference only if historical comparison is needed; primary routing uses GBA 5-corporation / 369-ward dataset when ingested. |
| **Karnataka GIS (KGIS)** | Karnataka State Remote Sensing Applications Centre (KSRSAC) | Web map portals | Authoritative reference for administrative boundaries and infrastructure metadata. |
| **OpenStreetMap Nominatim** | OpenStreetMap Foundation (`nominatim.openstreetmap.org`) | JSON reverse geocoding | Used strictly via backend proxy with caching, user-agent attribution, rate limiting (`<= 1 req/sec`), and local fallback (never raw unthrottled browser calls). |

## 4. Synthetic vs. Verified Data Boundary

- **Verified Data:** Five City Corporation names, legal ward counts (`112 / 72 / 72 / 50 / 63 = 369`), official agency names & public helpline short codes (`1533`, `1916`, `1912`, `1902`), and any downloaded open-licensed GeoJSON recorded in `manifest.json`.
- **Synthetic Development Data:** Demo citizen accounts, demo officer/field worker accounts, sample grievance records, and synthetic training examples used during local testing are **explicitly flagged** (`is_demo = 1`) and isolated in development seeders (`seed_demo_grievances()`), never represented as real citizen complaints or official government records.
- **Data Provenance Rule for Task 04:** If live internet fetch of the official OpenCity/Bharatlas GBA 369-ward GeoJSON is blocked or unavailable during Task 04, CivicPulse Bengaluru will **not** invent fake 369-ward coordinates; instead, Task 04 will ingest only verified corporation metadata + any verifiably downloaded/cached open GeoJSON and explicitly document missing boundary files as a blocker until provided.
