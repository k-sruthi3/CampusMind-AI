"""Django Admin tests with deterministic vectors. No model downloads needed."""
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import numpy as np
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from .models import Announcement, AnnouncementRelationship


def _vectors(texts):
    # Same title and description -> identical vector. Other texts are orthogonal.
    keys = list(dict.fromkeys(texts))
    return np.eye(len(keys), dtype=np.float32)[[keys.index(t) for t in texts]]


class RelationshipScanTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = get_user_model().objects.create(
            username="scan-test-admin", is_staff=True, is_superuser=True
        )

    def setUp(self):
        self.client.force_login(self.staff)
        self.url = reverse("admin:announcements_announcement_changelist")
        vectors = patch("src.semantic_detector.generate_embeddings", side_effect=_vectors)
        self.embed = vectors.start()
        self.addCleanup(vectors.stop)

    def notice(self, **kwargs):
        data = dict(
            title="Example placement drive", description="Applications invited.",
            source="Synthetic test", status="review", category="Placement",
            data_origin="synthetic",
        )
        return Announcement.objects.create(**{**data, **kwargs})

    def scan(self, *notices):
        response = self.client.post(self.url, {
            "action": "scan_selected",
            "_selected_action": [n.pk for n in notices],
            "index": "0",
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        return response

    def test_five_distinct_notices_check_ten_pairs_without_creating_flags(self):
        notices = [self.notice(title=f"Example {i}") for i in range(5)]
        response = self.scan(*notices)
        self.assertContains(response, "Compared 10 pairs across 5 announcements. Flagged 0.")
        self.assertEqual(AnnouncementRelationship.objects.count(), 0)
        self.assertEqual(self.embed.call_count, 1)

    def test_duplicate_is_ordered_and_a_rerun_does_not_duplicate_the_record(self):
        a, b = self.notice(), self.notice(status="published")
        self.scan(b, a)
        response = self.scan(a, b)
        self.assertContains(response, "Flagged 1. Created 0, updated 0.")
        item = AnnouncementRelationship.objects.get()
        self.assertEqual((item.first_announcement_id, item.second_announcement_id), (a.pk, b.pk))
        self.assertEqual(item.relationship_type, "Potential duplicate")
        self.assertEqual(item.review_status, "pending")
        self.assertEqual(item.changes, [])
        self.assertEqual(item.similarity_score, 1.0)
        a.refresh_from_db()
        b.refresh_from_db()
        self.assertEqual((a.status, b.status), ("review", "published"))
        self.assertEqual(a.category, "Placement")

    def test_verified_deadline_change_uses_publication_dates_even_at_low_similarity(self):
        newer = self.notice(event_id="DRIVE-1", title="Revised notice",
                            published_date=date(2026, 12, 18),
                            application_deadline=date(2026, 12, 28))
        older = self.notice(event_id="DRIVE-1", published_date=date(2026, 12, 10),
                            application_deadline=date(2026, 12, 20))
        self.scan(newer, older)
        item = AnnouncementRelationship.objects.get()
        self.assertEqual(item.similarity_score, 0.0)
        self.assertEqual(item.relationship_type, "Potential deadline update")
        self.assertEqual(item.changes[0]["change_type"], "Possible deadline extension")
        self.assertEqual(item.changes[0]["first_value"], "2026-12-28")

    def test_separate_verified_events_are_skipped(self):
        self.scan(self.notice(event_id="A"), self.notice(event_id="B"))
        self.assertFalse(AnnouncementRelationship.objects.exists())

    def test_drafts_archived_and_unselected_notices_are_skipped(self):
        self.notice()
        response = self.scan(self.notice(), self.notice(status="draft"), self.notice(status="archived"))
        self.assertContains(response, "Select at least two editable")
        self.assertFalse(AnnouncementRelationship.objects.exists())
        self.embed.assert_not_called()

    def test_updates_pending_but_keeps_review_decisions_and_evidence(self):
        a = self.notice(event_id="A", minimum_cgpa=Decimal("7.00"))
        b = self.notice(event_id="A")
        self.scan(a, b)
        b.minimum_cgpa = Decimal("8.00")
        b.save()
        self.scan(a, b)
        item = AnnouncementRelationship.objects.get()
        self.assertEqual(item.relationship_type, "Potential contradiction")
        self.assertEqual(Decimal(item.changes[0]["second_value"]), Decimal("8.00"))
        for status in ("confirmed", "dismissed"):
            item.review_status = status
            item.save()
            b.minimum_cgpa = Decimal("9.00")
            b.save()
            response = self.scan(a, b)
            self.assertContains(response, "Prior decisions kept for 1 flagged pairs")
            item.refresh_from_db()
            self.assertEqual(item.review_status, status)
            self.assertEqual(Decimal(item.changes[0]["second_value"]), Decimal("8.00"))

    def test_stale_pending_flag_is_reported_without_deleting_history(self):
        a, b = self.notice(), self.notice()
        self.scan(a, b)
        b.title = "Another event"
        b.save()
        response = self.scan(a, b)
        self.assertContains(response, "older pending flags no longer matched")
        self.assertEqual(AnnouncementRelationship.objects.get().review_status, "pending")

    def test_no_save_if_notice_was_edited_mid_scan(self):
        a, b = self.notice(), self.notice()

        def edit_during_inference(texts):
            Announcement.objects.filter(pk=a.pk).update(title="Edited while scanning")
            return _vectors(texts)

        self.embed.side_effect = edit_during_inference
        response = self.scan(a, b)
        self.assertContains(response, "selection changed during the scan")
        self.assertFalse(AnnouncementRelationship.objects.exists())

    def test_staff_need_relationship_permissions(self):
        user = get_user_model().objects.create(username="limited-editor", is_staff=True)
        user.user_permissions.add(Permission.objects.get(
            codename="change_announcement", content_type__app_label="announcements"
        ))
        self.client.force_login(user)
        response = self.scan(self.notice(), self.notice())
        self.assertContains(response, "You need permission")
        self.embed.assert_not_called()
        self.assertFalse(AnnouncementRelationship.objects.exists())

    def test_relationship_admin_displays_the_evidence_and_allows_review(self):
        self.scan(self.notice(), self.notice())
        item = AnnouncementRelationship.objects.get()
        url = reverse("admin:announcements_announcementrelationship_change", args=[item.pk])
        page = self.client.get(url)
        self.assertContains(page, "Potential duplicate")
        self.assertNotContains(page, 'name="relationship_type"')
        response = self.client.post(url, {
            "review_status": "dismissed", "relationship_type": "Wrong", "_save": "Save",
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.review_status, "dismissed")
        self.assertEqual(item.relationship_type, "Potential duplicate")
