# Bengaluru geospatial routing

Telegram accepts the native **Send my location** button, pasted coordinates, and a written Bengaluru locality or landmark. The bot asks for confirmation before filing. Choose **Use this location** for a written location or an ambiguous pin, or **I can't share a location** to file for review. Exact pin matching uses PostGIS. A point shared by multiple polygons, a point on the polygon boundary, a contradictory ward and pin, or an unmatched locality can be retained for review.

When a typed location and a pin resolve to different wards, Telegram asks for a replacement pin or offers staff review. This works whether the pin or the text arrives first. If the citizen chooses review and submits, the portal retains the typed locality and GPS coordinates together, with no assigned ward. Voice transcripts remain part of the complaint evidence. A recognized or AI-inferred place name cannot set the filing location. Citizens can supply the place as a pin, coordinates, or typed text.

## Boundary provenance

The Greater Bengaluru Governance Act took effect on 15 May 2025. The corporation notification followed on 2 September 2025. The ward delimitations were published on 19 November 2025, with a December corrigendum covering Central ward names and descriptions. CivicHelp uses the existing checksum-verified OpenCity/Bharatlas CC0-1.0 digitization of 369 wards across five corporations. The source index records the gazettes and amendments. During operational disputes, use the applicable gazette and the corporation's official ward records. [Government of Karnataka governance chronology](https://bengaluruwest.karnataka.gov.in/about-gba) · [Ward dataset and gazettes](https://data.opencity.in/dataset/gba-wards-delimitation-2025) · [Central ward corrigendum](https://data.opencity.in/dataset/863209cb-4ced-4f51-b5c5-156939c50922/resource/775deee6-b5bc-448a-9eb7-e990ac009a04/download/9478.pdf)

`GET /api/v1/jurisdictions/provenance` exposes the verified bundle version, source URLs, file hashes, licensing, publication dates and retrieval dates. The government web workspace renders the same ward bundle in MapLibre. It uses local ward GeoJSON with no third-party basemap request. The ward directory provides a text alternative.

## Routing and review

1. PostGIS determines the ward and city corporation. The complaint category and asset description determine the potential service department. The municipal department handles ordinary roads, street lighting, parks and public infrastructure. The agency registry informs suggestions for BWSSB water and sewerage, BESCOM power distribution, BSWML solid waste, and BTP signals. Mixed drains and unclear asset ownership go to review. BDA or another registered agency can be selected by an authorized administrator after ownership is verified. [Government BSWML notice](https://bbmp.gov.in/notifications/public%20notice%20dated%2022.08.2024.pdf) · [BESCOM Karnataka](https://bescom.karnataka.gov.in/) · [GBA agency directory entry points](https://bengalurueast.karnataka.gov.in/)
2. Automatic assignment requires exactly one active, approved, non-demo officer with an explicit grant and triage permission for the proposed office, jurisdiction and ward. Telegram reports with an uncertain category also go to **Unassigned triage**. They retain the resolved ward, original complaint and evidence, so staff can review the category and then assign the case. A configured, non-demo SLA policy is applied only from the responsible organization for the incident category and priority. No deadline is promised while the case is unassigned or a policy is missing.
3. In the existing officer dashboard, filter by **Unassigned triage**. With GBA administrator permissions, open **Correct routing**, search and select the confirmed ward, choose an eligible organization and officer, enter the reason, and save. The server validates the roster again under a grievance lock. An active work order must be resolved before a transfer. Old active assignments end, evidence and the AI evaluation follow the case, and the reason and former ownership are written to the audit trail. The tracking reference stays the same.
4. Configure real staff through existing onboarding and scoped grants before enabling operational routing. A registry entry records a potential responsibility. It does not create an officer, supply agency credentials, or send a government request. The integrations continue in dry-run mode. Existing records are not bulk reassigned.

## Sample locations checked

The read-only check ran against local PostGIS 3.7 using the stored, checksum-verified bundle. Coordinates are representative points, and listed numbers are ward numbers within the indicated corporation.

| Point | Coordinates | Corporation | Result |
| --- | --- | --- | --- |
| Kengeri | 12.9152, 77.4827 | West | 21, Kengeri |
| Yelahanka | 13.1000, 77.5963 | North | 1, Raja Kempegowda ward |
| Lalbagh | 12.9507, 77.5848 | Central | 40, Ashoka Pillar |
| Cubbon Park | 12.9763, 77.5929 | Central | 4, Sampangirama Nagar |
| Whitefield | 12.9698, 77.7500 | East | 39, Hagaduru |
| Koramangala | 12.9279, 77.6271 | South | 28, Kormangala East |
| New Delhi | 28.6139, 77.2090 | Outside Bengaluru | No ward |

This sample checks known locations in all five corporations. It does not certify every boundary segment, service territory or ward alias.

A separate read-only PostGIS check took one `ST_PointOnSurface` probe per stored ward polygon. All 369 probes resolved uniquely to their source ward with the same `ST_Covers` and `ST_Contains` predicates used for intake. This checks consistency of the stored shapes and the query. Independent field verification is needed for disputed boundaries or asset ownership.
