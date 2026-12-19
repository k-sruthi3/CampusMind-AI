"""Staff-only upload, extraction and review for CampusMind announcement PDFs."""
import logging
import re
from urllib.parse import urlsplit

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path, re_path, reverse
from django.utils.html import format_html

from .models import Announcement, AnnouncementDocument
from .pdf_intake import (
    EDITABLE_STATES, compare_fields, extract, original_name, read_pdf, upload_copy,
)

logger = logging.getLogger(__name__)


def _deny_direct_file(request, **kwargs):
    raise Http404


def document_media_guard():
    """Put this route before the development MEDIA_URL file server."""
    root = urlsplit(settings.MEDIA_URL or "/").path.strip("/")
    folder = AnnouncementDocument._meta.get_field("file").upload_to.strip("/")
    prefix = "/".join(filter(None, (root, folder)))
    # Django's URL reverser cannot normalize inline regex flags. Match literal
    # ASCII characters in either case for Windows deployments.
    pattern = "".join(
        f"[{c.lower()}{c.upper()}]" if c.isascii() and c.isalpha()
        else r"[/\\]+" if c == "/" else re.escape(c) for c in prefix
    )
    return re_path("^" + pattern + r"(?:[/\\]|$).*", _deny_direct_file)


def notice_label(notice):
    return f"#{notice.pk} · {notice.title} · {notice.get_status_display()} · {notice.data_origin}"


class PDFUploadForm(forms.ModelForm):
    class Meta:
        model = AnnouncementDocument
        fields = ("announcement", "file")
        widgets = {"file": forms.FileInput(attrs={"accept": ".pdf,application/pdf"})}
        help_texts = {
            "announcement": "Choose a draft or a notice pending review. Check the ID and origin.",
            "file": ("Use a text-based PDF up to 10 MB, 100 pages and 200,000 characters. "
                     "Save extracts the text without changing or publishing the announcement."),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "announcement" in self.fields:
            field = self.fields["announcement"]
            field.queryset = Announcement.objects.filter(status__in=EDITABLE_STATES).order_by("-pk")
            field.label_from_instance = notice_label

    def clean_file(self):
        upload = self.cleaned_data["file"]
        self.client_filename = original_name(upload.name)
        payload = read_pdf(upload)
        self.report = extract(payload)
        self.file_prefix, prepared = upload_copy(payload)
        return prepared

    def clean(self):
        cleaned = super().clean()
        notice = cleaned.get("announcement")
        if notice and cleaned.get("file"):
            # The Django admin wraps changeform POSTs in a transaction.
            current = Announcement.objects.select_for_update().filter(pk=notice.pk).first()
            if not current or current.status not in EDITABLE_STATES:
                raise ValidationError("This announcement is no longer open for uploads.")
            folder = AnnouncementDocument._meta.get_field("file").upload_to.rstrip("/") + "/"
            if AnnouncementDocument.objects.filter(
                announcement=current, file__startswith=folder + self.file_prefix
            ).exists():
                self.add_error("file", "This PDF is already attached to this announcement.")
            cleaned["announcement"] = current
        return cleaned


class AnnouncementDocumentAdmin(admin.ModelAdmin):
    form = PDFUploadForm
    list_display = ("id", "original_filename", "notice", "processing_status", "characters", "uploaded_at")
    list_display_links = ("id", "original_filename")
    list_select_related = ("announcement",)
    search_fields = ("original_filename", "announcement__title", "=announcement__id")
    list_filter = ("processing_status", "announcement__data_origin", "announcement__status")
    ordering = ("-uploaded_at", "-pk")
    actions = ("reprocess",)
    list_per_page = 25

    def has_view_permission(self, request, obj=None):
        user = request.user
        return super().has_view_permission(request, obj) and (
            user.has_perm("announcements.view_announcement")
            or user.has_perm("announcements.change_announcement")
        )

    def has_add_permission(self, request):
        return (super().has_add_permission(request) and self.has_view_permission(request)
                and request.user.has_perm("announcements.change_announcement"))

    def has_change_permission(self, request, obj=None):
        # Existing files and machine results are read-only in the normal form.
        return (obj is None and super().has_change_permission(request)
                and self.has_view_permission(request)
                and request.user.has_perm("announcements.change_announcement"))

    def has_delete_permission(self, request, obj=None):
        return (super().has_delete_permission(request, obj)
                and self.has_view_permission(request, obj)
                and request.user.has_perm("announcements.change_announcement")
                and (obj is None or obj.announcement.status in EDITABLE_STATES))

    def get_actions(self, request):
        actions = super().get_actions(request)
        # Individual delete confirmation respects the linked notice's status.
        actions.pop("delete_selected", None)
        return actions

    def get_fields(self, request, obj=None):
        if obj is None:
            return ("announcement", "file")
        return ("notice", "original_filename", "processing_status", "uploaded_at",
                "characters", "document_tools", "text_preview")

    def get_readonly_fields(self, request, obj=None):
        return self.get_fields(request, obj) if obj is not None else ()

    @admin.display(description="Announcement", ordering="announcement__title")
    def notice(self, obj):
        return notice_label(obj.announcement)

    @admin.display(description="Characters")
    def characters(self, obj):
        return len(obj.extracted_text or "")

    @admin.display(description="Extracted text")
    def text_preview(self, obj):
        return format_html(
            '<pre style="white-space:pre-wrap;overflow-wrap:anywhere;max-height:34rem;overflow:auto">{}</pre>',
            obj.extracted_text or "No text available.",
        )

    def _url(self, suffix, pk):
        return reverse(f"admin:announcements_announcementdocument_{suffix}",
                       args=[pk], current_app=self.admin_site.name)

    @admin.display(description="Document tools")
    def document_tools(self, obj):
        link = format_html('<a href="{}">Download original PDF</a>', self._url("download", obj.pk))
        if obj.processing_status != "processed" or not obj.extracted_text:
            return format_html("{} · Only successfully processed text can be compared.", link)
        return format_html(
            '<a href="{}">Compare extracted fields</a> &nbsp; · &nbsp; {}',
            self._url("compare", obj.pk), link,
        )

    def save_model(self, request, obj, form, change):
        if change:
            raise PermissionDenied
        obj.original_filename = form.client_filename
        obj.processing_status = "processed"
        obj.extracted_text = form.report.text
        try:
            super().save_model(request, obj, form, change)
        except Exception:
            if obj.file and obj.file._committed:
                try:
                    obj.file.storage.delete(obj.file.name)
                except Exception:
                    logger.exception("Could not clean up an incomplete document upload")
            raise
        pages = form.report.pages
        self.message_user(
            request, f"PDF processed. {pages} page{'s' if pages != 1 else ''}, "
                     f"{len(obj.extracted_text):,} characters. Announcement unchanged.",
            messages.SUCCESS,
        )

    def response_add(self, request, obj, post_url_continue=None):
        if "_addanother" in request.POST or "_popup" in request.POST:
            return super().response_add(request, obj, post_url_continue)
        return redirect(self._url("change", obj.pk))

    def get_urls(self):
        custom = [
            path("<int:object_id>/compare/", self.admin_site.admin_view(self.compare_view),
                 name="announcements_announcementdocument_compare"),
            path("<int:object_id>/download/", self.admin_site.admin_view(self.download_view),
                 name="announcements_announcementdocument_download"),
        ]
        return custom + super().get_urls()

    def _view_document(self, request, object_id):
        if request.method not in ("GET", "HEAD"):
            raise PermissionDenied
        obj = self.get_object(request, object_id)
        if not obj or not self.has_view_permission(request, obj):
            raise Http404
        return obj

    def download_view(self, request, object_id):
        obj = self._view_document(request, object_id)
        try:
            stream = obj.file.open("rb")
        except (OSError, ValueError) as exc:
            raise Http404 from exc
        response = FileResponse(stream, content_type="application/pdf", as_attachment=True,
                                filename=obj.original_filename or f"announcement-{obj.pk}.pdf")
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response

    def compare_view(self, request, object_id):
        obj = self._view_document(request, object_id)
        if obj.processing_status != "processed" or not obj.extracted_text:
            raise Http404
        try:
            rows = compare_fields(obj)
        except Exception:
            logger.exception("Could not suggest fields for announcement document #%s", obj.pk)
            self.message_user(request, "Field comparison is unavailable. The saved PDF text is intact. "
                              "Check the server log and the information extractor.", messages.ERROR)
            return redirect(self._url("change", obj.pk))
        request.current_app = self.admin_site.name
        return TemplateResponse(request, "admin/announcements/announcementdocument/compare.html", {
            **self.admin_site.each_context(request), "opts": self.model._meta,
            "title": "Compare extracted fields", "rows": rows, "document": obj,
            "notice": self.notice(obj), "document_url": self._url("change", obj.pk),
        })

    @admin.action(description="Re-extract text from one PDF", permissions=["change"])
    @transaction.atomic
    def reprocess(self, request, queryset):
        if request.method != "POST" or not self.has_change_permission(request):
            raise PermissionDenied
        ids = list(queryset.values_list("pk", flat=True)[:2])
        if len(ids) != 1:
            self.message_user(request, "Select exactly one PDF.", messages.WARNING)
            return
        obj = (AnnouncementDocument.objects.select_for_update()
               .select_related("announcement").get(pk=ids[0]))
        if obj.announcement.status not in EDITABLE_STATES:
            self.message_user(request, "Return the notice to review before reprocessing.", messages.WARNING)
            return
        try:
            with obj.file.open("rb") as handle:
                result = extract(read_pdf(handle))
        except (OSError, ValueError, ValidationError) as exc:
            obj.processing_status = "failed"
            obj.save(update_fields=["processing_status"])
            reason = exc.messages[0] if isinstance(exc, ValidationError) else "The file could not be opened."
            self.log_change(request, obj, "PDF re-extraction failed. Previous text retained.")
            self.message_user(request, f"{reason} Previous text retained for review.", messages.ERROR)
            return
        obj.extracted_text = result.text
        obj.processing_status = "processed"
        obj.save(update_fields=["extracted_text", "processing_status"])
        self.log_change(request, obj, "Re-extracted text from the attached PDF.")
        self.message_user(request, "PDF reprocessed. Announcement unchanged.", messages.SUCCESS)
