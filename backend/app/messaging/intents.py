"""What a citizen's own words ask for. Rules only, so the bot works offline and costs nothing."""

from __future__ import annotations

import re

from app.messaging.texts import TEXTS

_KANNADA = re.compile(r"[ಀ-೿]")
# Kannada typed in English letters. These words are not English words or Bengaluru place names.
_ROMAN_KANNADA = re.compile(
    r"\b(?:ide|idhe|illa|ilda|agide|aagide|aagilla|agilla|namma|nimma|nanna|beku|beda|madi|maadi|rasthe|raste|"
    r"gundi|neeru|niru|kasa|beedi|bidi|deepa|charandi|hatra|hathira|hattira|yaake|yake|yelli|elli|alli|ennu|enu|"
    r"dayavittu|sahaya|bandilla|barthilla|bartilla|urithilla|uriyuttilla|tumba|thumba|maadbeku|sari|dooru|"
    r"samasye|yavaga|yaavaga|namaskara|odedide|kelasa)\b",
    re.IGNORECASE,
)
_ENGLISH = re.compile(
    r"\b(?:the|is|are|was|has|have|not|there|near|my|our|and|of|in|on|for|since|please|no|this|it|with|from|to|a)\b",
    re.IGNORECASE,
)
_ROMAN_CATEGORIES = (
    ("street_lights", r"beedi (?:deepa|light)|bidi deepa|light (?:illa|urithilla|uriyuttilla|barthilla)"),
    ("electricity", r"current|karentu|vidyut"),
    ("sanitation_drainage", r"charandi|mori"),
    ("waste_management", r"kasa"),
    ("roads", r"raste|rasthe|gundi"),
    ("water", r"neeru|niru"),
)

_EXACT: dict[str, tuple[str, ...]] = {
    "use_written_location": ("use this location", "ಈ ಸ್ಥಳವನ್ನು ಬಳಸಿ"),
    "location_unknown": ("i can't share a location", "ಸ್ಥಳ ಕಳುಹಿಸಲು ಆಗುತ್ತಿಲ್ಲ"),
    "cancel": ("cancel", "abort", "quit", "never mind", "nevermind", "/cancel", "ರದ್ದು", "ಬೇಡ", "beda", "cancel madi"),
    "back": ("back", "go back", "previous", "ಹಿಂದಕ್ಕೆ", "hinde"),
    "restart": ("restart", "start again", "start over", "ಮರುಪ್ರಾರಂಭಿಸಿ", "ಹೊಸದಾಗಿ"),
    "home": ("start", "menu", "main menu", "home", "hi", "hello", "hey", "good morning", "good afternoon",
             "good evening", "namaste", "namaskara", "namaskar", "ನಮಸ್ಕಾರ", "ನಮಸ್ತೆ", "ಮೆನು", "ಮುಖ್ಯ ಮೆನು", "ಹಲೋ"),
    "help": ("help me", "what can you do", "who are you", "how does this work", "sahaya", "ನೀವು ಯಾರು",
             "ಏನು ಮಾಡಬಹುದು", "ಸಹಾಯ ಮಾಡಿ"),
    "report": ("report", "complaint", "new complaint", "report an issue", "report issue", "i want to report",
               "i want to complain", "i have a complaint", "ದೂರು", "ದೂರು ನೀಡಬೇಕು", "ದೂರು ದಾಖಲಿಸಿ", "dooru"),
    "status": ("status", "track", "ಸ್ಥಿತಿ"),
    "thanks": ("thanks", "thank you", "thank you so much", "thanks a lot", "ok thanks", "ok thank you",
               "ಧನ್ಯವಾದ", "ಧನ್ಯವಾದಗಳು", "ಥ್ಯಾಂಕ್ಸ್", "dhanyavada", "dhanyavadagalu"),
    "updates_on": ("start updates", "resume updates", "ನವೀಕರಣ ಆರಂಭಿಸಿ"),
    "updates_off": ("stop", "stop updates", "ನವೀಕರಣ ಬೇಡ", "ನಿಲ್ಲಿಸಿ"),
    "prefs": ("notifications", "notification settings", "notification preferences", "/notifications", "/prefs", "prefs", "ಸೂಚನೆ ಸೆಟ್ಟಿಂಗ್"),
    "escalate": ("escalate", "/escalate", "request escalation", "ಮೇಲಧಿಕಾರಿಗೆ", "ಮೇಲಧಿಕಾರಿಗೆ ಕಳುಹಿಸಿ"),
    "appeal": ("appeal", "/appeal", "submit appeal", "ಮೇಲ್ಮನವಿ", "ಮೇಲ್ಮನವಿ ಸಲ್ಲಿಸಿ"),
    "rate": ("rate", "/rate", "rating", "feedback", "ರೇಟಿಂಗ್", "ಅಭಿಪ್ರಾಯ"),
    "language": ("language", "change language", "ಭಾಷೆ", "ಭಾಷೆ ಬದಲಿಸಿ"),
    "privacy": ("privacy policy", "ಗೌಪ್ಯತೆ"),
    "lang_kn": ("kannada", "ಕನ್ನಡ", "in kannada", "speak in kannada", "kannada please", "kannadadalli", "ಕನ್ನಡದಲ್ಲಿ"),
    "lang_en": ("english", "ಇಂಗ್ಲಿಷ್", "in english", "speak in english", "english please"),
    "yes": ("yes", "y", "yeah", "yep", "ok", "okay", "confirm", "submit", "correct", "ಸರಿ", "ಹೌದು", "ಸಲ್ಲಿಸಿ",
            "ಸರಿ ಇದೆ", "haudu", "houdu", "howdu", "sari"),
    "no": ("no", "nope", "ಇಲ್ಲ", "illa"),
}
# The words on the keyboard mean the same as the matching command.
_KEYS = {
    "key_report": "report", "key_my": "my_reports", "key_services": "services", "key_help": "help",
    "key_back": "back", "key_cancel": "cancel", "b_privacy": "privacy", "b_human": "human",
}
_WORDS = {word.casefold(): intent for intent, words in _EXACT.items() for word in words}
_WORDS |= {label.casefold(): intent for key, intent in _KEYS.items() for label in TEXTS[key]}

_PHRASES = (
    ("proof", re.compile(r"\b(?:proof|resolution evidence|repair photo)\b|ಪುರಾವೆ", re.IGNORECASE)),
    ("human", re.compile(
        r"\b(?:talk|speak|chat|connect)\b.{0,25}\b(?:human|person|officer|official|staff|someone|agent)\b"
        r"|\b(?:real|live) (?:person|human|agent)\b|\bcustomer care\b|\bhuman (?:help|support|assistance)\b"
        r"|(?:ಅಧಿಕಾರಿ|ಸಿಬ್ಬಂದಿ|ಮನುಷ್ಯ|ಯಾರೊಂದಿಗಾದರೂ).{0,20}(?:ಮಾತನಾಡ|ಮಾತಾಡ)|adhikari.{0,15}mat", re.IGNORECASE)),
    ("my_reports", re.compile(r"\b(?:show|list|see|view)\b.{0,12}\bmy (?:complaints|reports)\b|^ನನ್ನ ದೂರುಗಳ", re.IGNORECASE)),
    ("status", re.compile(
        r"\btrack(?:ing)?\b.{0,12}\b(?:complaint|grievance|ticket|case|report)\b|\bany update\b"
        r"|\bmy (?:complaints?|grievances?|tickets?|reports?)\b.{0,20}\b(?:status|update|resolved|progress)\b"
        r"|\b(?:status|update|check|progress) (?:of|on) (?:my|the) (?:complaint|grievance|ticket|case|report)"
        r"|\b(?:complaint|ticket|report) status\b"
        r"|\b(?:what happened to|where is|has|is) my (?:complaint|grievance|ticket|report)\b"
        r"|ದೂರಿನ ಸ್ಥಿತಿ|ದೂರುಗಳ ಸ್ಥಿತಿ|ದೂರು ಸ್ಥಿತಿ|ದೂರು ಏನಾಯಿತು|ಸ್ಥಿತಿ ಏನು|ಸ್ಥಿತಿ ತಿಳಿಸಿ|dooru (?:enu|en) (?:aytu|ayitu|aithu)",
        re.IGNORECASE)),
    ("services", re.compile(
        r"\b(?:helplines?|emergency numbers?|(?:phone|contact|customer care|bescom|bwssb|bbmp|gba) numbers?)\b"
        r"|\bwhom? (?:do i|should i|to) (?:call|contact)\b|ಸಹಾಯವಾಣಿ|ಫೋನ್ ಸಂಖ್ಯೆ|ದೂರವಾಣಿ ಸಂಖ್ಯೆ", re.IGNORECASE)),
    ("lang_kn", re.compile(r"\b(?:speak|talk|reply|write|change|switch)\b.{0,20}\bkannada\b|ಕನ್ನಡದಲ್ಲಿ (?:ಮಾತ|ಹೇಳ|ಬರೆ)", re.IGNORECASE)),
    ("lang_en", re.compile(r"\b(?:speak|talk|reply|write|change|switch)\b.{0,20}\benglish\b|ಇಂಗ್ಲಿಷ್‌?ನಲ್ಲಿ (?:ಮಾತ|ಹೇಳ|ಬರೆ)", re.IGNORECASE)),
    ("prefs", re.compile(r"\b(?:notification|alert)\s+(?:settings?|preferences?|options?)\b|ಸೂಚನೆ.{0,12}(?:ಸೆಟ್ಟಿಂಗ್|ಬದಲ)", re.IGNORECASE)),
    ("escalate", re.compile(r"\bescalat\w*\b.{0,25}\b(?:complaint|grievance|ticket|case|issue|it)\b|\b(?:complaint|grievance|case)\b.{0,25}\b(?:escalat\w*|taking too long|delayed|no action)\b|ಮೇಲಧಿಕಾರಿಗೆ.{0,15}(?:ಕಳುಹಿಸ|ತಿಳಿಸ)", re.IGNORECASE)),
    ("appeal", re.compile(r"\b(?:submit|file|raise|open)\b.{0,15}\bappeal\b|\bchallenge\b.{0,15}\breject\w*\b|ಮೇಲ್ಮನವಿ", re.IGNORECASE)),
    ("rate", re.compile(r"\b(?:rate|rating|review|feedback)\b.{0,20}\b(?:resolution|complaint|service|work|experience)\b|ರೇಟಿಂಗ್", re.IGNORECASE)),
)
_PROBLEM = re.compile(
    r"\b(?:broken|not working|stopped working|leak\w*|overflow\w*|damag\w*|dirty|smell\w*|stink\w*|block\w*|"
    r"clog\w*|missing|flood\w*|water ?logg\w*|dangerous|collapsed?|crack\w*|no (?:water|power|electricity|light)|"
    r"not (?:been )?(?:cleared|collected|cleaned|repaired|fixed)|pot ?holes?|garbage|sewage|drain\w*|"
    r"street ?lights?|power cut|stray dogs?|mosquito\w*|encroach\w*|fallen tree|open manhole|footpath|"
    r"gundi|rasthe|raste|kasa|charandi|neeru|current (?:illa|hogide))\b"
    r"|ಸಮಸ್ಯೆ|ಒಡೆ|ಹಾಳಾ|ಸೋರ|ತುಂಬಿ|ಗುಂಡಿ|ಹೊಂಡ|ಕಸ|ತ್ಯಾಜ್ಯ|ಚರಂಡಿ|ಮೋರಿ|ಉರಿಯುತ್ತಿಲ್ಲ|ಬರುತ್ತಿಲ್ಲ|ಕೆಟ್ಟಿ|ಕುಸಿ|ವಾಸನೆ|"
    r"ಕರೆಂಟ್|ವಿದ್ಯುತ್|ಬೀದಿ ?ದೀಪ|ಸೊಳ್ಳೆ|ಬೀದಿ ನಾಯಿ|ನೀರು",
    re.IGNORECASE,
)
_POWER_DANGER = re.compile(
    r"\b(?:live|exposed|snapped|hanging|fallen|loose) (?:electric\w* )?wires?\b|\belectrocut\w*|\belectric shock\b"
    r"|\bwires? (?:is |are |has |have )?(?:fallen|snapped|sparking)\b|\bsparking\b"
    r"|ಜೀವಂತ ತಂತಿ|ತಂತಿ (?:ಬಿದ್ದ|ತುಂಡ)|ವಿದ್ಯುತ್ (?:ಶಾಕ್|ಆಘಾತ)|ಕರೆಂಟ್ ಶಾಕ್",
    re.IGNORECASE,
)
_HAZARD = re.compile(
    r"\bgas leak\w*|\b(?:building|wall|bridge|road) (?:has |is )?(?:collaps\w+)|\b(?:is|on|caught|big|huge) fire\b"
    r"|\bfire (?:in|at|near|has|broke)\b|\bburning (?:building|house|vehicle|garbage)\b"
    r"|ಬೆಂಕಿ|ಗ್ಯಾಸ್ ಸೋರಿಕೆ|ಅನಿಲ ಸೋರಿಕೆ|ಕಟ್ಟಡ ಕುಸಿ|ರಸ್ತೆ ಕುಸಿ|\bbenki\b",
    re.IGNORECASE,
)
_PERSON_DANGER = re.compile(
    r"\b(?:unconscious|bleeding|drowning|trapped|heart attack|not breathing|is dying|suicide|kidnap\w*|stabbed)\b"
    r"|\b(?:badly|seriously|someone|somebody|person|people|man|woman|child|boy|girl)\b.{0,20}\b(?:injured|hurt|attacked)\b"
    r"|\b(?:call|send|need) (?:an |the )?(?:ambulance|police)\b|\bsave me\b|^(?:emergency|sos)\W*$"
    r"|ಪ್ರಜ್ಞೆ ತಪ್ಪ|ರಕ್ತಸ್ರಾವ|ಮುಳುಗು|ಗಾಯವಾಗಿ|ಗಾಯಗೊಂಡ|ಹೃದಯಾಘಾತ|ಆಂಬ್ಯುಲೆನ್ಸ್|^ತುರ್ತು\W*$|ಕಾಪಾಡಿ|ಅಪಘಾತವಾಗಿ",
    re.IGNORECASE,
)


def detect_language(text: str) -> str | None:
    """Return None when a message is too short to tell, such as a place name or a number."""
    if len(_KANNADA.findall(text)) >= 2:
        return "kn"
    roman, english = len(_ROMAN_KANNADA.findall(text)), len(_ENGLISH.findall(text))
    if roman >= 2 and roman > english:
        return "kn"
    return "en" if english >= 2 and len(text.split()) >= 3 else None


def exact_intent(text: str) -> str | None:
    """A word or keyboard label that means one thing at any point of the conversation."""
    return _WORDS.get(re.sub(r"\s+", " ", text).strip(" .!?,।").casefold())


def phrase_intent(text: str) -> str | None:
    if len(text.split()) > 12:
        return None  # A long message is a description, even if it mentions a status or a number.
    return next((intent for intent, pattern in _PHRASES if pattern.search(text)), None)


def describes_problem(text: str) -> bool:
    return bool(_PROBLEM.search(text) or danger(text) in ("power", "hazard"))


def danger(text: str) -> str | None:
    """'power' and 'hazard' can also become a complaint. 'person' only needs the emergency services."""
    if _POWER_DANGER.search(text):
        return "power"
    if _HAZARD.search(text):
        return "hazard"
    return "person" if _PERSON_DANGER.search(text) else None


def roman_category(text: str) -> str | None:
    """The type of problem in Kannada written with English letters, which the classifier has not learned."""
    if len(_ROMAN_KANNADA.findall(text)) < 2:
        return None
    return next((c for c, p in _ROMAN_CATEGORIES if re.search(rf"\b(?:{p})\b", text, re.IGNORECASE)), None)
