# ============================================
# SMART PUBLIC GRIEVANCE MANAGEMENT SYSTEM
# AI CLASSIFICATION AGENT - MODEL TRAINING
# ============================================

from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

# --------------------------------------------
# 1. DEFINE TRAINING DATA
# --------------------------------------------
# Each complaint has a corresponding category.
#
# These are illustrative examples used to build
# and test the first version of the classifier.

training_data = [

    # WATER SUPPLY
    (
        "There is a water pipe leaking near my house",
        "water",
    ),
    (
        "We have not received drinking water for three days",
        "water",
    ),
    (
        "The public water tap is broken",
        "water",
    ),
    (
        "Water supply has stopped in our street",
        "water",
    ),
    (
        "Dirty water is coming from the tap",
        "water",
    ),
    (
        "The water pipeline is damaged and wasting water",
        "water",
    ),
    (
        "Our area has low water pressure",
        "water",
    ),
    (
        "The municipal water tanker has not arrived",
        "water",
    ),

    # ROADS AND INFRASTRUCTURE
    (
        "There is a large pothole on the main road",
        "roads",
    ),
    (
        "The road surface is broken and damaged",
        "roads",
    ),
    (
        "Please repair the damaged street",
        "roads",
    ),
    (
        "The footpath is broken and unsafe",
        "roads",
    ),
    (
        "The road has developed deep cracks",
        "roads",
    ),
    (
        "There is a damaged manhole cover on the road",
        "roads",
    ),
    (
        "Our street has not been asphalted",
        "roads",
    ),
    (
        "The road needs urgent repair work",
        "roads",
    ),

    # WASTE MANAGEMENT
    (
        "Garbage has not been collected from our street",
        "waste_management",
    ),
    (
        "The garbage bin is overflowing",
        "waste_management",
    ),
    (
        "Waste has been dumped beside our building",
        "waste_management",
    ),
    (
        "The garbage collection vehicle has not arrived",
        "waste_management",
    ),
    (
        "Plastic waste is scattered across the street",
        "waste_management",
    ),
    (
        "The public dustbin is full and overflowing",
        "waste_management",
    ),
    (
        "Household waste is piling up in our area",
        "waste_management",
    ),
    (
        "Please arrange garbage collection near the park",
        "waste_management",
    ),

    
    # ELECTRICITY
    (
        "There has been a power cut since morning",
        "electricity",
    ),
    (
        "An electric pole has been damaged",
        "electricity",
    ),
    (
        "There are exposed electrical wires on the road",
        "electricity",
    ),
    (
        "Our neighbourhood has no electricity supply",
        "electricity",
    ),
    (
        "The transformer is making unusual noises",
        "electricity",
    ),
    (
        "The electric cable is hanging dangerously",
        "electricity",
    ),
    (
        "The electricity supply keeps fluctuating",
        "electricity",
    ),
    (
        "There is no power in our apartment",
        "electricity",
    ),

    # STREET LIGHTS
    (
        "The streetlight is not working",
        "street_lights",
    ),
    (
        "The street lights have stopped working",
        "street_lights",
    ),
    (
        "Street light is not working on our road",
        "street_lights",
    ),
    (
        "The streetlights are not turning on at night",
        "street_lights",
    ),
    (
        "The lamp post light is broken",
        "street_lights",
    ),
    (
        "No street lights are working in our area",
        "street_lights",
    ),
    (
        "Street light keeps flickering near my house",
        "street_lights",
    ),
    (
        "The streetlight pole has no working lamp",
        "street_lights",
    ),
    (
        "The road is dark because the street lights are not working",
        "street_lights",
    ),
    (
        "Several street lamps are broken in our neighbourhood",
        "street_lights",
    ),

    # PUBLIC SAFETY
    (
        "A person is threatening people in our neighbourhood",
        "public_safety",
    ),
    (
        "There is a dangerous broken railing in the park",
        "public_safety",
    ),
    (
        "I want to report a suspicious safety hazard",
        "public_safety",
    ),
    (
        "A damaged public structure may collapse",
        "public_safety",
    ),
    (
        "There is a dangerous open pit near the footpath",
        "public_safety",
    ),
    (
        "The public park has unsafe broken equipment",
        "public_safety",
    ),
    (
        "A fallen tree is blocking the public walkway",
        "public_safety",
    ),
    (
        "There is an immediate danger to pedestrians",
        "public_safety",
    ),

    # PUBLIC HEALTH
    (
        "There is a serious public health problem in our area",
        "public_health",
    ),
    (
        "The public clinic is not maintaining cleanliness",
        "public_health",
    ),
    (
        "There are mosquitoes breeding near our houses",
        "public_health",
    ),
    (
        "The neighbourhood has an unpleasant health hazard",
        "public_health",
    ),
    (
        "Stagnant water is attracting mosquitoes",
        "public_health",
    ),
    (
        "The community health centre lacks basic facilities",
        "public_health",
    ),
    (
        "There is a suspected disease outbreak in our locality",
        "public_health",
    ),
    (
        "Unhygienic conditions are affecting residents",
        "public_health",
    ),

    # SANITATION AND DRAINAGE
    (
        "The drainage pipe is blocked",
        "sanitation_drainage",
    ),
    (
        "Sewage is overflowing onto the street",
        "sanitation_drainage",
    ),
    (
        "The underground drain is clogged",
        "sanitation_drainage",
    ),
    (
        "Wastewater is flooding the road",
        "sanitation_drainage",
    ),
    (
        "There is a blocked sewer near my house",
        "sanitation_drainage",
    ),
    (
        "The public toilet is dirty and unusable",
        "sanitation_drainage",
    ),
    (
        "The drainage system is overflowing after rain",
        "sanitation_drainage",
    ),
    (
        "Sewage water is leaking from a manhole",
        "sanitation_drainage",
    ),

    # OTHER
    (
        "I want to ask about a municipal office service",
        "other",
    ),
    (
        "Please provide information about a government scheme",
        "other",
    ),
    (
        "I need help with a general civic service request",
        "other",
    ),
    (
        "Where can I obtain information about public services",
        "other",
    ),
    (
        "I have a general question about municipal services",
        "other",
    ),
    (
        "Please explain the process for submitting an application",
        "other",
    ),
    (
        "I need information about the local government office",
        "other",
    ),
    (
        "I have a general complaint that does not fit another category",
        "other",
    ),
]


# --------------------------------------------
# 2. SEPARATE TEXT AND CATEGORY LABELS
# --------------------------------------------

complaints = [
    complaint for complaint, category in training_data
]

categories = [
    category for complaint, category in training_data
]


# --------------------------------------------
# 3. CREATE THE MACHINE-LEARNING PIPELINE
# --------------------------------------------

model = Pipeline([
    (
        "tfidf",
        TfidfVectorizer(
            lowercase=True,
            ngram_range=(1, 2),
            strip_accents="unicode",
        ),
    ),
    (
        "classifier",
        LogisticRegression(
            max_iter=2000,
            random_state=42,
        ),
    ),
])


# --------------------------------------------
# 4. TRAIN THE MODEL
# --------------------------------------------

model.fit(complaints, categories)


# --------------------------------------------
# 5. SAVE THE TRAINED MODEL
# --------------------------------------------

AI_FOLDER = Path(__file__).resolve().parent

MODEL_FOLDER = AI_FOLDER / "models"

MODEL_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

MODEL_PATH = MODEL_FOLDER / "grievance_classifier.joblib"

joblib.dump(model, MODEL_PATH)


# --------------------------------------------
# 6. DISPLAY TRAINING INFORMATION
# --------------------------------------------

print("\n===================================")
print("GRIEVANCE CLASSIFIER TRAINED")
print("===================================")

print("Training examples:", len(complaints))

print("Categories learned:")

for category in sorted(set(categories)):
    print("-", category)

print("\nModel saved successfully:")
print(MODEL_PATH)

print("\nTraining complete!")