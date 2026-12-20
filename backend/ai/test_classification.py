# ============================================
# TEST THE GRIEVANCE CLASSIFICATION AGENT
# ============================================

from ai.classification_agent import classify_grievance

test_complaints = [
    "There is a water pipe leaking outside my house.",

    "Garbage has not been collected for five days.",

    "There is a huge pothole on the main road.",

    "Our area has had no electricity since morning.",

    "The underground drainage is completely blocked.",

    "The streetlights are not working.",

    "Mosquitoes are breeding in stagnant water.",

    "I need information about a municipal service.",
]


for complaint in test_complaints:

    result = classify_grievance(complaint)

    print("\n-----------------------------------")

    print("Complaint:")
    print(complaint)

    print("\nPredicted category:")
    print(result["category_name"])

    print("Confidence:")
    print(
        f'{result["confidence_percentage"]}%'
    )

    print("Needs review:")
    print(result["needs_review"])