
from pathlib import Path

import joblib

# Location of the trained machine-learning model
AI_FOLDER = Path(__file__).resolve().parent
MODEL_PATH = AI_FOLDER / "models" / "grievance_classifier.joblib"

# Human-readable category names
CATEGORY_NAMES = {
    "water": "Water Supply",
    "roads": "Roads & Potholes",
    "waste_management": "Garbage & Waste",
    "electricity": "Electricity",
    "street_lights": "Street Lights",
    "public_safety": "Public Safety",
    "public_health": "Public Health",
    "sanitation_drainage": "Sanitation & Drainage",
    "other": "Other",
}


def classify_grievance(complaint_text: str) -> dict:
    """
    Predict a grievance category using the trained ML model.
    Returns the category, confidence, and review recommendation.
    """

    if not isinstance(complaint_text, str) or not complaint_text.strip():
        raise ValueError("Complaint text cannot be empty.")

    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Trained model not found at: {MODEL_PATH}. "
            "Run python -m ai.train_model from the backend folder."
        )

    # Load the most recently trained model
    model = joblib.load(MODEL_PATH)

    # Predict the category
    predicted_category = str(
        model.predict([complaint_text.strip()])[0]
    )

    # Calculate the model's highest class probability
    confidence = None

    if hasattr(model, "predict_proba"):
        probabilities = model.predict_proba(
            [complaint_text.strip()]
        )[0]
        confidence = float(max(probabilities))

    # Low confidence means the complaint needs human review.
    needs_review = (
        confidence is None or confidence < 0.60
    )

    return {
        "predicted_category": predicted_category,
        "category_name": CATEGORY_NAMES.get(
            predicted_category,
            predicted_category.replace("_", " ").title(),
        ),
        "confidence": confidence,
        "confidence_percentage": (
            round(confidence * 100, 2)
            if confidence is not None
            else None
        ),
        "needs_review": needs_review,
        "classification_method": "tfidf_logistic_regression",
        "model_version": "1.0",
    }
