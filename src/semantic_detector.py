import numpy as np

from pathlib import Path
from functools import lru_cache
from sentence_transformers import SentenceTransformer


BASE_DIR = Path(__file__).resolve().parents[1]

MODEL_PATH = BASE_DIR / "models" / "sentence_transformer"

SIMILARITY_THRESHOLD = 0.80


@lru_cache(maxsize=1)
def load_embedding_model():

    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Embedding model not found: {MODEL_PATH}"
        )

    return SentenceTransformer(
        str(MODEL_PATH),
        device="cpu",
        local_files_only=True
    )


def generate_embeddings(texts):

    model = load_embedding_model()

    return model.encode(
        texts,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False
    )


def calculate_similarity(text1, text2):

    if not text1.strip() or not text2.strip():
        raise ValueError("Announcement text cannot be empty.")

    embeddings = generate_embeddings([text1, text2])

    similarity = np.dot(embeddings[0], embeddings[1])

    return float(np.clip(similarity, -1, 1))


def compare_with_existing(
    title,
    description,
    existing_announcements,
    exclude_id=None
):

    new_text = f"{title} {description}".strip()

    if not new_text:
        raise ValueError("Announcement text cannot be empty.")

    candidates = []
    texts = [new_text]

    for announcement in existing_announcements:

        if announcement["id"] == exclude_id:
            continue

        existing_text = (
            f"{announcement['title']} "
            f"{announcement['description']}"
        ).strip()

        if existing_text:
            candidates.append(announcement)
            texts.append(existing_text)

    if not candidates:
        return []

    embeddings = generate_embeddings(texts)

    similarities = embeddings[1:] @ embeddings[0]

    results = []

    for announcement, score in zip(candidates, similarities):

        results.append({
            "announcement_id": announcement["id"],
            "title": announcement["title"],
            "similarity_score": float(np.clip(score, -1, 1))
        })

    return sorted(
        results,
        key=lambda item: item["similarity_score"],
        reverse=True
    )


def find_potential_duplicates(
    title,
    description,
    existing_announcements,
    threshold=SIMILARITY_THRESHOLD,
    exclude_id=None
):

    if not 0 <= threshold <= 1:
        raise ValueError("Threshold must be between 0 and 1.")

    results = compare_with_existing(
        title,
        description,
        existing_announcements,
        exclude_id
    )

    return [
        result for result in results
        if result["similarity_score"] >= threshold
    ]