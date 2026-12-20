# Low-Level Design (LLD) — CivicPulse Bengaluru

> **Version:** 2.1 (TG-03, 2026-12-14). Section 2 describes the built rules. The other sections are the Task 02 blueprint.

---

## 1. Target Package & Module Organization

```text
backend/
├── alembic/                         # Task 03: Versioned DB migrations
├── alembic.ini
├── pyproject.toml                   # Task 02: ruff, mypy, pytest configuration
├── app/
│   ├── core/
│   │   ├── config.py                # pydantic-settings (APP_ENV, DB URL, CORS, secrets)
│   │   ├── logging.py               # Structured JSON logger + request_id contextvar
│   │   ├── middleware.py            # RequestID, SecurityHeaders, RateLimiter
│   │   └── exceptions.py            # Standard ErrorEnvelope & HTTP exception handlers
│   ├── db/
│   │   ├── base.py                  # SQLAlchemy 2.0 DeclarativeBase & Engine/Session
│   │   └── models/                  # jurisdiction, users, grievances, audit, privacy, interop
│   ├── auth/
│   │   ├── security.py              # bcrypt, HMAC/opaque session hashes, CSRF verification
│   │   ├── dependencies.py          # get_current_user, require_roles, scope guards
│   │   └── router.py                # /api/v1/auth/* + legacy aliases
│   ├── jurisdiction/
│   │   ├── loader.py                # Verified manifest.json + GBA/5-corp/ward ingestion
│   │   ├── router.py                # /api/v1/jurisdictions/*
│   │   └── routing_rules.py         # (corporation, ward, category) -> agency + department
│   ├── geo/
│   │   ├── spatial.py               # Pure-Python ray-casting Point-in-Polygon + bbox index
│   │   ├── nominatim.py             # Cached, rate-limited reverse geocoding proxy
│   │   └── router.py                # /api/v1/geo/*
│   ├── grievances/
│   │   ├── state_machine.py         # Valid transitions, role guards, side effects
│   │   ├── sla.py                   # SLA calculator & idempotent escalation sweep
│   │   ├── media.py                 # Pillow magic-byte verification & EXIF stripping
│   │   └── router.py                # /api/v1/grievances/* + legacy aliases
│   ├── ai/
│   │   ├── classifier.py            # Cached singleton TF-IDF + calibration + attribution
│   │   ├── priority.py              # Negation-aware word-boundary hazard scorer
│   │   ├── duplicates.py            # Spatial + TF-IDF cosine duplicate matcher
│   │   └── router.py                # /api/v1/ai/*
│   ├── analytics/
│   │   └── router.py                # Scoped SQL aggregations + CSV/JSON export
│   ├── audit/
│   │   ├── service.py               # Append-only SHA-256 chained audit writer + verifier
│   │   └── router.py                # /api/v1/audit/* (auditor / gba_admin)
│   ├── privacy/
│   │   └── router.py                # DPDP notice, consent, export, erasure
│   └── interop/
│       └── open311.py               # Open311 GeoReport v2 & outbox dry_run adapter
├── data/bengaluru/                  # Verified datasets & manifest.json
├── ai/                              # Training corpus, CLI train_model.py, model_card.json
└── tests/                           # Comprehensive unit, security, migration & API suites

frontend/
├── index.html                       # Bilingual Citizen/Staff portal landing
├── manifest.webmanifest             # Task 27: PWA metadata
├── sw.js                            # Task 27: Offline asset cache & sync
├── css/
│   ├── tokens.css                   # Contrast-verified colors, Kannada typography tokens
│   ├── base.css                     # Reset, skip links, focus-visible, landmarks
│   ├── components.css               # Cards, forms, modals, SLA badges, timeline, tables
│   └── portals.css                  # Citizen, Ops, Command & Auditor layouts
├── i18n/
│   ├── en.json                      # English strings
│   └── kn.json                      # Kannada strings
├── js/
│   ├── core/api.js                  # Cookie + CSRF fetch wrapper & unified error handler
│   ├── core/i18n.js                 # Locale loader, DOM translator, lang switcher
│   ├── core/dom.js                  # XSS-safe element builders (zero unsafe innerHTML)
│   ├── core/offline.js              # IndexedDB draft queue
│   ├── modules/geo.js               # Ward selector, map picker, backend reverse-geocode
│   ├── modules/citizen.js           # Citizen auth, dashboard, submit, track, notifications
│   ├── modules/ops.js               # Field worker / ward / dept / supervisor operations
│   └── modules/admin.js             # Corp/GBA command analytics & auditor verifier
└── pages/                           # Clean HTML templates (0 inline style/script)
```

---

## 2. Grievance Status Rules

**Built in TG-03** in [grievance_workflow.py](../backend/app/services/grievance_workflow.py). The officer dashboard, the web and Telegram all use this one table. A change outside it returns `400`.

```mermaid
stateDiagram-v2
    [*] --> Submitted
    Submitted --> Triaged
    Submitted --> Assigned
    Submitted --> Escalated
    Triaged --> Assigned
    Triaged --> Field_Inspection
    Triaged --> In_Progress
    Triaged --> Rejected
    Triaged --> Escalated
    Assigned --> Field_Inspection
    Assigned --> In_Progress
    Assigned --> Escalated
    Field_Inspection --> In_Progress
    Field_Inspection --> Pending_Verification
    Field_Inspection --> Escalated
    In_Progress --> Pending_Verification
    In_Progress --> Resolved
    In_Progress --> Escalated
    Pending_Verification --> Resolved
    Pending_Verification --> In_Progress
    Escalated --> Assigned
    Escalated --> In_Progress
    Escalated --> Resolved
    Escalated --> Rejected
    Resolved --> Reopened: citizen only
    Reopened --> Triaged
    Reopened --> Escalated
```

| Change | Who | Also required |
| :--- | :--- | :--- |
| To `Triaged` | `grievance:triage` | |
| To `Assigned` | `grievance:assign` | An active assignment. The screen to create one arrives in TG-06, so this choice is hidden until then |
| To `Field Inspection`, `In Progress`, `Pending Verification` | `grievance:work` | A field worker must be assigned to the complaint |
| `Pending Verification` back to `In Progress` | `grievance:resolve` | |
| To `Resolved` | `grievance:resolve` | |
| To `Rejected` | Supervisor, corporation or city administrator | A reason of 15 to 500 characters, sent to the citizen |
| To `Escalated` | Supervisor, corporation or city administrator | |
| `Resolved` to `Reopened` | The citizen who filed it, by web or Telegram | Within 7 days of `resolved_at`, at most 2 times, a reason of 10 to 500 characters |

**Differences from the first design**

- `Triaged` can go straight to `Field Inspection` or `In Progress`, because officers cannot be assigned yet. Review this in TG-06.
- `Under Review` is an old name for `Triaged`. Old complaints keep it, and nothing moves into it.
- A note is optional except when rejecting.
- Automatic escalation, on a missed deadline or a second reopening, is planned for TG-06.

Each change locks the complaint, then writes the status, a `grievance_status_history` row, a notification and an audit event together.

---

## 3. Core Algorithms & Low-Level Pipelines

### 3.1 Spatial Ward Resolution (`app/geo/spatial.py`)
1. Validate coordinates lie inside Greater Bengaluru bounding guard (`12.73 <= lat <= 13.18`, `77.37 <= lon <= 77.88`); otherwise return `ERR_OUT_OF_BENGALURU_BOUNDS`.
2. Filter candidate wards whose precomputed `(bbox_min_lat, bbox_min_lon, bbox_max_lat, bbox_max_lon)` encloses `(lat, lon)`.
3. Execute even-odd **Ray-Casting Point-in-Polygon** across exterior & hole rings of candidate `GeoJSON` `Polygon` / `MultiPolygon` geometries.
4. Return matched `{ward_id, ward_number, ward_name_en, ward_name_kn, corporation_id, corporation_code, resolution_method: "polygon_exact"}`. If polygons are not loaded (e.g., pending boundary dataset), return `resolution_method: "unmapped_manual_required"` without guessing.

### 3.2 Pillow Media Hardening (`app/grievances/media.py`)
1. Stream upload up to `10 MB + 1` byte; abort `413` if exceeded.
2. Open bytes with `PIL.Image.open(io.BytesIO(raw))` and execute `img.verify()` (reject corrupt/polyglot payloads with `415`).
3. Re-open decoded image, normalize orientation using `ImageOps.exif_transpose(img)` *before* discarding EXIF, convert to clean RGB/RGBA if needed, and re-save into a brand-new buffer **without** `exif` or `info` metadata (`exif_stripped=True`).
4. Compute `sha256_checksum` over sanitized bytes and write atomically to `<UPLOAD_DIR>/<stage>/<uuid>.<ext>`.

### 3.3 Hash-Chained Audit Log (`app/audit/service.py`)
1. Inside the same DB transaction (`SERIALIZABLE` / locked read of latest `entry_hash`), read `prev_hash = latest_row.entry_hash or ("0" * 64)`.
2. Construct canonical UTF-8 JSON string of `{event_type, actor_user_id, actor_role, target_type, target_id, details_json, prev_hash, request_id, created_at}` with `sort_keys=True, separators=(",", ":")`.
3. Compute `entry_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()`.
4. `verify_audit_chain()` iterates ascending `audit_id` and validates both `row.prev_hash == expected_prev_hash` and `recomputed_hash == row.entry_hash`, returning exact first corrupted `audit_id` if tampered.

### 3.4 Explainable Bilingual AI & Duplicate Matching (`app/ai/`)
- **Classifier (`classifier.py`):** Singleton `joblib` load at startup/first call under `threading.Lock`. Combines `TfidfVectorizer` (word n-grams `1..2` + char_wb n-grams `3..5` supporting Kannada Unicode `\u0C80-\u0CFF` & English) with `CalibratedClassifierCV(LinearSVC)` or `LogisticRegression`. Extracts top contributing terms per prediction via `tfidf * coef_` dot product and sets `needs_review = confidence < 0.65`.
- **Negation-Aware Priority (`priority.py`):** Replaces naive `word in text` with compiled word-boundary regexes (`\b...\b`) plus a 3-token pre-window negation check (`no`, `not`, `without`, `resolved`, `false`, `ಇಲ್ಲ`, `ಅಲ್ಲ`) so `"no live wire"` does not trigger `Critical`.
- **Duplicate Detector (`duplicates.py`):** Queries open grievances in the same `ward_id` (or within `500m` Haversine if coordinates exist) from the past `30 days`, computes cosine similarity on TF-IDF vectors, and returns matches with `similarity >= 0.45`.
