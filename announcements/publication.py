"""CampusMind Django Admin publication workflow. No model changes required."""
import json

from django.contrib import admin, messages
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.db.models import Q
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from .models import Announcement, AnnouncementRelationship


def _review_key(user, notice, flags):
    """Bind the review to the reviewer, exact notice contents and flag decisions."""
    values = {
        f.attname: getattr(notice, f.attname)
        for f in notice._meta.concrete_fields
    }
    snapshot = json.dumps(
        [user.pk, values, flags], cls=DjangoJSONEncoder, sort_keys=True
    )
    return signing.Signer(salt="campusmind.announcement.review").signature(snapshot)


def _related_flags(notice, lock):
    pairs = AnnouncementRelationship.objects.filter(
        Q(first_announcement_id=notice.pk) | Q(second_announcement_id=notice.pk)
    ).order_by("pk")
    if lock:
        pairs = pairs.select_for_update()
    rows = list(pairs.values(
        "id", "first_announcement_id", "second_announcement_id",
        "review_status", "relationship_type", "changes",
    ))
    for row in rows:
        a, b = row["first_announcement_id"], row["second_announcement_id"]
        row["other_id"] = b if a == notice.pk else a
    statuses = dict(Announcement.objects.filter(
        pk__in=[row["other_id"] for row in rows]
    ).values_list("pk", "status"))
    for row in rows:
        row["other_status"] = statuses.get(row["other_id"])
        row["blocks"] = row["review_status"] != "dismissed" and (
            row["review_status"] != "confirmed" or row["other_status"] != "archived"
        )
    return rows


def _blockers(notice, flags, today):
    reasons = []
    if notice.status != "review":
        reasons.append("Only an announcement in Pending Review can be published.")
    if notice.data_origin != "real":
        reasons.append("Synthetic or unknown-origin notices cannot be published.")
    if not (notice.category or "").strip():
        reasons.append("Choose a final category. The AI prediction is only a suggestion.")
    if not all((value or "").strip() for value in
               (notice.title, notice.description, notice.source)):
        reasons.append("Fill in the title, description and source.")
    if notice.published_date and notice.published_date > today:
        reasons.append("The publication date is in the future.")
    if notice.application_deadline and notice.application_deadline < today:
        reasons.append("The application deadline has passed.")
    if any(row["blocks"] for row in flags):
        reasons.append("Resolve the blocking relationships listed below.")
    return reasons


class PublicationAdmin(admin.ModelAdmin):
    """Use as the base class of the existing AnnouncementAdmin."""

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        fields.append("status")
        if obj and obj.data_origin == "synthetic":
            fields.append("data_origin")
        if obj and obj.status in ("published", "archived"):
            fields.extend(f.name for f in obj._meta.concrete_fields if not f.primary_key)
        return tuple(dict.fromkeys(fields))

    def save_model(self, request, obj, form, change):
        # The normal admin change form runs in a transaction. A stale browser
        # tab cannot overwrite a publication, an archive or a protected origin.
        if change:
            current = Announcement.objects.select_for_update().get(pk=obj.pk)
            if current.status in ("published", "archived") or obj.status != current.status:
                raise PermissionDenied("Return the notice to review before editing it.")
            if current.data_origin == "synthetic" and obj.data_origin != "synthetic":
                raise PermissionDenied("A synthetic record must remain synthetic.")
        else:
            obj.status = "draft"
        super().save_model(request, obj, form, change)

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        # Suppress save buttons on the read-only detail screen.
        if object_id and request.method == "GET":
            obj = self.get_object(request, object_id)
            if obj and obj.status in ("published", "archived"):
                extra_context = {
                    **(extra_context or {}),
                    "show_save": False,
                    "show_save_and_continue": False,
                    "show_save_and_add_another": False,
                }
        return super().changeform_view(request, object_id, form_url, extra_context)

    @admin.action(permissions=["change"], description="Review publication (one announcement)")
    @transaction.atomic
    def review_publication(self, request, queryset):
        if request.method != "POST":
            raise PermissionDenied
        ids = list(queryset.order_by("pk").values_list("pk", flat=True).distinct()[:2])
        if len(ids) != 1:
            self.message_user(request, "Select exactly one announcement.", messages.WARNING)
            return
        decision = request.POST.get("decision", "")
        source = Announcement.objects
        if decision:
            source = source.select_for_update()
        notice = source.filter(pk=ids[0]).first()
        if notice is None:
            self.message_user(request, "The announcement no longer exists.", messages.WARNING)
            return

        if not self.has_change_permission(request, notice):
            raise PermissionDenied
        if not (request.user.has_perm("announcements.view_announcementrelationship")
                or request.user.has_perm("announcements.change_announcementrelationship")):
            self.message_user(request, "You need permission to view announcement relationships.",
                              messages.ERROR)
            return

        flags = _related_flags(notice, lock=bool(decision))
        today = timezone.localdate()
        blockers = _blockers(notice, flags, today)
        review_key = _review_key(request.user, notice, flags)
        transitions = {}
        if not blockers:
            transitions["published"] = "Publish to students"
        if notice.status in ("draft", "review", "published"):
            transitions["archived"] = "Archive announcement"
        if notice.status == "published":
            transitions["review"] = "Unpublish and return to review"
        if notice.status == "archived":
            transitions["draft"] = "Restore as draft"

        if not decision:
            for row in flags:
                row["link"] = reverse(
                    "admin:announcements_announcementrelationship_change",
                    args=[row["id"]], current_app=self.admin_site.name,
                )
            request.current_app = self.admin_site.name
            return TemplateResponse(
                request, "admin/announcements/publication_review.html",
                {
                    **self.admin_site.each_context(request),
                    "title": f"Review announcement #{notice.pk}",
                    "notice": notice, "flags": flags, "blockers": blockers,
                    "transitions": transitions, "review_key": review_key,
                    "return_url": request.get_full_path(), "opts": self.opts,
                },
            )

        if not constant_time_compare(request.POST.get("review_key", ""), review_key):
            self.message_user(request, "Review expired or data changed. Open a fresh review.",
                              messages.WARNING)
            return
        if decision not in transitions or request.POST.get("confirm") != "yes":
            self.message_user(request, "Action unavailable or confirmation missing. No changes saved.",
                              messages.WARNING)
            return

        before = notice.status
        notice.status = decision
        fields = ["status", "updated_at"]
        if decision == "published":
            if notice.published_date is None:
                notice.published_date = today
                fields.append("published_date")
            try:
                notice.full_clean()
            except ValidationError as exc:
                issues = [
                    f"{key}: {', '.join(errors)}"
                    for key, errors in exc.message_dict.items()
                ]
                self.message_user(request, "Check the notice. " + " ".join(issues),
                                  messages.ERROR)
                return
        notice.save(update_fields=fields)
        self.log_change(request, notice, f"Publication decision: {before} to {decision}.")
        self.message_user(
            request, f"Announcement #{notice.pk} changed from {before} to {decision}.",
            messages.SUCCESS,
        )
