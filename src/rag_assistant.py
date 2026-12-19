import faiss
import torch
import numpy as np
import logging
import re
from pathlib import Path
from functools import lru_cache
from transformers import (
    AutoTokenizer,
    AutoModelForSeq2SeqLM
)

from .semantic_detector import generate_embeddings

from .information_extractor import extract_information
from .contradiction_detector import compare_fields
logger = logging.getLogger(__name__)
BASE_DIR = Path(__file__).resolve().parents[1]

MODEL_PATH = BASE_DIR / "models" / "flan_t5_small"

MIN_SIMILARITY = 0.35
MAX_INPUT_TOKENS = 512
FIELD_PATTERNS = {
    "minimum_cgpa": [
        r"\bcgpa\b",
        r"\bgpa\b",
        r"\bminimum grade point\b"
    ],

    "eligible_branches": [
        r"\bbranch(?:es)?\b",
        r"\bstreams?\b",
        r"\bdepartments?\b"
    ],

    "graduation_batch": [
        r"\bbatch\b",
        r"\bgraduation year\b",
        r"\bpassing year\b",
        r"\bpassout year\b"
    ],

    "application_deadline": [
        r"\bdeadline\b",
        r"\blast date\b",
        r"\bclosing date\b",
        r"\bapply by\b",
        r"\bwhen.*apply\b"
    ],

    "stipend": [
        r"\bstipend\b",
        r"\bmonthly pay\b",
        r"\bcompensation\b"
    ],

    "duration": [
        r"\bduration\b",
        r"\bhow long\b",
        r"\bhow many months\b"
    ],

    "location": [
        r"\blocation\b",
        r"\blocated\b",
        r"\bwhere (?:is|are)\b",
        r"\bwhich city\b"
    ],

    "company": [
        r"\bcompany\b",
        r"\borganization\b",
        r"\bwho is offering\b"
    ],

    "job_role": [
        r"\bjob role\b",
        r"\brole\b",
        r"\bdesignation\b",
        r"\bjob title\b"
    ]
}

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


def format_announcement_details(announcement):

    fields = [
        ("category", "Category"),
        ("company", "Company"),
        ("job_role", "Job role"),
        ("minimum_cgpa", "Minimum CGPA"),
        ("graduation_batch", "Graduation batch"),
        ("eligible_branches", "Eligible branches"),
        ("application_deadline", "Application deadline"),
        ("stipend", "Stipend"),
        ("duration", "Duration"),
        ("location", "Location"),
        ("published_date", "Publication date")
    ]

    details = []

    for field, label in fields:

        value = announcement.get(field)

        if value is None or value == "":
            continue

        if isinstance(value, (list, tuple)):
            value = ", ".join(
                str(item) for item in value
                if str(item).strip()
            )

        value = str(value).strip()

        if not value:
            continue

        details.append(f"{label}: {value}")

    return "\n".join(details)

def check_announcement_consistency(announcement):

    title = announcement.get("title") or ""
    description = announcement.get("description") or ""

    if not description.strip():
        return []

    extracted_fields = extract_information(
        title,
        description
    )

    conflicts = compare_fields(
        extracted_fields,
        announcement
    )

    return conflicts
def build_knowledge_base(announcements):

    documents = []

    for announcement in announcements:

        if announcement.get("status") != "published":
            continue

        title = (announcement.get("title") or "").strip()

        description = (
            announcement.get("description") or ""
        ).strip()

        conflicts = check_announcement_consistency(
            announcement
        )

        if conflicts:

            logger.warning(
                "Announcement %s excluded from RAG. "
                "Conflicting fields: %s",
                announcement["id"],
                [item["field"] for item in conflicts]
            )

            continue

        details = format_announcement_details(
            announcement
        )
        structured_fields = {}

        for field in FIELD_PATTERNS:

            value = announcement.get(field)

            if value is None or value == "":
                continue

            if isinstance(value, (list, tuple)):
                value = ", ".join(str(item) for item in value)

            value = str(value).strip()

            if value:
                structured_fields[field] = value

        content = "\n".join(
            part for part in [description, details]
            if part
        )

        content = content or title

        if not content:
            continue

        chunks = chunk_text(content)

        for chunk in chunks:

            documents.append({
                "announcement_id": announcement["id"],
                "title": title,
                "text": f"{title}\n{chunk}",
                "source": announcement.get("source", ""),
                "source_url": announcement.get("source_url", ""),
                "data_origin": announcement.get(
                    "data_origin", "unknown"
                ),
                "structured_fields": structured_fields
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

def detect_question_intent(question):

    question = normalize_text(question)

    matched_fields = []

    for field, patterns in FIELD_PATTERNS.items():

        if any(
            re.search(pattern, question)
            for pattern in patterns
        ):

            matched_fields.append(field)

    return matched_fields
def answer_question(question, announcements):

    question = question.strip()

    if not question:
        raise ValueError("Question cannot be empty.")

    if len(question) > 500:
        raise ValueError("Question exceeds 500 characters.")

    documents = build_knowledge_base(announcements)

    fields = detect_question_intent(question)
    if fields and documents:
        # Accept "What is the duration of the Python Internship?" or
        # "Python Internship: how long is it?" without matching a shorter title.
        query = normalize_text(question).rstrip("?.! ")
        prefix = r"(?:^|\b(?:for|of|about|is|are|offering|offers) (?:the )?)"
        matches = []
        for doc in documents:
            title = normalize_text(doc["title"])
            pattern = prefix + re.escape(title) + r"(?: located)?$"
            if title and (query.startswith(title + ":") or re.search(pattern, query)):
                matches.append(doc)

        # Many chunks from the same announcement still count as one match.
        if len({doc["announcement_id"] for doc in matches}) != 1:
            return {
                "answer": "I couldn't identify one notice. Check the full title on the board.",
                "sources": [],
                "answer_status": "needs_review",
            }
        documents = matches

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

    if fields:
        source = retrieved[0]
        facts = source["structured_fields"]
        complete = all(facts.get(field) for field in fields)
        requested = {field: facts.get(field) or "Not listed" for field in fields}
        return {
            "answer": format_announcement_details(requested),
            "sources": [source],
            "answer_status": "structured_match" if complete else "needs_review",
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

# Temporary debugging statement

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
        status="published",
        data_origin="real"
    ).values(
        "id",
        "title",
        "description",
        "category",
        "status",
        "source",
        "source_url",
        "data_origin",
        "company",
        "job_role",
        "minimum_cgpa",
        "graduation_batch",
        "eligible_branches",
        "application_deadline",
        "stipend",
        "duration",
        "location",
        "published_date"
    )

    return answer_question(
        question,
        announcements
    )