
import re


def calculate_priority(title: str, description: str, category: str = "") -> dict:
    """
    Rule-based Priority Agent for the Smart Public Grievance System.
    Returns a priority and a human-readable reason.
    """

    text = f"{title} {description} {category}".lower()
    text = re.sub(r"\s+", " ", text).strip()

    critical_keywords = [
    # Electrical emergencies
    "live wire",
    "exposed electrical wire",
    "electrical wire sparking",
    "electric wire sparking",
    "high voltage wire",
    "fallen electric pole",
    "electric shock",
    "electrocution",
    "electrical fire",
    "short circuit causing fire",
    "transformer explosion",
    "transformer fire",
    "power line down",
    "overhead wire fallen",
    "electricity leakage",

    # Fire and explosion
    "major fire",
    "building fire",
    "gas leak",
    "gas cylinder leakage",
    "gas cylinder explosion",
    "explosion",
    "chemical explosion",
    "smoke filling building",
    "fire spreading",
    "people trapped in fire",

    # Building and structural emergencies
    "building collapse",
    "building collapsing",
    "building about to collapse",
    "bridge collapse",
    "bridge collapsing",
    "wall collapse",
    "roof collapse",
    "ceiling collapse",
    "structural failure",
    "building severely damaged",
    "people trapped under debris",
    "people trapped under rubble",

    # Road and transport emergencies
    "major road accident",
    "multiple vehicle accident",
    "fatal road accident",
    "major traffic accident",
    "road cave in",
    "road collapsed",
    "sinkhole",
    "bridge damaged",
    "bridge unsafe",
    "road washed away",

    # Flooding and drainage emergencies
    "severe flooding",
    "flash flood",
    "flood water entering houses",
    "flooded hospital",
    "flooded school",
    "drain water entering houses",
    "major sewage overflow",
    "sewage contaminating drinking water",
    "water pipeline burst causing flooding",
    "drinking water contamination",

    # Public health emergencies
    "toxic gas leak",
    "chemical leakage",
    "toxic chemical spill",
    "hazardous chemical spill",
    "contaminated drinking water",
    "mass food poisoning",
    "disease outbreak",
    "epidemic outbreak",
    "exposed hazardous waste",

    # Manhole and public infrastructure hazards
    "open manhole causing accident",
    "open manhole on busy road",
    "missing manhole cover causing danger",
    "person fallen into manhole",
    "person trapped in drain",
    "fallen electric pole on road",
    "dangerous exposed cables",

    # Immediate threat indicators
    "immediate danger to life",
    "life threatening situation",
    "immediate threat to public safety",
    "people seriously injured",
    "people trapped",
    "multiple people injured",
    "risk of electrocution",
    "risk of explosion",
    "risk of building collapse",
    "imminent collapse",
    "people unable to evacuate",
    "emergency evacuation required"
]
    high_keywords = [
    # Road and traffic hazards
    "accident", "road accident", "multiple accidents",
    "frequent accidents", "near miss", "injured",
    "dangerous road", "unsafe road", "large pothole",
    "deep pothole", "road blocked", "road collapse",
    "damaged road", "broken road", "traffic congestion",
    "traffic disruption", "missing manhole cover",
    "open drain", "open manhole", "damaged footpath",
    "broken footpath", "unsafe bridge",

    # Water supply and drainage
    "water contamination", "contaminated water",
    "dirty drinking water", "sewage overflow",
    "drainage overflow", "blocked drainage",
    "blocked drain", "burst water pipe", "burst pipe",
    "major water leakage", "water flooding",
    "street flooding", "waterlogging", "severe waterlogging",
    "overflowing drain", "overflowing sewage",
    "water shortage in hospital", "water supply disruption",

    # Electrical infrastructure
    "electric shock", "exposed electrical cable",
    "damaged electric pole", "fallen electric pole",
    "damaged transformer", "transformer leakage",
    "power outage in hospital", "power outage in school",
    "electrical sparks", "short circuit",
    "electricity leakage", "damaged streetlight wiring",
    "exposed wire", "broken electrical cable",

    # Public health and sanitation
    "garbage accumulation", "large garbage pile",
    "uncollected garbage", "waste accumulation",
    "medical waste", "hospital waste",
    "dead animal on road", "mosquito breeding",
    "mosquito infestation", "severe foul smell",
    "public health hazard", "contaminated public area",
    "food contamination", "disease outbreak",

    # Public infrastructure
    "damaged public building", "structural damage",
    "damaged retaining wall", "cracked building wall",
    "damaged staircase", "unsafe public structure",
    "fallen tree", "tree blocking road",
    "damaged streetlight", "streetlight not working",
    "broken traffic signal", "traffic signal failure",
    "damaged public property", "unsafe playground",

    # Public facilities and vulnerable locations
    "hospital access blocked", "school access blocked",
    "ambulance access blocked", "fire engine access blocked",
    "public transport disruption", "bus stop damage",
    "school safety", "hospital safety",
    "elderly people at risk", "children at risk",

    # General severity indicators
    "multiple people affected", "large area affected",
    "major disruption", "serious public inconvenience",
    "public safety concern", "potential injury",
    "risk of injury", "repeated complaints",
    "urgent repair required", "immediate repair required",
    "severe damage", "major infrastructure failure"
]

    low_keywords = [
    # Minor damage
    "minor",
    "minor damage",
    "small crack",
    "tiny crack",
    "hairline crack",
    "small dent",
    "minor scratch",
    "surface scratch",
    "small hole",
    "small pothole",
    "minor pothole",
    "slight damage",
    "cosmetic damage",
    "cosmetic issue",
    "paint peeling",
    "faded paint",
    "discoloration",
    "slight wear",
    "normal wear and tear",

    # Parks and public spaces
    "broken bench",
    "loose bench",
    "damaged park sign",
    "faded signboard",
    "minor garden damage",
    "small branch fallen",
    "overgrown grass",
    "minor landscaping issue",
    "damaged flower pot",
    "small litter",
    "minor cleanliness issue",

    # Streetlights and public utilities
    "light flickering occasionally",
    "streetlight cover damaged",
    "light cover loose",
    "one light not working",
    "minor lighting issue",
    "loose utility cover",
    "minor maintenance issue",
    "small water leak",
    "slow dripping tap",
    "minor tap leakage",
    "dripping water",
    "slightly damaged pipe",

    # Roads and footpaths
    "slightly uneven footpath",
    "minor footpath damage",
    "small crack in pavement",
    "minor road marking damage",
    "faded road marking",
    "faded zebra crossing",
    "minor tile damage",
    "loose pavement tile",
    "small sidewalk crack",

    # Waste and sanitation
    "small amount of litter",
    "minor garbage issue",
    "small waste accumulation",
    "one bin needs cleaning",
    "dustbin lid damaged",
    "minor bin damage",
    "slightly overflowing dustbin",

    # Public facilities
    "broken sign",
    "faded information board",
    "minor paint damage",
    "small wall crack",
    "damaged notice board",
    "loose handrail",
    "minor railing damage",
    "small cosmetic defect",

    # General non-urgent requests
    "suggestion",
    "general suggestion",
    "improvement request",
    "cosmetic improvement",
    "non urgent",
    "non-urgent",
    "minor inconvenience",
    "small inconvenience",
    "routine maintenance",
    "aesthetic improvement",
    "appearance improvement",
    "request for repainting",
    "request for cleaning",
    "minor repair"
]

    if any(word in text for word in critical_keywords):
        priority = "Critical"
        reason = "Potential immediate threat to public safety."
    elif any(word in text for word in high_keywords):
        priority = "High"
        reason = "Potential safety risk or significant public disruption."
    elif any(word in text for word in low_keywords):
        priority = "Low"
        reason = "Appears to be a minor issue with limited impact."
    else:
        priority = "Medium"
        reason = "Routine public-service issue requiring assessment."

    return {
        "priority": priority,
        "reason": reason
    }


if __name__ == "__main__":
    examples = [
        ("Sparking electrical wire", "A live wire is sparking beside pedestrians.", "Electricity"),
        ("Road damage", "A large pothole is causing accidents.", "Roads"),
        ("Streetlight issue", "The streetlight is not working.", "Streetlight"),
        ("Park bench", "A small crack in a park bench.", "Parks"),
    ]

    for title, description, category in examples:
        result = calculate_priority(title, description, category)
        print(f"{title}: {result['priority']} - {result['reason']}")
