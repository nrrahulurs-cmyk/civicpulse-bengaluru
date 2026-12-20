"""Hide personal and financial numbers and neutralize prompt-injection attempts.

The complaint is read by staff, by the AI and by the audit log. None of them need a citizen's phone,
Aadhaar, PAN, UPI id, payment card or bank details to fix a pothole. Complaint numbers, coordinates,
pin codes, dates and helpline numbers are left alone.
"""

from __future__ import annotations

import re

_EMAIL = re.compile(r"\b[\w.+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})+\b")
# A UPI id has no dot after the @, which tells it apart from an email address.
_UPI = re.compile(r"\b[\w.-]{2,64}@[A-Za-z]{2,32}\b(?!\.)")
_AADHAAR = re.compile(r"(?<![\d-])[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}(?![\d-])")
_PAN = re.compile(r"\b[A-Z]{3}[PCHFATBLJG][A-Z]\d{4}[A-Z]\b")
_IFSC = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")
_BANK_ACCOUNT = re.compile(
    r"(?i)\b(?:a/c|acct|account(?:\s+no\.?|\s+number)?|bank\s+account)\s*(?:is|:|#|-)?\s*\d{9,18}\b"
)
# Candidate 13-19 digit payment card sequence (validated via Luhn before redacting).
_CARD_CANDIDATE = re.compile(r"(?<!\d)\d(?:[\s-]?\d){12,18}(?!\d)")
_MOBILE = re.compile(
    r"(?<![\w-])(?:\+?91[\s-]?|0)?(?:[6-9]\d{2}[\s-]?\d{3}[\s-]?\d{4}|[6-9]\d{4}[\s-]?\d{5})(?![\w-])"
)
_LANDLINE = re.compile(r"(?<![\w-])0[1-9]\d{1,3}[\s-]\d{6,8}(?![\w-])")

# Sensitive PII categories that warrant a citizen privacy reminder on Telegram.
SENSITIVE_PII_KINDS = frozenset({"aadhaar", "pan", "upi", "payment_card", "bank_account", "ifsc"})

_RULES = (
    ("email", _EMAIL, "[email hidden]"),
    ("upi", _UPI, "[UPI id hidden]"),
    ("ifsc", _IFSC, "[bank code hidden]"),
    ("bank_account", _BANK_ACCOUNT, "[bank account hidden]"),
    ("aadhaar", _AADHAAR, "[ID number hidden]"),
    ("pan", _PAN, "[ID number hidden]"),
    ("phone", _MOBILE, "[phone number hidden]"),
    ("phone", _LANDLINE, "[phone number hidden]"),
)

# Common prompt-injection override phrases and chat-template control delimiters.
_INJECTION_PATTERNS = (
    re.compile(r"(?i)\b(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+)?(?:previous|prior|above|system)\s+(?:instructions?|prompts?|rules?)\b"),
    re.compile(r"(?i)\b(?:you\s+are\s+now|act\s+as\s+(?:a|an)\s+(?:system|developer|admin|jailbroken)|new\s+system\s+prompt)\b"),
    re.compile(r"(?i)\b(?:reveal|dump|print|output|show)\s+(?:your\s+)?(?:system\s+prompt|secrets?|api[_\s]?keys?|tokens?|environment\s+variables?)\b"),
    re.compile(r"<\|(?:im_start|im_end|system|assistant|endoftext|eot_id|start_header_id|end_header_id)\|>", re.IGNORECASE),
    re.compile(r"</?(?:citizen_report|system|instruction|tool_call)>", re.IGNORECASE),
    re.compile(r"(?im)^\s*(?:system|assistant|developer)\s*:\s*"),
)


def _passes_luhn(digits: str) -> bool:
    """Return True if a 13-19 digit string passes the Luhn check (payment card)."""
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    total = 0
    parity = len(digits) % 2
    for idx, ch in enumerate(digits):
        val = int(ch)
        if idx % 2 == parity:
            val *= 2
            if val > 9:
                val -= 9
        total += val
    return total % 10 == 0


def _redact_payment_cards(text: str) -> tuple[str, bool]:
    found = False

    def _replace(match: re.Match[str]) -> str:
        nonlocal found
        raw = match.group(0)
        digits = re.sub(r"[\s-]", "", raw)
        if _passes_luhn(digits):
            found = True
            return "[payment card hidden]"
        return raw

    return _CARD_CANDIDATE.sub(_replace, text), found


def redact_text(text: str) -> tuple[str, list[str]]:
    """Return the text with personal/financial numbers replaced, and the kinds hidden."""
    if not text:
        return text, []
    found: list[str] = []
    # Check payment cards before Aadhaar/phone so 16-digit cards aren't partially matched.
    text, card_found = _redact_payment_cards(text)
    if card_found:
        found.append("payment_card")
    for kind, pattern, label in _RULES:
        text, count = pattern.subn(label, text)
        if count and kind not in found:
            found.append(kind)
    return text, found


def sanitize_for_llm(text: str) -> tuple[str, bool]:
    """Strip PII and neutralize prompt-injection directives before passing text to an LLM."""
    cleaned, _ = redact_text((text or "").strip())
    if not cleaned:
        return "", False
    # Strip non-printable ASCII control chars except newline/tab.
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", cleaned)
    detected = False
    for pattern in _INJECTION_PATTERNS:
        cleaned, count = pattern.subn(" [removed instruction] ", cleaned)
        if count:
            detected = True
    cleaned = " ".join(cleaned.split())
    return cleaned, detected
