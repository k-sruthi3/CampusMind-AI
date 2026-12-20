"""Run with --settings=config.relationship_test_settings. Uses disposable storage."""
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Announcement, AnnouncementDocument
from .pdf_intake import MAX_BYTES, extract, original_name


def path(name, obj=None):
    return reverse("admin:announcements_announcementdocument_" + name,
                   args=[obj.pk] if obj else [])


def digital_pdf(pages, encrypted=False):
    with pymupdf.open() as document:
        for text in pages:
            page = document.new_page()
            if text:
                page.insert_text((50, 70), text)
        if encrypted:
            return document.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256,
                                    owner_pw="test-owner", user_pw="test-reader")
        return document.tobytes()


@override_settings(DEBUG=False)
class DocumentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.admin = users.create(username="cm-pdf-admin", is_staff=True, is_superuser=True)
        cls.student = users.create(username="cm-pdf-student")
        cls.viewer = users.create(username="cm-pdf-viewer", is_staff=True)
        cls.notice = cls.make_notice()
        cls.sample = (Path(__file__).resolve().parent.parent / "data" / "sample" /
                      "CampusMind-Python-Internship.pdf").read_bytes()

    @classmethod
    def make_notice(cls, **values):
        initial = dict(
            title="Python Internship", description="Synthetic internship notice.",
            category="Internship", source="CampusMind test", status="review",
            data_origin="synthetic", created_by=cls.admin, published_date=timezone.localdate(),
        )
        return Announcement.objects.create(**{**initial, **values})

    def setUp(self):
        storage = TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        self.root = Path(storage.name)
        override = override_settings(MEDIA_ROOT=storage.name)
        override.enable()
        self.addCleanup(override.disable)
        self.client.force_login(self.admin)
        self.add = path("add")
        self.list_url = path("changelist")

    def post(self, data=None, name="Internship.pdf", notice=None, **extra):
        upload = SimpleUploadedFile(name, self.sample if data is None else data, "application/pdf")
        return self.client.post(self.add, {
            "announcement": (notice or self.notice).pk, "file": upload, "_save": "Save", **extra,
        })

    def stored(self):
        response = self.post()
        self.assertEqual(response.status_code, 302, "The sample PDF should be accepted.")
        return AnnouncementDocument.objects.get()

    def reprocess(self, obj):
        return self.client.post(self.list_url, {
            "_selected_action": [obj.pk], "index": "0", "action": "reprocess",
        }, follow=True)

    def test_sample_uses_both_pages_of_local_pdf_processor(self):
        result = extract(self.sample)
        self.assertEqual(result.pages, 2)
        self.assertIn("25 January 2027", result.text)
        self.assertIn("7.50", result.text)
        self.assertIn("CSE, IT, ECE", result.text)

    def test_original_name_strips_paths_and_preserves_extension(self):
        self.assertEqual(original_name(r"C:\docs\Sample.pdf"), "Sample.pdf")
        self.assertEqual(original_name("a.PDF"), "a.PDF")
        self.assertLessEqual(len(original_name("b" * 300 + ".pdf")), 255)

    def test_add_options_identify_status_and_omit_locked_notices(self):
        draft = self.make_notice(status="draft")
        published = self.make_notice(status="published", data_origin="real", title="Locked public notice")
        archived = self.make_notice(status="archived", title="Hidden archive")
        response = self.client.get(self.add)
        self.assertContains(response, f"#{draft.pk} · Python Internship")
        for hidden in (published, archived):
            self.assertNotContains(response, hidden.title)
            self.assertEqual(self.post(notice=hidden).status_code, 200)
        self.assertFalse(AnnouncementDocument.objects.exists())

    def test_success_links_file_and_never_edits_the_notice(self):
        original = Announcement.objects.filter(pk=self.notice.pk).values().get()
        response = self.post(extracted_text="forged", original_filename="forged.pdf", processing_status="failed")
        obj = AnnouncementDocument.objects.get()
        self.assertRedirects(response, path("change", obj))
        self.assertEqual(obj.announcement_id, self.notice.pk)
        self.assertEqual(obj.original_filename, "Internship.pdf")
        self.assertEqual(obj.processing_status, "processed")
        self.assertIn("7.50", obj.extracted_text)
        self.assertNotIn("forged", obj.extracted_text)
        self.assertTrue(obj.file.name.startswith("announcement_documents/"))
        self.assertNotIn("Internship", obj.file.name)
        self.assertEqual(original, Announcement.objects.filter(pk=self.notice.pk).values().get())
        self.assertEqual(len(list(self.root.rglob("*.pdf"))), 1)

    def test_upload_to_a_draft(self):
        draft = self.make_notice(status="draft")
        self.assertEqual(self.post(notice=draft).status_code, 302)
        self.assertEqual(AnnouncementDocument.objects.get().announcement_id, draft.pk)
        draft.refresh_from_db()
        self.assertEqual(draft.status, "draft")

    def test_duplicate_bytes_rejected_even_after_rename(self):
        self.stored()
        self.assertContains(self.post(name="different.pdf"), "already attached")
        self.assertEqual(AnnouncementDocument.objects.count(), 1)
        self.assertEqual(len(list(self.root.rglob("*.pdf"))), 1)

    def test_identical_pdf_can_belong_to_another_notice(self):
        first = self.stored()
        other = self.make_notice()
        self.assertEqual(self.post(notice=other).status_code, 302)
        second = AnnouncementDocument.objects.get(announcement=other)
        self.assertNotEqual(first.file.name, second.file.name)

    def test_empty_misnamed_and_malformed_files_do_not_persist(self):
        for data, name in [(b"", "empty.pdf"), (b"wrong", "fake.pdf"),
                           (self.sample, "document.txt"), (b"%PDF-abc", "broken.pdf")]:
            response = self.post(data, name)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context["adminform"].form.errors)
        self.assertFalse(AnnouncementDocument.objects.exists())
        self.assertFalse(list(self.root.rglob("*.pdf")))

    def test_size_limit_is_enforced_before_parsing(self):
        with patch("announcements.document_admin.extract") as reader:
            response = self.post(b"%PDF-" + b"x" * MAX_BYTES)
        self.assertContains(response, "10 MB or less")
        reader.assert_not_called()
        self.assertFalse(AnnouncementDocument.objects.exists())

    def test_encrypted_pdf_is_rejected(self):
        data = digital_pdf(["Private sample"], encrypted=True)
        self.assertEqual(self.post(data).status_code, 200)
        self.assertFalse(AnnouncementDocument.objects.exists())

    def test_blank_and_partial_documents_need_review(self):
        for pages in ([""], ["Page one", ""]):
            response = self.post(digital_pdf(pages))
            self.assertContains(response, "OCR")
        self.assertFalse(AnnouncementDocument.objects.exists())

    def test_page_limit_is_enforced(self):
        self.assertEqual(self.post(digital_pdf(["One"] * 101)).status_code, 200)
        self.assertFalse(AnnouncementDocument.objects.exists())

    def test_character_limit_is_enforced_even_for_unexpected_processor_output(self):
        with patch("src.pdf_processor.extract_pdf_text", return_value={
            "page_count":1, "extracted_text":"A" * 200001,
        }):
            with self.assertRaises(ValidationError):
                extract(self.sample)

    def test_csrf_required(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        response = client.post(self.add, {
            "announcement":self.notice.pk,
            "file":SimpleUploadedFile("notice.pdf", self.sample, "application/pdf"),
        })
        self.assertEqual(response.status_code, 403)
        self.assertFalse(AnnouncementDocument.objects.exists())

    def test_nonstaff_cannot_read_download_compare_or_upload(self):
        obj = self.stored()
        self.client.force_login(self.student)
        for url in (self.list_url, self.add, path("change", obj), path("compare", obj), path("download", obj)):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertIn("next=", response.url)
        self.assertEqual(self.post().status_code, 302)
        self.assertEqual(AnnouncementDocument.objects.count(), 1)
        self.assertNotContains(self.client.get(reverse("student_announcements:list")), "Internship.pdf")

    def test_staff_without_permissions_are_denied(self):
        obj = self.stored()
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(self.add).status_code, 403)
        self.assertEqual(self.client.get(path("download",obj)).status_code, 404)
        self.assertEqual(self.client.get(path("compare",obj)).status_code, 404)

    def test_read_only_reviewer_can_inspect_but_not_add(self):
        obj = self.stored()
        self.viewer.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="announcements",
            codename__in=["view_announcement", "view_announcementdocument"]))
        self.client.force_login(self.viewer)
        self.assertContains(self.client.get(path("change", obj)), "Compare extracted fields")
        self.assertEqual(self.client.get(self.add).status_code, 403)
        self.assertEqual(self.client.post(path("change", obj), {"extracted_text":"fake"}).status_code, 403)

    def test_download_requires_admin_route_and_keeps_original_filename(self):
        obj = self.stored()
        response = self.client.get(path("download", obj))
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("Internship.pdf", response["Content-Disposition"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(b"".join(response.streaming_content), self.sample)
        self.assertTrue(response.closed)
        self.client.logout()
        self.assertEqual(self.client.get(obj.file.url).status_code, 404)

    def test_text_and_suggestions_are_html_escaped(self):
        obj = self.stored()
        obj.extracted_text = "<script>unsafe()</script>"
        obj.save(update_fields=["extracted_text"])
        response = self.client.get(path("change", obj))
        self.assertContains(response, "&lt;script&gt;unsafe()&lt;/script&gt;")
        self.assertNotContains(response, "<script>unsafe()")
        self.assertNotContains(response, obj.file.url)

    def test_compare_does_not_apply_values_or_publish(self):
        obj = self.stored()
        Announcement.objects.filter(pk=self.notice.pk).update(minimum_cgpa=Decimal("8.50"))
        before = Announcement.objects.filter(pk=self.notice.pk).values().get()
        with patch("announcements.document_admin.compare_fields",return_value=[
            {"label":"Minimum CGPA","original":"8.5","candidate":"7.5","state":"Check difference"}
        ]):
            response = self.client.get(path("compare", obj))
        self.assertContains(response, "Check difference")
        self.assertContains(response, "7.5")
        self.assertEqual(before, Announcement.objects.filter(pk=self.notice.pk).values().get())

    def test_local_information_extractor_integration(self):
        obj = self.stored()
        response = self.client.get(path("compare", obj))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["rows"]), 9)
        self.assertTrue(any(row["candidate"] for row in response.context["rows"]))
        self.assertEqual(self.client.post(path("compare", obj)).status_code, 403)

    def test_reprocessing_recovers_text_and_leaves_parent_unchanged(self):
        obj = self.stored()
        AnnouncementDocument.objects.filter(pk=obj.pk).update(processing_status="pending",extracted_text="")
        self.assertContains(self.reprocess(obj), "PDF reprocessed")
        obj.refresh_from_db()
        self.assertEqual(obj.processing_status, "processed")
        self.assertIn("7.50",obj.extracted_text)
        self.notice.refresh_from_db()
        self.assertEqual(self.notice.status,"review")

    def test_missing_file_retains_old_text_and_marks_failed(self):
        obj = self.stored()
        previous = obj.extracted_text
        obj.file.storage.delete(obj.file.name)
        self.assertContains(self.reprocess(obj), "Previous text retained")
        obj.refresh_from_db()
        self.assertEqual(obj.processing_status, "failed")
        self.assertEqual(obj.extracted_text, previous)
        self.assertEqual(self.client.get(path("compare", obj)).status_code, 404)
        self.assertEqual(self.client.get(path("download", obj)).status_code, 404)

    def test_reprocessing_does_not_modify_published_or_archived_documents(self):
        obj = self.stored()
        for state in ("published", "archived"):
            Announcement.objects.filter(pk=obj.announcement_id).update(status=state)
            with patch("announcements.document_admin.extract") as reader:
                self.assertContains(self.reprocess(obj), "Return the notice to review")
                reader.assert_not_called()
