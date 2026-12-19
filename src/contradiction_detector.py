from datetime import date
from decimal import Decimal

from .semantic_detector import (
    calculate_similarity,
    SIMILARITY_THRESHOLD
)


COMPARISON_FIELDS = [
    "company",
    "job_role",
    "graduation_batch",
    "minimum_cgpa",
    "eligible_branches",
    "application_deadline",
    "stipend",
    "duration",
    "location"
]


def normalize_text(value):
    return " ".join(str(value).casefold().split())


def is_known(value):
    return value is not None and value != "" and value != []


def normalize_value(value):

    if isinstance(value, list):
        return sorted(set(
            normalize_text(item) for item in value
        ))

    if isinstance(value, str):
        return normalize_text(value)

    return value


def serialize_value(value):

    if isinstance(value, date):
        return value.isoformat()

    if isinstance(value, Decimal):
        return str(value)

    return value


def compare_fields(first, second):

    changes = []

    for field in COMPARISON_FIELDS:

        old_value = first.get(field)
        new_value = second.get(field)

        if not is_known(old_value) or not is_known(new_value):
            continue

        if normalize_value(old_value) != normalize_value(new_value):

            changes.append({
                "field": field,
                "first_value": serialize_value(old_value),
                "second_value": serialize_value(new_value),
                "change_type": "Field difference"
            })

    return changes


def matching_event_details(first, second):

    identity_fields = [
        "company",
        "job_role",
        "graduation_batch"
    ]

    return all(
        is_known(first.get(field))
        and is_known(second.get(field))
        and normalize_value(first[field])
        == normalize_value(second[field])
        for field in identity_fields
    )


def detect_deadline_change(first, second, changes):

    first_published = first.get("published_date")
    second_published = second.get("published_date")

    first_deadline = first.get("application_deadline")
    second_deadline = second.get("application_deadline")

    values = [
        first_published,
        second_published,
        first_deadline,
        second_deadline
    ]

    if not all(isinstance(value, date) for value in values):
        return

    if first_published == second_published:
        return

    if first_published < second_published:
        old_deadline = first_deadline
        new_deadline = second_deadline
    else:
        old_deadline = second_deadline
        new_deadline = first_deadline

    for change in changes:

        if change["field"] == "application_deadline":

            if new_deadline > old_deadline:
                change["change_type"] = (
                    "Possible deadline extension"
                )

            elif new_deadline < old_deadline:
                change["change_type"] = (
                    "Possible deadline reduction"
                )


def analyze_relationship(
    first,
    second,
    threshold=SIMILARITY_THRESHOLD
):

    first_text = (
        f"{first['title']} {first['description']}"
    )

    second_text = (
        f"{second['title']} {second['description']}"
    )

    similarity = calculate_similarity(
        first_text,
        second_text
    )

    first_event = first.get("event_id")
    second_event = second.get("event_id")

    has_event_ids = bool(first_event and second_event)

    verified_same_event = (
        has_event_ids and first_event == second_event
    )

    same_event_candidate = (
        verified_same_event
        or matching_event_details(first, second)
    )

    result = {
        "similarity_score": similarity,
        "relationship_type": "",
        "changes": [],
        "requires_review": False
    }

    if has_event_ids and first_event != second_event:

        result["relationship_type"] = "Different event"

        return result

    if similarity < threshold and not verified_same_event:

        result["relationship_type"] = "Low similarity"

        return result

    changes = compare_fields(first, second)

    if changes and same_event_candidate:

        detect_deadline_change(first, second, changes)

        result["relationship_type"] = "Potential contradiction"
        result["changes"] = changes
        result["requires_review"] = True

        if any(
            change["change_type"] in [
                "Possible deadline extension",
                "Possible deadline reduction"
            ]
            for change in changes
        ):
            result["relationship_type"] = "Potential deadline update"

    elif changes:

        result["relationship_type"] = "Similar - event unverified"
        result["changes"] = changes
        result["requires_review"] = True

    else:

        result["relationship_type"] = "Potential duplicate"
        result["requires_review"] = True

    return result