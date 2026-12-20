# ADR-014: Telegram replaces WhatsApp

- **Status:** Accepted by the project owner on 2026-12-14 (TG-01)
- **Supersedes:** the WhatsApp parts of ADR-012, and the "WhatsApp stays in the code" decision in ADR-013

## Context

Meta locked the WhatsApp account until a registered organisation is verified. No live WhatsApp message was ever sent or received. Telegram is live, free and uses the same grievance service.

## Decision

- Telegram is the only messaging channel. The WhatsApp webhook, Cloud API client, simulator, operator scripts and Meta settings are removed.
- The code that Telegram shares moves from `app/whatsapp/` to `app/messaging/`.
- Officer routes become `/conversation`, `/conversation/replies` and `/messaging/health`.
- WhatsApp records stay readable. They cannot be answered and send no updates.

## Names kept on purpose

| Name | Why it stays |
| :--- | :--- |
| Tables `whatsapp_sessions`, `whatsapp_messages`, `whatsapp_webhook_events` and their model classes | They hold the live Telegram conversations. A rename is a risky migration with no benefit to users. |
| Folder `uploads/whatsapp_cloud/` | Stored attachments point to it. |
| Button value `accept_whatsapp_privacy_v1` | Buttons already in citizens' chats send it. |
| Key derivation constants in `security.py` and the development identity key | Changing them disconnects every existing conversation. |
| Setting name `WHATSAPP_PHONE_HMAC_SALT` | Still accepted as the old name of `MESSAGING_IDENTITY_KEY`. |

## Consequences

- Bringing WhatsApp back means writing a new channel beside `app/telegram/`. The old code is in the TG-01 backup.
- Columns used only by WhatsApp (`phone_encrypted`, `chaos_config_json`, `last_cloud_inbound_at`, `is_interrupted`, `ingress_digest`) are unused. They can go in a later migration.
