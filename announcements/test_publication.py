"""Isolated Django admin tests. Run with config.relationship_test_settings."""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import numpy as np

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Announcement, AnnouncementRelationship


class PublicationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.reviewer = get_user_model().objects.create(
            username="publication-check", is_staff=True, is_superuser=True,
        )

    def setUp(self):
        self.client.force_login(self.reviewer)
        self.url = reverse("admin:announcements_announcement_changelist")

    def make_notice(self, **changes):
        # Isolated test fixture simulating a reviewed notice. Never publish a
        # synthetic example as a real notice in your application database.
        fields = dict(
            title="Test appointment", description="Test announcement text.",
            source="Test fixture", category="Placement", status="review",
            data_origin="real", created_by=self.reviewer,
        )
        return Announcement.objects.create(**{**fields, **changes})

    def flag(self, first, second, status="pending"):
        return AnnouncementRelationship.objects.create(
            first_announcement=first, second_announcement=second,
            relationship_type="Potential contradiction", similarity_score=0.98,
            review_status=status, changes=[{
                "field": "minimum_cgpa", "first_value": "7.50", "second_value": "8.50",
            }],
        )

    def preview(self, *notices):
        return self.client.post(self.url, {
            "index": "0", "action": "review_publication",
            "_selected_action": [n.pk for n in notices],
        }, follow=True)

    def decide(self, notice, decision, key=None, confirm="yes"):
        if key is None:
            key = self.preview(notice).context["review_key"]
        response = self.client.post(self.url, {
            "action": "review_publication", "_selected_action": notice.pk,
            "review_key": key, "decision": decision, "confirm": confirm,
        }, follow=True)
        notice.refresh_from_db()
        return response

    def test_preview_does_not_publish_and_requires_confirmation(self):
        notice = self.make_notice()
        page = self.preview(notice)
        self.assertContains(page, "Publish to students")
        self.decide(notice, "published", page.context["review_key"], confirm="")
        self.assertEqual(notice.status, "review")
        self.assertIsNone(notice.published_date)

    def test_valid_publication_sets_missing_date_and_records_reviewer(self):
        notice = self.make_notice(application_deadline=timezone.localdate())
        response = self.decide(notice, "published")
        self.assertContains(response, "changed from review to published")
        self.assertEqual(notice.status, "published")
        self.assertEqual(notice.published_date, timezone.localdate())
        self.assertTrue(LogEntry.objects.filter(
            user=self.reviewer, object_id=str(notice.pk), change_message__contains="to published"
        ).exists())

    def test_preserves_existing_date_and_manual_category(self):
        earlier = timezone.localdate() - timedelta(days=2)
        notice = self.make_notice(published_date=earlier, predicted_category="Workshop")
        self.decide(notice, "published")
        self.assertEqual(notice.status, "published")
        self.assertEqual(notice.published_date, earlier)
        self.assertEqual(notice.category, "Placement")

    def test_synthetic_and_unknown_never_offer_publication(self):
        for origin in ["synthetic", "unknown"]:
            with self.subTest(origin=origin):
                notice = self.make_notice(data_origin=origin)
                preview = self.preview(notice)
                self.assertContains(preview, "Publication blocked")
                self.assertNotContains(preview, "Publish to students")
                self.decide(notice, "published", preview.context["review_key"])
                self.assertEqual(notice.status, "review")

    def test_missing_fields_dates_and_draft_are_checked_on_server(self):
        for changes in [
            {"category": "", "predicted_category": "Placement"}, {"source": "  "},
            {"status": "draft"}, {"status": "archived"},
            {"published_date": timezone.localdate() + timedelta(days=1)},
            {"application_deadline": timezone.localdate() - timedelta(days=1)},
        ]:
            with self.subTest(changes=changes):
                notice = self.make_notice(**changes)
                self.decide(notice, "published")
                self.assertEqual(notice.status, changes.get("status", "review"))

    def test_campusmind_cgpa_fixture_and_both_sides_of_a_flag(self):
        first = self.make_notice(minimum_cgpa=Decimal("7.50"))
        second = self.make_notice(minimum_cgpa=Decimal("8.50"))
        self.flag(first, second)
        for notice in (first, second):
            preview = self.preview(notice)
            self.assertContains(preview, "7.50")
            self.assertContains(preview, "8.50")
            self.assertContains(preview, "blocks publication")
            self.decide(notice, "published", preview.context["review_key"])
            self.assertEqual(notice.status, "review")

    def test_confirmed_blocks_until_other_announcement_archived(self):
        a, b = self.make_notice(), self.make_notice()
        flag = self.flag(a, b, "confirmed")
        self.decide(a, "published")
        self.assertEqual(a.status, "review")
        self.decide(b, "archived")
        self.assertEqual(b.status, "archived")
        self.decide(a, "published")
        self.assertEqual(a.status, "published")
        flag.refresh_from_db()
        self.assertEqual(flag.review_status, "confirmed")

    def test_dismissed_flag_does_not_block(self):
        a, b = self.make_notice(), self.make_notice()
        self.flag(a, b, "dismissed")
        self.decide(a, "published")
        self.assertEqual(a.status, "published")

    def test_other_status_transitions_are_explicit_and_reversible(self):
        item = self.make_notice()
        for action in ["published", "review", "archived", "draft"]:
            self.decide(item, action)
            self.assertEqual(item.status, action)
        self.decide(item, "review")
        self.assertEqual(item.status, "draft")

    def test_changed_content_or_relationship_invalidates_open_review(self):
        a, b = self.make_notice(), self.make_notice()
        key = self.preview(a).context["review_key"]
        Announcement.objects.filter(pk=a.pk).update(description="Revised after preview.")
        response = self.decide(a, "published", key)
        self.assertContains(response, "Review expired")
        self.assertEqual(a.status, "review")
        key = self.preview(a).context["review_key"]
        self.flag(a, b)
        response = self.decide(a, "published", key)
        self.assertContains(response, "Review expired")
        self.assertEqual(a.status, "review")

    def test_bulk_selection_and_reusing_another_notices_confirmation_fail(self):
        a, b = self.make_notice(), self.make_notice()
        self.assertContains(self.preview(a, b), "Select exactly one announcement")
        key = self.preview(a).context["review_key"]
        self.decide(b, "published", key)
        self.assertFalse(Announcement.objects.filter(status="published").exists())

    def test_editor_without_relationship_access_cannot_confirm(self):
        notice = self.make_notice()
        editor = get_user_model().objects.create(username="edit-only", is_staff=True)
        editor.user_permissions.add(Permission.objects.get(
            codename="change_announcement", content_type__app_label="announcements"
        ))
        self.client.force_login(editor)
        self.assertContains(self.preview(notice), "permission to view announcement relationships")
        self.decide(notice, "published", key="bogus")
        self.assertEqual(notice.status, "review")

    def test_published_and_archived_are_read_only_and_synthetic_origin_is_locked(self):
        for status in ("published", "archived", "review"):
            notice = self.make_notice(status=status, data_origin="synthetic" if status=="review" else "real")
            url = reverse("admin:announcements_announcement_change", args=[notice.pk])
            page = self.client.get(url)
            self.assertEqual(page.status_code, 200)
            self.assertNotContains(page, 'name="data_origin"')
            self.assertNotContains(page, 'name="status"')
            if status == "review":
                self.assertContains(page, 'name="title"')
            else:
                self.assertNotContains(page, 'name="title"')
                self.assertNotContains(page, 'name="_save"')

    def test_three_test_notices_remain_unpublished_after_confirming_and_rescanning(self):
        items = [
            self.make_notice(
                title="TCS Software Developer Recruitment Test",
                description=f"Minimum CGPA: {cgpa}",
                minimum_cgpa=Decimal(cgpa), data_origin="synthetic",
                event_id="TCS-TEST-2027-001",
            ) for cgpa in ("7.50", "7.50", "8.50")
        ]
        scan_data = {
            "action": "scan_selected", "index": "0",
            "_selected_action": [row.pk for row in items],
        }
        # Fixed vectors make this an integration test of the admin and rules,
        # independent of the locally installed embedding weights.
        def vectors(texts):
            return np.array([[1.0, 0.0] for text in texts], dtype=np.float32)

        with patch("src.semantic_detector.generate_embeddings", side_effect=vectors):
            self.client.post(self.url, scan_data, follow=True)
            pairs = AnnouncementRelationship.objects.order_by(
                "first_announcement_id", "second_announcement_id"
            )
            self.assertEqual(list(pairs.values_list("relationship_type", flat=True)), [
                "Potential duplicate", "Potential contradiction", "Potential contradiction"
            ])
            for pair in pairs:
                url = reverse("admin:announcements_announcementrelationship_change", args=[pair.pk])
                self.client.post(url, {"review_status": "confirmed", "_save": "Save"}, follow=True)
            repeat = self.client.post(self.url, scan_data, follow=True)
            self.assertContains(repeat, "Prior decisions kept for 3 flagged pairs")
        self.assertEqual(pairs.filter(review_status="confirmed").count(), 3)
        page = self.preview(items[2])
        self.assertContains(page, "blocks publication", count=2)
        self.assertNotContains(page, "Publish to students")
        self.decide(items[2], "published", page.context["review_key"])
        self.assertEqual(Announcement.objects.filter(status="review").count(), 3)
