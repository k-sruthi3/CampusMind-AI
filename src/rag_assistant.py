import faiss
import torch
import numpy as np

from pathlib import Path
from functools import lru_cache
from transformers import (
    AutoTokenizer,
    AutoModelForSeq2SeqLM
)

from .semantic_detector import generate_embeddings


BASE_DIR = Path(__file__).resolve().parents[1]

MODEL_PATH = BASE_DIR / "models" / "flan_t5_small"

MIN_SIMILARITY = 0.35
MAX_INPUT_TOKENS = 512


@lru_cache(maxsize=1)
def load_generation_model():

    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Generative model not found: {MODEL_PATH}"
        )

    tokenizer = AutoTokenizer.from_pretrained(
        str(MODEL_PATH),
        local_files_only=True
    )

    model = AutoModelForSeq2SeqLM.from_pretrained(
        str(MODEL_PATH),
        local_files_only=True
    )

    model.to("cpu")
    model.eval()

    return tokenizer, model


def chunk_text(text, chunk_size=80, overlap=15):

    if not 0 <= overlap < chunk_size:
        raise ValueError("Invalid chunk size or overlap.")

    words = text.split()

    chunks = []

    step = chunk_size - overlap

    for start in range(0, len(words), step):

        chunk = words[start:start + chunk_size]

        chunks.append(" ".join(chunk))

        if start + chunk_size >= len(words):
            break

    return chunks


def build_knowledge_base(announcements):

    documents = []

    for announcement in announcements:

        if announcement.get("status") != "published":
            continue

        title = announcement["title"]
        description = announcement["description"]

        chunks = chunk_text(description or title)

        for chunk in chunks:

            documents.append({
                "announcement_id": announcement["id"],
                "title": title,
                "text": f"{title}\n{chunk}",
                "source": announcement.get("source", ""),
                "data_origin": announcement.get(
                    "data_origin", "unknown"
                )
            })

    return documents


def retrieve_documents(question, documents, top_k=3):

    if not documents:
        return []

    texts = [
        document["text"]
        for document in documents
    ]

    embeddings = np.ascontiguousarray(
        generate_embeddings(texts),
        dtype=np.float32
    )

    index = faiss.IndexFlatIP(
        embeddings.shape[1]
    )

    index.add(embeddings)

    question_embedding = np.ascontiguousarray(
        generate_embeddings([question]),
        dtype=np.float32
    )

    scores, indices = index.search(
        question_embedding,
        min(top_k, len(documents))
    )

    results = []

    for score, index_id in zip(scores[0], indices[0]):

        if index_id < 0 or score < MIN_SIMILARITY:
            continue

        results.append({
            **documents[index_id],
            "similarity_score": float(score)
        })

    return results


def normalize_text(text):

    return " ".join(text.casefold().split())


def answer_question(question, announcements):

    question = question.strip()

    if not question:
        raise ValueError("Question cannot be empty.")

    if len(question) > 500:
        raise ValueError("Question exceeds 500 characters.")

    documents = build_knowledge_base(announcements)

    retrieved = retrieve_documents(
        question,
        documents
    )

    if not retrieved:

        return {
            "answer": (
                "No sufficiently relevant published "
                "announcement was found."
            ),
            "sources": [],
            "answer_status": "insufficient_information"
        }

    tokenizer, model = load_generation_model()

    prefix = (
        "Answer using only the information in the passages. "
        "Copy a short exact answer from a passage. "
        "If the answer is unavailable, say "
        "'Not enough information'.\n"
        f"Question: {question}\n"
        "Passages:\n"
    )

    context = ""
    selected = []

    # Include only passages that fit the model input limit
    for document in retrieved:

        candidate_context = (
            context
            + f"\n{document['text']}\n"
        )

        candidate_prompt = (
            prefix + candidate_context + "\nAnswer:"
        )

        tokens = tokenizer.encode(candidate_prompt)

        if len(tokens) <= MAX_INPUT_TOKENS:

            context = candidate_context
            selected.append(document)

    if not selected:

        return {
            "answer": "Unable to fit the relevant context.",
            "sources": retrieved,
            "answer_status": "needs_review"
        }

    prompt = prefix + context + "\nAnswer:"

    inputs = tokenizer(
        prompt,
        return_tensors="pt"
    )

    with torch.inference_mode():

        outputs = model.generate(
            **inputs,
            max_new_tokens=80,
            do_sample=False
        )

    answer = tokenizer.decode(
        outputs[0],
        skip_special_tokens=True
    ).strip()

    normalized_answer = normalize_text(answer)

    matching_sources = [
        document for document in selected
        if normalized_answer
        and normalized_answer in normalize_text(
            document["text"]
        )
    ]

    if (
        not matching_sources
        or normalized_answer == "not enough information"
    ):

        return {
            "answer": (
                "I could not find a reliable answer. "
                "Please review the relevant announcements."
            ),
            "sources": selected,
            "answer_status": "needs_review"
        }

    return {
        "answer": answer,
        "sources": matching_sources,
        "answer_status": "excerpt_match"
    }


def ask_campusmind(question):

    from announcements.models import Announcement

    announcements = Announcement.objects.filter(
        status="published"
    ).values(
        "id",
        "title",
        "description",
        "status",
        "source",
        "data_origin"
    )

    return answer_question(
        question,
        announcements
    )