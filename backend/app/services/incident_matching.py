"""Advisory grouping of independently submitted reports in the same area."""

from __future__ import annotations

import json
import math
import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AiEvaluation, Grievance

_RADIUS_METRES = 80
_DAYS = 14
_MIN_COSINE = 0.86
# Specific defects can agree across languages when a multilingual vector misses a short phrase.
_ISSUES = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"\bpotholes?\b|ರಸ್ತೆಯಲ್ಲಿ.{0,20}ಗುಂಡಿ|\b(?:raste|rasthe).{0,18}gundi\b",
    r"\b(?:street ?light|lamp post)\b|ಬೀದಿ\s*ದೀಪ|\b(?:beedi|bidi) deepa\b",
    r"\b(?:blocked drain|clogged drain|drain blockage)\b|ಚರಂಡಿ.{0,20}(?:ಮುಚ್ಚಿ|ತಡೆ)",
    r"\b(?:burst water pipe|water pipe burst|water leak)\b|ನೀರಿನ.{0,8}(?:ಪೈಪ್|ಕೊಳವೆ).{0,16}(?:ಸೋರಿಕೆ|ಒಡೆ)",
    r"\b(?:garbage dump|dumped garbage|garbage dumped)\b|ಕಸದ ರಾಶಿ",
    r"\bopen manhole\b|ತೆರೆದ ಮ್ಯಾನ್[‌ ]?ಹೋಲ್",
))


def related_incident(
    db: Session, report: Grievance, embedding_model: str,
) -> tuple[int, float | None, float, str] | None:
    """Find a nearby open incident, without exposing another citizen's record or merging reports."""
    if report.ward_id is None or report.latitude is None or report.longitude is None:
        return None
    latitude, longitude = report.latitude, report.longitude
    lat_pad = _RADIUS_METRES / 110_000
    lon_pad = lat_pad / math.cos(math.radians(latitude))
    candidates = db.execute(
        select(Grievance, AiEvaluation.explanation_terms_json)
        .outerjoin(AiEvaluation, AiEvaluation.grievance_id == Grievance.grievance_id)
        .where(
            Grievance.grievance_id < report.grievance_id,
            Grievance.org_id == report.org_id,
            Grievance.ward_id == report.ward_id,
            Grievance.category_code == report.category_code,
            Grievance.is_demo == report.is_demo,
            Grievance.status.not_in(("Resolved", "Rejected")),
            Grievance.created_at >= datetime.now(UTC) - timedelta(days=_DAYS),
            Grievance.latitude.between(latitude - lat_pad, latitude + lat_pad),
            Grievance.longitude.between(longitude - lon_pad, longitude + lon_pad),
        )
        .order_by(Grievance.grievance_id.desc())
        .limit(100)
    )
    words = set(re.findall(r"[^\W_]+", report.description.casefold()))
    issues = [pattern for pattern in _ISSUES if pattern.search(report.description)]
    best: tuple[int, float | None, float, str] | None = None
    for candidate, raw in candidates:
        assert candidate.latitude is not None and candidate.longitude is not None
        dy = math.radians(candidate.latitude - latitude)
        dx = math.radians(candidate.longitude - longitude) * math.cos(
            math.radians((latitude + candidate.latitude) / 2)
        )
        metres = 6_371_000 * math.hypot(dx, dy)
        if metres > _RADIUS_METRES:
            continue
        try:
            meta = json.loads(raw or "{}")
        except (ValueError, TypeError):
            meta = {}
        score = 0.0
        method = ""
        if (
            report.embedding and candidate.embedding and len(report.embedding) == len(candidate.embedding)
            and isinstance(meta, dict) and embedding_model and meta.get("embedding_model") == embedding_model
        ):
            similarity = sum(a * b for a, b in zip(report.embedding, candidate.embedding, strict=True))
            if math.isfinite(similarity) and similarity >= _MIN_COSINE:
                score, method = min(similarity, 1.0), "semantic"
        if not method and metres <= 40:
            other = set(re.findall(r"[^\W_]+", candidate.description.casefold()))
            common = words & other
            overlap = len(common) / max(1, len(words | other))
            if len(common) >= 4 and overlap >= 0.70:
                score, method = overlap, "text_and_gps"
        if not method:
            if metres > 15 or not any(pattern.search(candidate.description) for pattern in issues):
                continue
            method = "shared_issue_and_gps"
        root = candidate.duplicate_of_grievance_id or candidate.grievance_id
        match = (root, round(score, 4) if score else None, round(metres, 1), method)
        if best is None or (score, -match[2], -root) > (best[1] or 0, -best[2], -best[0]):
            best = match
    return best
