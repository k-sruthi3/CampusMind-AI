import logging

from django.contrib import admin, messages
from .publication import PublicationAdmin
from .relationship_scan import (
    AnnouncementRelationshipAdmin,
    scan_selected
)

from .models import (
    Announcement,
    AnnouncementDocument,
    AnnouncementRelationship,
    Bookmark,
    Notification
)

from src.announcement_analyzer import analyze_announcement


logger = logging.getLogger(__name__)


@admin.register(Announcement)
class AnnouncementAdmin(PublicationAdmin):

    list_display = (
        "id",
        "title",
        "category",
        "predicted_category",
        "status",
        "data_origin",
        "application_deadline",
        "created_at"
    )

    list_filter = (
        "category",
        "predicted_category",
        "status",
        "data_origin",
        "published_date"
    )

    search_fields = (
        "title",
        "description",
        "company",
        "job_role",
        "source"
    )

    readonly_fields = (
        "legacy_id",
        "predicted_category",
        "extraction_metadata",
        "status",
        "created_by",
        "created_at",
        "updated_at"
    )

    list_per_page = 20

    ordering = ("-created_at",)

    actions = [
    "analyze_selected",
    scan_selected,
    "review_publication"
]
    def save_model(self, request, obj, form, change):

        if not change:
            obj.created_by = request.user
            obj.status = "draft"

        super().save_model(request, obj, form, change)

    @admin.action(
        description="Analyze selected announcements using AI"
    )
    def analyze_selected(self, request, queryset):

        successful = 0
        skipped = 0
        failed = 0

        for announcement in queryset:

            if not self.has_change_permission(
                request, announcement
            ):
                skipped += 1
                continue

            try:

                result = analyze_announcement(
                    announcement.pk
                )

                if result:
                    successful += 1
                else:
                    skipped += 1

            except Exception as error:

                failed += 1

                logger.exception(
                    "Announcement analysis failed for ID %s",
                    announcement.pk
                )

                self.message_user(
                    request,
                    f"Announcement {announcement.pk}: {error}",
                    level=messages.ERROR
                )

        self.message_user(
            request,
            f"AI analysis completed: "
            f"{successful} successful, "
            f"{skipped} skipped, "
            f"{failed} failed.",
            level=(
                messages.WARNING
                if failed
                else messages.SUCCESS
            )
        )


# Register remaining models
from .document_admin import AnnouncementDocumentAdmin
admin.site.register(AnnouncementDocument, AnnouncementDocumentAdmin)
admin.site.register(
    AnnouncementRelationship,
    AnnouncementRelationshipAdmin)
admin.site.register(Bookmark)
admin.site.register(Notification)