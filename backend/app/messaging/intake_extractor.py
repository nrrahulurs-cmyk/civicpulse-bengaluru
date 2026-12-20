"""Bilingual (EN/KN) complaint understanding & structured slot extraction."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from ai.classification_agent import CATEGORY_NAMES, classify_grievance
from ai.priority_agent import calculate_priority
from app.ai.civic_ai import read_text
from app.core.config import Settings
from app.db.models import Organization, Ward
from app.messaging.intents import roman_category
from app.services.grievance_service import (
    category_display,
    resolve_organization,
    resolve_ward_by_text,
)

_KANNADA_CHAR_RE = re.compile(r"[\u0C80-\u0CFF]")

_BILINGUAL_CATEGORY_CUES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "street_lights",
        (
            "streetlight",
            "street light",
            "lamp post",
            "dark street",
            "ಬೀದಿ ದೀಪ",
            "ಬೀದಿದೀಪ",
            "ದೀಪ",
            "ಲೈಟ್",
        ),
    ),
        (
            "water",
            (
                "drinking water",
                "water pipe",
                "pipe burst",
                "no water",
                "water supply",
                "water leak",
                "ನೀರು",
                "ಕುಡಿಯುವ ನೀರು",
                "ನೀರಿನ ಪೈಪ್",
                "ಪೈಪ್",
                "ಕೊಳವೆ",
                "ಸೋರಿಕೆ",
                "ಒಡೆದಿದೆ",
            ),
        ),
        (
            "sanitation_drainage",
            (
                "public toilet",
            "ಸಾರ್ವಜನಿಕ ಶೌಚಾಲಯ",
            "sewage",
                "drainage",
                "stormwater",
                "storm water",
                "manhole",
                "ugd",
                "blocked drain",
                "ಚರಂಡಿ",
                "ಮೋರಿ",
                "ಒಳಚರಂಡಿ",
                "ಮ್ಯಾನ್‌ಹೋಲ್",
                "ಮ್ಯಾನ್ ಹೋಲ್",
                "ಕೊಳಚೆ",
            ),
        ),
        (
            "roads",
            (
                "pothole",
                "potholes",
                "broken road",
                "road damage",
            "damaged road",
                "footpath",
                "sinkhole",
                "ರಸ್ತೆ",
                "ರಸ್ತೆಯಲ್ಲಿ ಗುಂಡಿ",
                "ಗುಂಡಿ",
                "ಹೊಂಡ",
                "ಫುಟ್‌ಪಾತ್",
            ),
        ),
        (
            "waste_management",
            (
                "garbage",
                "trash",
                "solid waste",
                "rubbish",
                "dumping",
                "ಕಸ",
                "ತ್ಯಾಜ್ಯ",
                "ಕಸದ ರಾಶಿ",
                "ಕಸದ ತೊಟ್ಟಿ",
                "ಕಸದ ಗಾಡಿ",
            ),
        ),
    (
        "electricity",
        (
            "power cut",
            "power outage",
            "transformer",
            "live wire",
            "electric pole",
            "voltage",
            "ವಿದ್ಯುತ್",
            "ಕರೆಂಟ್",
            "ಟ್ರಾನ್ಸ್‌ಫಾರ್ಮರ್",
            "ತಂತಿ",
            "ಕಂಬ",
        ),
    ),
    (
        "public_safety",
        (
            "public infrastructure",
            "broken railing",
            "ಸಾರ್ವಜನಿಕ ಮೂಲಸೌಕರ್ಯ",
            "traffic signal",
            "footpath railing",
            "signal fault",
            "fallen tree",
            "unsafe",
            "fire hazard",
            "ಸುರಕ್ಷತೆ",
            "ಸಿಗ್ನಲ್",
            "ಅಪಾಯ",
            "ಬೆಂಕಿ",
        ),
    ),
    (
        "public_health",
        (
            "playground",
            "public park",
            "ಉದ್ಯಾನವನ",
            "ಆಟದ ಮೈದಾನ",
            "mosquito",
            "dengue",
            "stray dog",
            "stagnant water",
            "health",
            "ಆರೋಗ್ಯ",
            "ಸೊಳ್ಳೆ",
            "ಡೆಂಗ್ಯೂ",
        ),
    ),
)

_KANNADA_CRITICAL_TERMS = (
    "ಜೀವಂತ ತಂತಿ",
    "ವಿದ್ಯುತ್ ಶಾಕ್",
    "ಬೆಂಕಿ",
    "ತೆರೆದ ಮ್ಯಾನ್‌ಹೋಲ್",
    "ರಸ್ತೆ ಕುಸಿತ",
)

_EN_LOC_PREP_RE = re.compile(
    r"\b(?:near|at|in|on|opposite|opp\.?|beside|behind|along)\s+"
    r"([A-Za-z0-9][A-Za-z0-9\s,.'/-]{2,60}?)"
    r"(?=$|[.;!?]|\s+(?:for|since|is|are|has|have|causing|breaking|blocking|flooding|creating|leaking|broken|not\s+working|overflowing|urgent))",
    re.IGNORECASE,
)

_EN_LOC_NOUN_RE = re.compile(
    r"\b([A-Za-z0-9][A-Za-z0-9\s'-]{1,40}\s+"
    r"(?:road|rd|street|st|cross|main|layout|nagar|halli|palya|block|phase|stage|circle|junction|metro|market))\b",
    re.IGNORECASE,
)

_KN_LOC_RE = re.compile(
    r"([\u0C80-\u0CFF0-9A-Za-z-]{2,30}(?:\s+[\u0C80-\u0CFF0-9A-Za-z-]{2,25})?)\s*"
    r"(?:ಬಡಾವಣೆ|ನಗರ|ರಸ್ತೆ|ಕ್ರಾಸ್|ಹತ್ತಿರ|ಬಳಿ|ಪ್ರದೇಶ)"
)

_KNOWN_BENGALURU_LOCALITIES: tuple[str, ...] = (
    "indiranagar",
    "koramangala",
    "jayanagar",
    "rajajinagar",
    "whitefield",
    "yelahanka",
    "malleshwaram",
    "malleswaram",
    "banashankari",
    "btm layout",
    "hsr layout",
    "hebbal",
    "marathahalli",
    "bellandur",
    "electronic city",
    "vidhana soudha",
    "mg road",
    "majestic",
    "basavanagudi",
    "ashokanagar",
    "vijayanagar",
    "sadashivanagar",
    "shivajinagar",
    "peenya",
    "ulsoor",
    "domlur",
    "frazer town",
    "kr puram",
    "kengeri",
    "jp nagar",
    "rt nagar",
    "rr nagar",
)


def classify_bilingual_complaint(
    text: str,
    *,
    title_hint: str = "",
    settings: Settings | None = None,
    hosted: bool = False,
) -> dict[str, Any]:
    """Classify English and Kannada text using the existing rules and advisory readers."""
    clean = (text or "").strip()
    lowered = clean.lower()

    clf = classify_grievance(clean)
    cat_code = str(clf.get("predicted_category") or "other")
    confidence = clf.get("confidence")
    attribution = "sklearn-tfidf+bilingual-rules"

    llm_data = read_text(clean, settings, hosted=hosted) if settings is not None else None
    if llm_data and llm_data.category:
        llm_cat = llm_data.category
        if cat_code == "other" or confidence is None or float(confidence) < 0.60:
            cat_code = llm_cat
            attribution = llm_data.engine
            confidence = None  # A generative recommendation has no calibrated probability.

    rule_matched_code: str | None = None
    for code, cues in _BILINGUAL_CATEGORY_CUES:
        if any(cue in lowered for cue in cues):
            rule_matched_code = code
            break

    explicit_asset = None
    for code, phrases in (
        ("public_safety", ("footpath railing", "public infrastructure")),
        ("public_health", ("public park", "playground", "ಉದ್ಯಾನವನ", "ಆಟದ ಮೈದಾನ")),
    ):
        if any(phrase in lowered for phrase in phrases):
            explicit_asset = rule_matched_code = code
            break

    has_kn = bool(_KANNADA_CHAR_RE.search(clean))
    if roman := roman_category(clean):
        cat_code = roman
        confidence = None
        attribution = "roman-kannada-rules"
    if not roman and rule_matched_code and (
        has_kn
        or cat_code == "other"
        or confidence is None
        or float(confidence) < 0.45
        or explicit_asset is not None
    ):
        cat_code = rule_matched_code

    category_label = CATEGORY_NAMES.get(cat_code, category_display(cat_code))
    aligned_reading = llm_data if llm_data and llm_data.category == cat_code and cat_code != "other" else None
    if llm_data and not aligned_reading and attribution == llm_data.engine:
        attribution = "sklearn-tfidf+bilingual-rules"
    title_hint_from_model = aligned_reading.title if aligned_reading else ""
    if title_hint_from_model.casefold() not in " ".join(clean.split()).casefold():
        title_hint_from_model = ""
    prio = calculate_priority(title_hint or clean[:110], clean, category_label)
    priority = str(prio["priority"])
    priority_reason = str(prio["reason"])
    if any(term in clean for term in _KANNADA_CRITICAL_TERMS) and priority != "Critical":
        priority = "Critical"
        priority_reason = "Matched emergency Kannada safety phrase."

    return {
        "category_code": cat_code,
        "category_name": category_label,
        "confidence": confidence,
        "priority": priority,
        "priority_reason": priority_reason,
        "llm_location_hint": llm_data.location_phrase if llm_data else None,
        "llm_title_hint": title_hint_from_model or None,
        "model_attribution": attribution,
        "hazards": aligned_reading.hazards if aligned_reading else (),
        "language": llm_data.language if llm_data else ("kn" if has_kn else "en"),
    }


_NOT_A_NAME = {
    "a", "an", "the", "on", "in", "at", "of", "to", "is", "are", "was", "has", "have", "had", "and",
    "or", "my", "our", "this", "that", "near", "from", "with", "fallen", "fell", "there", "here",
    "it", "its", "no", "not", "very", "big", "small", "main",
}


def _street_name(candidate: str) -> str:
    """Keep only the name in front of a street word: "fallen on the road" has none, "MG Road" has one."""
    words = candidate.split()
    for index in range(len(words) - 2, -1, -1):
        if words[index].lower().strip(",.'") in _NOT_A_NAME:
            words = words[index + 1 :]
            break
    return " ".join(words) if len(words) >= 2 else ""


def extract_location_from_text(
    db: Session,
    text: str,
    *,
    allow_unmatched_short_reply: bool = False,
) -> tuple[str | None, Ward | None]:
    """Extract street/locality/landmark phrase and match verified Bengaluru Ward when present."""
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return None, None

    matched_ward = resolve_ward_by_text(db, location_text=clean)

    _vague_locations = {
        "the road",
        "my street",
        "our street",
        "the area",
        "our area",
        "this road",
        "my house",
        "our house",
        "my home",
        "this place",
        "school gate",
        "the gate",
        "market",
        "the market",
        "here",
        "there",
        "ದೊಡ್ಡ ರಸ್ತೆ",
        "ಸಣ್ಣ ರಸ್ತೆ",
        "ನಮ್ಮ ಬೀದಿ",
        "ಇಲ್ಲಿ",
    }

    for pattern in (_EN_LOC_PREP_RE, _EN_LOC_NOUN_RE, _KN_LOC_RE):
        m = pattern.search(clean)
        if m:
            candidate = m.group(0 if pattern is _KN_LOC_RE else 1).strip(" ,.;:-")
            if pattern is _EN_LOC_NOUN_RE:
                candidate = _street_name(candidate)
            cand_lower = candidate.lower()
            is_vague = any(
                cand_lower == v or cand_lower.startswith(f"{v} ")
                for v in _vague_locations
            )
            if len(candidate) >= 3 and not is_vague:
                if matched_ward is None:
                    matched_ward = resolve_ward_by_text(db, location_text=candidate)
                return candidate, matched_ward

    lowered = clean.lower()
    for loc_kw in _KNOWN_BENGALURU_LOCALITIES:
        if re.search(rf"\b{re.escape(loc_kw)}\b", lowered):
            idx = lowered.find(loc_kw)
            frag = clean[idx : idx + len(loc_kw)].strip()
            if matched_ward is None:
                matched_ward = resolve_ward_by_text(db, location_text=frag)
            return frag, matched_ward

    if matched_ward is not None:
        return f"Ward {matched_ward.ward_number}: {matched_ward.name_en}", matched_ward

    # If the resident is explicitly answering the "Where is the issue?" prompt concisely
    if (
        allow_unmatched_short_reply
        and len(clean) <= 120
        and not any(cue in lowered for _cat, cues in _BILINGUAL_CATEGORY_CUES for cue in cues)
    ):
        return clean, None

    return None, None


def extract_title_and_description(
    text: str,
    *,
    category_label: str,
) -> tuple[str, str]:
    """Generate clean concise title (<=110 chars) and normalized full description."""
    cleaned = re.sub(
        r"^(?:hi|hello|dear\s+sir|sir|madam|please\s+help|ನಮಸ್ಕಾರ|ದಯವಿಟ್ಟು)[,\s:!-]*",
        "",
        (text or "").strip(),
        flags=re.IGNORECASE,
    ).strip()
    description = cleaned or (text or "").strip()
    if not description:
        return f"{category_label} Complaint", ""

    first_sentence = re.split(r"[.!?\n]+", description, maxsplit=1)[0].strip() or description
    if len(first_sentence) <= 105:
        return first_sentence, description
    clipped = first_sentence[:102].rsplit(" ", 1)[0].strip() or first_sentence[:102]
    return f"{clipped}...", description


def resolve_preview_agency(
    db: Session,
    *,
    category_code: str,
    ward: Ward | None,
) -> Organization:
    return resolve_organization(
        db,
        category_code,
        ward_org_id=ward.org_id if ward is not None else None,
    )
