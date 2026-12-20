from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from ai.classification_agent import classify_grievance
from app.auth.rate_limit import enforce_rate_limit
from app.auth.rbac import Principal, get_current_principal

router = APIRouter(tags=["AI Classification"])


class ClassificationRequest(BaseModel):
    complaint_text: str


@router.post("/ai/classify")
@router.post("/api/v1/ai/classify")
def classify_complaint(
    request: Request,
    payload: ClassificationRequest,
    _principal: Principal = Depends(get_current_principal),
) -> dict[str, Any]:
    """Classify grievance text for authenticated callers with rate limiting."""
    enforce_rate_limit(request, "ai_classify", limit_multiplier=2)
    text = (payload.complaint_text or "").strip()
    if not text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Complaint text cannot be empty.",
        )

    try:
        return classify_grievance(text)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
