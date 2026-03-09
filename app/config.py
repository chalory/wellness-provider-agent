import os

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
GOOGLE_CREDENTIALS_PATH = os.getenv("GOOGLE_CREDENTIALS_PATH", "./credentials.json")
GOOGLE_CALENDAR_ID = os.getenv("GOOGLE_CALENDAR_ID", "primary")

WELLNESS_CATEGORIES = [
    "therapy",
    "coaching",
    "nutrition",
    "bodywork",
    "energy_healing",
    "fitness",
    "meditation",
    "integrative_medicine",
]

MAX_CLASSIFICATION_RETRIES = 3
CONFIDENCE_THRESHOLD = 0.7
BATCH_SIZE_LIMIT = 200
