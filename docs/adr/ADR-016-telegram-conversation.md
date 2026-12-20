# ADR-016: Telegram conversation design

- **Status:** Accepted on 2026-12-15 (TG-03B)
- **Builds on:** [ADR-014](ADR-014-telegram-replaces-whatsapp.md), [ADR-015](ADR-015-telegram-infrastructure.md)

## Context

The bot worked, but it felt like a menu: the same list after every answer, a fixed sequence of questions, and words that had to match exactly. The request was a Kannada-first conversation inside normal Telegram chats, with no Mini App and no separate citizen frontend.

## Decisions

1. **Plain words first.** A citizen can describe a problem, ask "what happened to my complaint?", ask for a person or say thanks without a command. Commands and buttons are shortcuts to the same actions.
2. **One keyboard, few menus.** A reply keyboard with four keys (Report, My complaints, Services, Help) stays under the text box. Inline buttons appear only on the message they belong to. The menu is not repeated after every answer.
3. **Kannada first.** The welcome shows Kannada, then English. New sessions start in Kannada. Until the citizen chooses a language, the bot answers in the language of their last clear message, including Kannada written in English letters. After `/language`, it keeps the chosen one.
4. **Ask only what is missing.** A report needs details, a location inside one ward, and a yes to the latest summary. The bot asks only for the part that is missing. The citizen can edit the details, location or type from the summary, go back one step, cancel, or start over.
5. **Nothing is lost by a side question.** A command or a question in the middle of a report answers that question and offers to continue the report.
6. **Help from a person.** "Message the staff" sends the citizen's next text to the staff of that complaint. The officer dashboard marks it "Citizen is waiting for an answer" until an officer replies. The officer's reply arrives with a Reply button, and the citizen can also answer with Telegram's own Reply.
7. **Emergencies first.** Words about danger to a person, fire, or a fallen live wire get 112 (and 108 or BESCOM 1912 when they fit) before anything else, once per report. The bot says it cannot send emergency help. A message only about danger to a person stops there.
8. **Only sourced numbers.** Every number is in `app/messaging/helplines.py` with the official page it came from and the date it was checked. Numbers that could not be confirmed (BTP 1073, Sakala 1902, Fire 101) are not given out by the bot.
9. **Privacy notice before anything is saved.** The notice is shown in both languages and accepted with a button or a typed yes. Its version is now `telegram-privacy-v2`, so existing users see it once more. Telegram's first name is used only to greet the citizen. It is not saved as a field, but it appears inside the bot's greeting replies, which are kept with the conversation.

## Consequences

- Two columns were added in `0017`: `whatsapp_sessions.language_chosen` and `grievances.help_requested_at`.
- All wording is in `app/messaging/texts.py` as Kannada and English pairs, and a test checks that every key has both.
- Words are matched with small tables and patterns, not a language model, so unusual phrasings may get "Do you want to report this?" instead of the right action.
- Spoken Kannada on the real bot and a Kannada speaker's review of the wording are still open.
