"""Public phone numbers the bot may give out, each with the official page that states it.

Add a number only after reading it on an official page, and update the date.
"""

from __future__ import annotations

from dataclasses import dataclass

CHECKED_ON = "14-12-2026"


@dataclass(frozen=True)
class Helpline:
    number: str
    kn: str
    en: str
    source: str


EMERGENCY = (
    Helpline("112", "ಪೊಲೀಸ್, ಅಗ್ನಿಶಾಮಕ ಮತ್ತು ಎಲ್ಲಾ ತುರ್ತು ಸಹಾಯ", "Police, fire and any emergency",
             "https://ksp.karnataka.gov.in"),
    Helpline("108", "ಆಂಬ್ಯುಲೆನ್ಸ್", "Ambulance", "https://bangalorerural.nic.in/en/helpline/"),
    Helpline("1091", "ಮಹಿಳಾ ಸಹಾಯವಾಣಿ", "Women's helpline", "https://bangalorerural.nic.in/en/helpline/"),
    Helpline("1098", "ಮಕ್ಕಳ ಸಹಾಯವಾಣಿ", "Child helpline", "https://bangalorerural.nic.in/en/helpline/"),
)
# Keyed by the agency's code in the organizations table.
CIVIC = {
    "GBA": Helpline("1533", "ರಸ್ತೆ, ಕಸ, ಬೀದಿ ದೀಪ (GBA)", "Roads, garbage, street lights (GBA)",
                    "https://x.com/GBA_office/status/2102004396527902957"),
    "BWSSB": Helpline("1916", "ನೀರು, ಒಳಚರಂಡಿ (BWSSB)", "Water and sewage (BWSSB)",
                      "https://bwssb.karnataka.gov.in"),
    "BESCOM": Helpline("1912", "ವಿದ್ಯುತ್ (BESCOM)", "Electricity (BESCOM)",
                       "https://chitradurga.nic.in/en/helpline/"),
    "KSPCB": Helpline("080-25589112", "ಕೈಗಾರಿಕಾ ಮಾಲಿನ್ಯ (KSPCB ಕಚೇರಿ)", "Industrial pollution (KSPCB office)",
                      "https://kspcb.karnataka.gov.in"),
}
_CORPORATIONS = ("CENTRAL", "EAST", "NORTH", "SOUTH", "WEST")


def for_agency(code: str) -> Helpline | None:
    """Return nothing when no official page confirms a number for this agency."""
    return CIVIC.get("GBA" if code in _CORPORATIONS else code)


def lines(helplines: tuple[Helpline, ...], lang: str) -> str:
    return "\n".join(f"{line.number}  {line.kn if lang == 'kn' else line.en}" for line in helplines)
