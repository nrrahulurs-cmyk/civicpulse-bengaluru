# ADR-015: Telegram infrastructure

- **Status:** Accepted on 2026-12-14 (TG-02B)
- **Builds on:** [ADR-014](ADR-014-telegram-replaces-whatsapp.md)

## Library

| Option | For | Against |
| :--- | :--- | :--- |
| aiogram 3.34 | Complete and asynchronous | Adds aiohttp beside our httpx. Its routers and conversation states repeat what `app/messaging/` already keeps in the database |
| python-telegram-bot 22.8 | Complete, and uses httpx | Its application object wants to own the loop, the states and the queue. Updates wait in memory, so saving them first means bypassing it |
| **Direct HTTPS with httpx (kept)** | Already live and tested. 19 API methods in use. No new dependency | New Telegram features must be added by hand |

The existing client stays. The work runs in threads because the database layer is synchronous, so no request blocks the API.

## Decisions

1. **Save, then acknowledge.** Each update goes into `telegram_updates`, unique by bot and `update_id`. Only then does the polling position move, or the webhook answer `200`.
2. **Three processors.** Different citizens are handled side by side. One citizen's messages stay in order.
3. **Retries.** A failed update is tried 5 times, after about 2, 8, 32 and 128 seconds. The citizen is then asked to send it again, and an operator can queue it again for 7 days. A reply is retried 8 times over about an hour. When Telegram answers `429`, all replies wait for `retry_after`.
4. **No repeated replies.** A reply with an unknown result is never sent again automatically.
5. **Polling or webhook, never both.** `TELEGRAM_MODE` selects one. Starting in one mode turns the other off at Telegram. If another program takes the bot, the app reports a conflict and does not fight for it.
6. **One server runs the bot.** A PostgreSQL lock decides which. Another server waits and takes over within seconds if the first stops.
7. **Polling is the default.** It needs no public address and costs nothing. Webhook mode is ready for hosting with HTTPS.

## Privacy

A saved update is encrypted and erased as soon as it is processed. A failed one is erased after 7 days. The remaining record, with no content, is deleted after 30 days.
