"""CampusMind local classification. Restart the process after replacing model files."""
import os
import re
from functools import lru_cache
from pathlib import Path
import joblib

BASE_DIR = Path(__file__).resolve().parents[1]
MODEL_PATH = BASE_DIR / "models" / "announcement_classifier.joblib"
HYBRID_PATH = BASE_DIR / "models" / "campusmind_hybrid.joblib"


def clean_text(text):
    text = text.lower()
    text = re.sub(r"https?://\S+|www\.\S+", " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[^\w\s.%+/#-]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def classifier_mode():
    mode = os.environ.get("CAMPUSMIND_CLASSIFIER", "auto").strip().lower()
    if mode == "auto":
        return "hybrid" if HYBRID_PATH.is_file() else "baseline"
    if mode not in {"baseline", "hybrid"}:
        raise ValueError("CAMPUSMIND_CLASSIFIER must be auto, baseline or hybrid")
    return mode


class HybridClassifier:
    def __init__(self, bundle):
        if not isinstance(bundle, dict) or not {"word", "char", "svm"} <= bundle.keys():
            raise ValueError("Incomplete hybrid classifier bundle")
        self.bundle = bundle

    def predict(self, texts):
        from scipy.sparse import csr_matrix, hstack
        from sklearn.preprocessing import normalize
        from .semantic_detector import generate_embeddings

        texts = list(texts)
        blocks = [self.bundle[key].transform(texts) for key in ("word", "char")]
        lexical = normalize(hstack(blocks, format="csr"))
        semantic = csr_matrix(generate_embeddings(texts))
        features = normalize(hstack([lexical, semantic], format="csr"))
        return self.bundle["svm"].predict(features)


@lru_cache(maxsize=1)
def load_classifier():
    mode = classifier_mode()
    path = HYBRID_PATH if mode == "hybrid" else MODEL_PATH
    if not path.is_file():
        raise FileNotFoundError(f"Classification model not found: {path}")
    bundle = joblib.load(path)
    return HybridClassifier(bundle) if mode == "hybrid" else bundle


def predict_category(title, description):
    text = clean_text(f"{title} {description}")
    if not text:
        raise ValueError("Announcement text cannot be empty.")
    return str(load_classifier().predict([text])[0])
