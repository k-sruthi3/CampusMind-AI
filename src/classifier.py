import re
import joblib

from pathlib import Path
from functools import lru_cache


BASE_DIR = Path(__file__).resolve().parents[1]

MODEL_PATH = BASE_DIR / "models" / "announcement_classifier.joblib"


def clean_text(text):
    text = text.lower()

    text = re.sub(r"https?://\S+|www\.\S+", " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[^\w\s.%+/#-]", " ", text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


@lru_cache(maxsize=1)
def load_classifier():

    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Classification model not found: {MODEL_PATH}"
        )

    return joblib.load(MODEL_PATH)


def predict_category(title, description):

    combined_text = f"{title} {description}"

    cleaned_text = clean_text(combined_text)

    if not cleaned_text:
        raise ValueError("Announcement text cannot be empty.")

    model = load_classifier()

    prediction = model.predict([cleaned_text])[0]

    return str(prediction)