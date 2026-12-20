"""The bot's public profile. Telegram limits how often it may change, so only differences are sent."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from app.core.config import Settings
from app.telegram.client import call

NAME = "CivicHelp"
PHOTO = Path(__file__).parent / "assets" / "civichelp.jpg"
# The empty language is the default for everyone else.
SHORT_DESCRIPTION = {
    "": "Report Bengaluru civic problems and track them. Free. Independent project, not a government service.",
    "kn": "ಬೆಂಗಳೂರಿನ ನಾಗರಿಕ ಸಮಸ್ಯೆಗಳನ್ನು ತಿಳಿಸಿ, ಸ್ಥಿತಿ ನೋಡಿ. ಉಚಿತ. ಸ್ವತಂತ್ರ ಯೋಜನೆ, ಸರ್ಕಾರಿ ಸೇವೆಯಲ್ಲ.",
}
DESCRIPTION = {
    "": (
        "Report potholes, garbage, street lights, water and drainage problems in Bengaluru.\n\n"
        "Send a message, photo, voice note or video with the location. You get a tracking number and "
        "can follow the progress here, in English or Kannada.\n\n"
        "CivicHelp is free. It is an independent project, not a government service. "
        "In an emergency, call 112."
    ),
    "kn": (
        "ಬೆಂಗಳೂರಿನ ರಸ್ತೆ ಗುಂಡಿ, ಕಸ, ಬೀದಿ ದೀಪ, ನೀರು ಮತ್ತು ಚರಂಡಿ ಸಮಸ್ಯೆಗಳನ್ನು ತಿಳಿಸಿ.\n\n"
        "ಸಂದೇಶ, ಚಿತ್ರ, ಧ್ವನಿ ಅಥವಾ ವೀಡಿಯೊ ಜೊತೆಗೆ ಸ್ಥಳವನ್ನು ಕಳುಹಿಸಿ. ನಿಮಗೆ ಟ್ರ್ಯಾಕಿಂಗ್ ಸಂಖ್ಯೆ ಸಿಗುತ್ತದೆ. "
        "ಪ್ರಗತಿಯನ್ನು ಇಲ್ಲಿಯೇ ಕನ್ನಡ ಅಥವಾ ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ ನೋಡಬಹುದು.\n\n"
        "CivicHelp ಉಚಿತ. ಇದು ಸ್ವತಂತ್ರ ಯೋಜನೆ, ಸರ್ಕಾರಿ ಸೇವೆಯಲ್ಲ. ತುರ್ತು ಸಂದರ್ಭದಲ್ಲಿ 112 ಗೆ ಕರೆ ಮಾಡಿ."
    ),
}
COMMANDS = {
    "": (
        ("start", "Start CivicHelp"), ("report", "Report a civic issue"), ("status", "Track a complaint"),
        ("myreports", "View personal complaints"), ("services", "Find civic services"),
        ("language", "Change language"), ("help", "Get assistance"), ("cancel", "Cancel current operation"),
        ("privacy", "Privacy information"),
    ),
    "kn": (
        ("start", "CivicHelp ಆರಂಭಿಸಿ"), ("report", "ನಾಗರಿಕ ಸಮಸ್ಯೆ ತಿಳಿಸಿ"), ("status", "ದೂರಿನ ಸ್ಥಿತಿ ನೋಡಿ"),
        ("myreports", "ನನ್ನ ದೂರುಗಳು"), ("services", "ನಾಗರಿಕ ಸೇವೆಗಳು"), ("language", "ಭಾಷೆ ಬದಲಿಸಿ"),
        ("help", "ಸಹಾಯ ಪಡೆಯಿರಿ"), ("cancel", "ಈಗಿನ ಕೆಲಸ ರದ್ದುಮಾಡಿ"), ("privacy", "ಗೌಪ್ಯತೆ ಮಾಹಿತಿ"),
    ),
}


def apply_branding(settings: Settings, client: httpx.Client, *, replace_photo: bool = False) -> list[str]:
    """Bring the existing bot's profile up to date, and return what changed."""
    changed: list[str] = []

    def update(what: str, field: str, value: Any, lang: str = "") -> None:
        scope = {"language_code": lang} if lang else {}
        current = call(client, settings, f"getMy{what}", scope)
        if (current if field == "commands" else (current or {}).get(field)) != value:
            call(client, settings, f"setMy{what}", {field: value, **scope})
            changed.append(f"{what} ({lang or 'default'})")

    update("Name", "name", NAME)
    for lang in ("", "kn"):
        update("ShortDescription", "short_description", SHORT_DESCRIPTION[lang], lang)
        update("Description", "description", DESCRIPTION[lang], lang)
        update("Commands", "commands", [{"command": c, "description": t} for c, t in COMMANDS[lang]], lang)
    photos = call(client, settings, "getUserProfilePhotos", {"user_id": settings.telegram_bot_id, "limit": 1})
    if replace_photo or not (photos or {}).get("total_count"):
        call(
            client, settings, "setMyProfilePhoto",
            {"photo": {"type": "static", "photo": "attach://picture"}},
            files={"picture": (PHOTO.name, PHOTO.read_bytes(), "image/jpeg")},
        )
        changed.append("Profile photo")
    return changed
