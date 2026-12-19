"""Compare selected announcements without publishing them or changing their labels."""

from itertools import combinations
import logging

from django.contrib import admin, messages
from django.db import transaction

from .models import Announcement, AnnouncementRelationship


logger = logging.getLogger(__name__)
SCAN_STATUSES = ("review", "published")
ACTION_LABEL = "Check selected announcements for duplicates and contradictions"


class ScanChanged(Exception):
    """A notice changed while the model was running."""


def _snapshot(notice, fields):
    return {name: getattr(notice, name) for name in fields}


def _compare(rows):
    """Return only review candidates, stored in ascending announcement ID order."""
    from src import semantic_detector
    from src.contradiction_detector import analyze_relationship

    # Batch the initial filtering. Reuse the existing analyzer for candidate pairs
    # so it remains the authority on deadlines, missing fields and event IDs.
    texts = [f"{row['title']} {row['description']}".strip() for row in rows]
    vectors = semantic_detector.generate_embeddings(texts)
    scores = vectors @ vectors.T
    flagged = {}

    for i, j in combinations(range(len(rows)), 2):
        first, second = rows[i], rows[j]
        first_event, second_event = first["event_id"], second["event_id"]

        if first_event and second_event:
            if first_event != second_event:
                continue
            # A verified shared event ID must bypass the similarity cutoff.
        elif scores[i, j] < semantic_detector.SIMILARITY_THRESHOLD - 1e-5:
            continue

        outcome = analyze_relationship(first, second)
        if outcome["requires_review"]:
            key = (first["id"], second["id"])
            flagged[key] = {
                "similarity_score": outcome["similarity_score"],
                "relationship_type": outcome["relationship_type"],
                "changes": outcome["changes"],
            }
    return flagged


@transaction.atomic
def _save_flags(rows, fields, flagged):
    # Lock only during persistence. Do not hold MySQL row locks during inference.
    ids = [row["id"] for row in rows]
    current = list(
        Announcement.objects.select_for_update()
        .filter(pk__in=ids).order_by("pk").values(*fields)
    )
    if current != rows:
        raise ScanChanged

    existing = {
        (item.first_announcement_id, item.second_announcement_id): item
        for item in AnnouncementRelationship.objects.select_for_update().filter(
            first_announcement_id__in=ids, second_announcement_id__in=ids
        ).order_by("pk")
    }

    created = updated = kept = 0
    for pair, values in flagged.items():
        item = existing.get(pair)
        if item is None:
            AnnouncementRelationship.objects.create(
                first_announcement_id=pair[0],
                second_announcement_id=pair[1],
                review_status="pending",
                **values,
            )
            created += 1
        elif item.review_status != "pending":
            kept += 1
        elif any(getattr(item, key) != value for key, value in values.items()):
            for key, value in values.items():
                setattr(item, key, value)
            item.save(update_fields=list(values))
            updated += 1

    # Leave historical flags in place for a reviewer to resolve explicitly.
    older_pending = sum(
        item.review_status == "pending" and pair not in flagged
        for pair, item in existing.items()
    )
    return created, updated, kept, older_pending


@admin.action(permissions=["change"], description=ACTION_LABEL)
def scan_selected(modeladmin, request, queryset):
    """Django admin action. Only compare pairs inside the current selection."""
    if not request.user.has_perms((
        "announcements.add_announcementrelationship",
        "announcements.change_announcementrelationship",
    )):
        modeladmin.message_user(
            request, "You need permission to add and change announcement relationships.",
            level=messages.ERROR,
        )
        return

    try:
        from src.contradiction_detector import COMPARISON_FIELDS

        fields = ("id", "title", "description", "event_id", "published_date",
                  "status", *COMPARISON_FIELDS)
        selected = list(queryset.order_by("pk").distinct())
        rows = [
            _snapshot(item, fields) for item in selected
            if item.status in SCAN_STATUSES
            and modeladmin.has_change_permission(request, item)
        ]
        count = len(rows)
        if count < 2:
            modeladmin.message_user(
                request,
                "Select at least two editable Pending Review or Published announcements. "
                "Draft and Archived notices are skipped.",
                level=messages.WARNING,
            )
            return

        flagged = _compare(rows)
        created, updated, kept, older_pending = _save_flags(rows, fields, flagged)
    except ScanChanged:
        modeladmin.message_user(
            request, "The selection changed during the scan. No results saved. Please retry.",
            level=messages.WARNING,
        )
        return
    except Exception:
        logger.exception("Announcement relationship scan failed")
        modeladmin.message_user(
            request, "Scan failed. No results saved. Check the Django server log.",
            level=messages.ERROR,
        )
        return

    pairs = count * (count - 1) // 2
    summary = (
        f"Compared {pairs} pairs across {count} announcements. "
        f"Flagged {len(flagged)}. Created {created}, updated {updated}. "
        f"Prior decisions kept for {kept} flagged pairs. Skipped {len(selected) - count} notices."
    )
    if older_pending:
        summary += (
            f" {older_pending} older pending flags no longer matched. "
            "Review them manually."
        )
    modeladmin.message_user(
        request, summary, level=messages.WARNING if older_pending else messages.SUCCESS
    )


class AnnouncementRelationshipAdmin(admin.ModelAdmin):
    """Allow staff to review a finding without changing its evidence."""

    list_display = (
        "id", "first_announcement", "second_announcement",
        "relationship_type", "score", "review_status", "detected_at",
    )
    list_filter = ("review_status", "relationship_type")
    search_fields = ("first_announcement__title", "second_announcement__title")
    list_select_related = ("first_announcement", "second_announcement")
    readonly_fields = (
        "first_announcement", "second_announcement", "similarity_score",
        "relationship_type", "changes", "detected_at",
    )
    fields = (*readonly_fields, "review_status")

    @admin.display(description="Similarity", ordering="similarity_score")
    def score(self, obj):
        return f"{obj.similarity_score:.4f}"

    def has_add_permission(self, request):
        # The scan creates canonical pairs. Reviewers only edit their status.
        return False
