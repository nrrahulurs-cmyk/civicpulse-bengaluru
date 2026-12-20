"""Check the Telegram bot, recover failed messages, or update its public profile.

    python3 backend/scripts/telegram_ops.py status
    python3 backend/scripts/telegram_ops.py retry-failed
    python3 backend/scripts/telegram_ops.py branding [--replace-photo]
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import get_settings  # noqa: E402
from app.db.base import create_session_factory  # noqa: E402
from app.messaging.outbox import retry_failed_replies  # noqa: E402
from app.telegram.branding import apply_branding  # noqa: E402
from app.telegram.client import TelegramError, call, new_client  # noqa: E402
from app.telegram.health import queue_health  # noqa: E402
from app.telegram.inbox import retry_failed_updates  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("status", "retry-failed", "branding"))
    parser.add_argument("--replace-photo", action="store_true")
    args = parser.parse_args(argv)
    settings = get_settings()
    if not settings.telegram_bot_token:
        print("Telegram is not set up. Run: python3 backend/scripts/telegram_setup.py")
        return 1
    if args.action == "retry-failed":
        print(f"Queued again: {retry_failed_updates(settings)} received, {retry_failed_replies(settings)} replies.")
        return 0
    try:
        with new_client(settings) as client:
            if args.action == "branding":
                changed = apply_branding(settings, client, replace_photo=args.replace_photo)
                print("Updated: " + ", ".join(changed) if changed else "The profile is already up to date.")
                return 0
            bot = call(client, settings, "getMe")
            webhook = call(client, settings, "getWebhookInfo")
    except TelegramError as exc:
        print(exc)
        return 1
    print(f"Bot: @{bot['username']} ({bot['first_name']})")
    print(f"Configured mode: {settings.telegram_mode}. Webhook at Telegram: {'set' if webhook.get('url') else 'none'}")
    print(f"Updates still at Telegram: {webhook.get('pending_update_count')}")
    with create_session_factory(settings.database_url)() as db:
        for name, value in queue_health(db).items():
            print(f"{name}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
