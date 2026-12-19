from datetime import date
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from announcements.models import Announcement

from .classifier import predict_category
from .information_extractor import extract_information


def serialize_value(value):

    if isinstance(value, date):
        return value.isoformat()

    if isinstance(value, Decimal):
        return str(value)

    return value


@transaction.atomic
def analyze_announcement(announcement_id):

    announcement = Announcement.objects.select_for_update().get(
        pk=announcement_id
    )

    if announcement.status not in ["draft", "review"]:
        return False

    # Machine learning classification
    predicted_category = predict_category(
        announcement.title,
        announcement.description
    )

    valid_categories = dict(
        Announcement.CATEGORY_CHOICES
    )

    if predicted_category not in valid_categories:
        raise ValueError("Invalid predicted category.")

    announcement.predicted_category = predicted_category

    # NLP information extraction
    extracted = extract_information(
        announcement.title,
        announcement.description
    )

    extraction_metadata = extracted.pop(
        "extraction_metadata", {}
    )

    updated_fields = [
        "predicted_category",
        "extraction_metadata",
        "status",
        "updated_at"
    ]

    suggestions = {}

    for field, value in extracted.items():

        suggestions[field] = serialize_value(value)

        current_value = getattr(announcement, field)

        # Fill missing fields without overwriting existing values
        if (
            current_value in (None, "", [])
            and value not in (None, "", [])
        ):

            setattr(announcement, field, value)

            updated_fields.append(field)

    announcement.extraction_metadata = {
        **(announcement.extraction_metadata or {}),
        **extraction_metadata,
        "ai_suggestions": suggestions,
        "analyzed_at": timezone.now().isoformat()
    }

    # Require administrator verification
    announcement.status = "review"

    announcement.full_clean()

    announcement.save(
        update_fields=updated_fields
    )

    return True