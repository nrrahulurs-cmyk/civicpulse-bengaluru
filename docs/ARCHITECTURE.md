# System Architecture — CivicPulse Bengaluru

> **Version:** 4.0 (TG-01, 2026-12-14). Telegram is the messaging channel ([ADR-014](adr/ADR-014-telegram-replaces-whatsapp.md)).
> Dashed items are planned and do not exist yet.

## 1. Components

```mermaid
flowchart LR
    subgraph People
        C1["Citizen on Telegram"]
        C2["Citizen on the web"]
        O["Municipal officer"]
        A["Administrator"]
        F["Field worker"]
    end

    TG["Telegram Bot API"]
    CP["Citizen Portal<br/>frontend/"]
    MP["Municipal Portal<br/>frontend/"]
    AP["Admin Portal screens<br/>TG-05B"]
    PWA["Field Worker PWA<br/>Task 25"]

    subgraph API["FastAPI application, backend/"]
        W["app/telegram<br/>inbox and workers"]
        M["app/messaging<br/>conversation, outbox, evidence"]
        R["routers/grievances<br/>routers/officer_messaging"]
        AD["routers/admin"]
        AU["app/auth<br/>OIDC, MFA, roles, sessions"]
        G["app/services/grievance_service<br/>one set of complaint rules"]
        J["app/jurisdiction<br/>wards and agencies"]
        AI["ai/ classifier and priority<br/>local whisper.cpp"]
    end

    DB[("PostgreSQL 16<br/>PostGIS, pgvector")]
    FS[("Private uploads folder")]

    C1 <--> TG
    W <-->|long polling, HTTPS| TG
    W --> M --> G
    C2 --> CP --> R
    O --> MP --> R
    A -.-> AP -.-> AD
    F -.-> PWA -.-> R
    R --> AU
    AD --> AU
    R --> G
    R -->|officer reply, status update| M
    M --> AI
    G --> AI
    G --> J
    G --> DB
    M --> DB
    AU --> DB
    M --> FS
    R --> FS
```

`apps/citizen-web` and `apps/gov-web` are landing pages that link to the portals in `frontend/`.

## 2. A Telegram complaint

```mermaid
sequenceDiagram
    participant P as Citizen
    participant T as Telegram
    participant W as Telegram worker
    participant M as Conversation
    participant G as Grievance service
    participant D as Database
    participant O as Officer dashboard

    P->>T: Message, photo, voice or location
    W->>T: getUpdates
    T-->>W: Update
    W->>D: Save the update
    W->>T: Acknowledge it
    W->>M: One message
    M->>D: Save the message, draft and queued reply together
    W->>T: Send the queued reply once
    P->>T: Confirm and submit
    T-->>W: Update
    W->>M: Confirmation for this exact draft
    M->>G: create_grievance_record
    G->>D: Grievance, evidence, AI result, notification, audit event
    O->>D: Refreshes every 15 seconds through the API
```

- An update is saved before it is acknowledged to Telegram, so a crash loses nothing. Its ID is unique, so a repeat changes nothing.
- Failed updates and replies are retried with growing delays ([ADR-015](adr/ADR-015-telegram-infrastructure.md)).
- A reply is committed together with the turn that caused it, then sent in order. If the result of a send is unknown, it is not repeated.

## 3. Rules that hold for every channel

1. Complaint rules live only in `grievance_service.py`. A channel collects input and shows results.
2. A new channel gets its own folder beside `app/telegram/` and reuses `app/messaging/`.
3. AI only advises. Officers decide.
4. All files are validated, cleaned of location data and served only to people allowed to see the complaint.

## 4. Deployment today

One computer runs the API with its Telegram worker, the static portals and PostgreSQL in Docker. Only one copy of the app runs the bot at a time. Others wait for it to stop. Production gaps are in the [audit](TG-01_AUDIT.md#5-security-risks-and-production-blockers).
