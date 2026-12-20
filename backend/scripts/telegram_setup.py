"""Check a @BotFather token and save it to the git-ignored .env file, without displaying it.

    python3 backend/scripts/telegram_setup.py
"""

import getpass
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import REPO_ROOT, get_settings  # noqa: E402
from app.telegram.client import TelegramError, call, new_client  # noqa: E402


def save_token(env_file: Path, token: str) -> None:
    lines = env_file.read_text().splitlines() if env_file.exists() else []
    lines = [line for line in lines if not line.startswith("TELEGRAM_BOT_TOKEN=")]
    temporary = env_file.with_name(".env.telegram-setup")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as output:
        output.write("\n".join([*lines, f"TELEGRAM_BOT_TOKEN={token}"]) + "\n")
    temporary.replace(env_file)


def read_token() -> str:
    """Accept a hidden paste, or Return alone to use what the operator just copied (macOS)."""
    typed = getpass.getpass("Copy the token in @BotFather, then press Return here: ").strip()
    if not typed and sys.platform == "darwin":
        typed = subprocess.run(["/usr/bin/pbpaste"], capture_output=True, text=True, check=False).stdout
    # People often copy the whole @BotFather message.
    found = re.search(r"[0-9]{5,16}:[A-Za-z0-9_-]{30,64}", typed)
    return found.group() if found else ""


def try_token(token: str) -> str | None:
    """Return the bot username after saving the token, or None after explaining the problem."""
    if not token:
        print("No bot token was copied. Click the long code in @BotFather's last message, then try again.")
        return None
    settings = get_settings().model_copy(update={"telegram_bot_token": token})
    try:
        with new_client(settings) as client:
            username = str(call(client, settings, "getMe")["username"])
    except TelegramError as exc:
        print("Telegram rejected this token. Copy it again." if exc.kind == "credential"
              else "Could not reach Telegram. Check the internet connection and try again.")
        return None
    save_token(REPO_ROOT / ".env", token)
    return username


def main() -> int:
    while True:
        try:
            username = try_token(read_token())
        except (KeyboardInterrupt, EOFError):
            print("\nStopped. Nothing was saved.")
            return 1
        if username:
            print(f"Saved. Your bot is @{username}: https://t.me/{username}")
            print("Add its name, description and picture: python3 backend/scripts/telegram_ops.py branding")
            print("Start the app with: python3 run.py")
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
