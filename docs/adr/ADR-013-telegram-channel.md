# ADR-013: Telegram as a second citizen channel

- **Status:** Accepted by the project owner on 2026-12-14
- **Amended by:** [ADR-014](ADR-014-telegram-replaces-whatsapp.md). WhatsApp has since been removed
- **Amends:** ADR-012, which allowed WhatsApp only

## Context

Meta locked the WhatsApp Business account (error 131031) until the business is verified, and verification needs a registered organisation. The project needs real people to report problems now, at no cost.

## Decision

- Add the official Telegram Bot API as a second channel. WhatsApp stays in the code for when Meta unlocks the account.
- Reuse the WhatsApp conversation, outbox, tables and officer dashboard. `whatsapp_sessions.channel` and `grievances.source_channel` record the origin (migration `0014`).
- Receive messages by long polling. The bot needs no public address, tunnel or webhook.
- `TELEGRAM_BOT_TOKEN` switches the channel on. It works whatever `WHATSAPP_MODE` is.

## Rules

- Private chats only. Each person must accept the bilingual notice before anything else is processed.
- A complaint needs a map pin that falls inside one Bengaluru ward. Text such as "near the bus stop" is not enough to route it.
- The Telegram user ID is stored encrypted, with a keyed hash for lookup. Dashboards never show it.
- Bot API URLs contain the token, so request URLs are not logged.

## Consequences

- Telegram bot chats are not end-to-end encrypted, and files over 20 MB cannot be downloaded.
- Telegram keeps unread messages for at most 24 hours, so messages sent during a longer outage are lost.
- Telegram does not report delivery or reading to bots. "Sent" means that Telegram accepted the message.
- Only one running copy of the app can use a bot token at a time.
