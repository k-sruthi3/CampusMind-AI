"""Private inbox, reminder dates and local preview. Only the Django test database is used."""
from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import StudentProfile
from .models import Announcement, Bookmark, Notification


@override_settings(DEBUG=False)
class NotificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.student = users.create(username="cm-notice-user")
        cls.peer = users.create(username="cm-notice-other")
        cls.staff = users.create(username="cm-notice-staff", is_staff=True, is_superuser=True)
        cls.today = date(2026, 12, 30)

    def setUp(self):
        self.client.force_login(self.student)
        clock = patch("announcements.student_notifications.timezone.localdate", return_value=self.today)
        self.localdate = clock.start()
        self.addCleanup(clock.stop)
        self.url = reverse("student_announcements:notifications")
        self.demo = reverse("student_announcements:notifications_demo")
        self.dashboard = reverse("accounts:dashboard")

    def notice(self, days=None, saved=False, **changes):
        data = dict(title="Student placement drive", description="Temporary test notice",
                    category="Placement", status="published", data_origin="real",
                    source="Placement office", published_date=self.today,
                    application_deadline=None if days is None else self.today + timedelta(days=days))
        item = Announcement.objects.create(**{**data, **changes})
        if saved:
            Bookmark.objects.create(user=self.student, announcement=item)
        return item

    def prefer(self, *names):
        StudentProfile.objects.update_or_create(
            user=self.student, defaults={"preferred_categories": list(names)}
        )

    def cards(self):
        page = self.client.get(self.url)
        self.assertEqual(page.status_code, 200)
        return page.context["cards"]

    def test_authentication_and_cache(self):
        self.assertIn("no-store", self.client.get(self.url)["Cache-Control"])
        self.assertEqual(self.client.delete(self.url).status_code, 405)
        self.client.logout()
        for url in (self.url, self.demo):
            self.assertEqual(self.client.get(url).status_code, 302)
            self.assertEqual(self.client.post(url, {"read": "bad"}).status_code, 302)

    def test_csrf_required_and_get_never_marks_read(self):
        self.notice(1, saved=True)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.student)
        page = client.get(self.url)
        self.assertContains(page, "csrfmiddlewaretoken")
        key = page.context["cards"][0]["key"]
        self.assertEqual(client.post(self.url, {"read": key}).status_code, 403)
        self.assertContains(client.get(self.url, {"read": key}), "1 unread")
        self.assertFalse(Notification.objects.exists())

    def test_board_visibility_and_empty_state(self):
        self.prefer("Placement")
        for fields in ({"status": "draft"}, {"status": "review"}, {"status": "archived"},
                       {"data_origin": "synthetic"}, {"data_origin": "unknown"},
                       {"published_date": None}, {"published_date": self.today + timedelta(days=1)}):
            self.notice(0, saved=True, **fields)
        response = self.client.get(self.url, {"preview": "1", "demo": "1"})
        self.assertContains(response, "No notifications yet")
        self.assertNotContains(response, "Student placement drive")
        self.assertNotContains(response, self.demo)
        self.assertEqual(response.context["unread"], 0)

    def test_seven_calendar_days_and_order_without_profile(self):
        StudentProfile.objects.filter(user=self.student).delete()
        records = {d: self.notice(d, saved=True) for d in (6, 7, 1, 0, -1, None)}
        self.notice(0, saved=False)
        cards = self.cards()
        self.assertEqual([c["item"].pk for c in cards], [records[d].pk for d in (0, 1, 6)])
        self.assertEqual([c["label"] for c in cards], ["Due today", "Due tomorrow", "Due soon"])
        self.assertFalse(StudentProfile.objects.filter(user=self.student).exists())

    def test_recent_category_changes_and_expiry(self):
        self.prefer("Placement")
        current = self.notice()
        older = self.notice(20, published_date=self.today - timedelta(days=6))
        self.notice(published_date=self.today - timedelta(days=7))
        self.notice(-1)
        other = self.notice(category="Scholarship")
        self.assertEqual([c["item"].pk for c in self.cards()], [current.pk, older.pk])
        self.prefer("Scholarship")
        self.assertEqual([c["item"].pk for c in self.cards()], [other.pk])
        self.localdate.return_value += timedelta(days=7)
        self.assertEqual(self.cards(), [])

    def test_saved_deadline_wins_and_title_links_to_board(self):
        self.prefer("Placement")
        item = self.notice(1, saved=True, title="<b>Important</b>")
        page = self.client.get(self.url)
        self.assertEqual(len(page.context["cards"]), 1)
        self.assertContains(page, "Due tomorrow")
        self.assertNotContains(page, "<b>Important</b>")
        self.assertContains(page, reverse("student_announcements:detail", args=[item.pk]))
        self.assertFalse(Notification.objects.exists())

    def test_read_button_and_dashboard_are_idempotent(self):
        self.notice(3, saved=True)
        dashboard = self.client.get(self.dashboard)
        self.assertContains(dashboard, self.url)
        self.assertContains(dashboard, "Notifications · 1 unread")
        self.assertContains(dashboard, reverse("student_announcements:chat"))
        key = self.cards()[0]["key"]
        for _ in range(2):
            self.assertRedirects(self.client.post(self.url, {"read": key}), self.url)
        self.assertContains(self.client.get(self.dashboard), "Notifications · 0 unread")
        self.assertTrue(self.cards()[0]["read"])
        receipt = Notification.objects.get()
        self.assertTrue(receipt.is_read)
        self.assertEqual((receipt.user, receipt.notification_type), (self.student, "deadline"))

    def test_other_users_cannot_read_or_change_my_status(self):
        item = self.notice(1, saved=True)
        key = self.cards()[0]["key"]
        self.client.force_login(self.peer)
        self.assertEqual(self.cards(), [])
        self.assertEqual(self.client.post(self.url, {"read": key, "user": self.student.pk}).status_code, 404)
        Bookmark.objects.create(user=self.peer, announcement=item)
        self.client.post(self.url, {"read": key, "user": self.student.pk})
        self.assertEqual(Notification.objects.get().user, self.peer)
        self.client.force_login(self.student)
        self.assertFalse(self.cards()[0]["read"])

    def test_read_reminders_return_tomorrow_and_today_then_expire(self):
        self.notice(6, saved=True)
        for elapsed, label in ((0, "Due soon"), (5, "Due tomorrow"), (6, "Due today")):
            self.localdate.return_value = self.today + timedelta(days=elapsed)
            card = self.cards()[0]
            self.assertFalse(card["read"])
            self.assertEqual(card["label"], label)
            self.client.post(self.url, {"read": card["key"]})
            self.assertTrue(self.cards()[0]["read"])
            if elapsed == 0:
                self.localdate.return_value += timedelta(days=4)
                self.assertTrue(self.cards()[0]["read"])
        self.localdate.return_value += timedelta(days=1)
        self.assertEqual(self.cards(), [])

    def test_changed_deadline_cannot_be_cleared_by_stale_post(self):
        item = self.notice(3, saved=True)
        old_key = self.cards()[0]["key"]
        self.client.post(self.url, {"read": old_key})
        item.application_deadline += timedelta(days=1)
        item.save()
        self.assertEqual(self.client.post(self.url, {"read": old_key}).status_code, 404)
        self.assertFalse(self.cards()[0]["read"])
        self.assertEqual(Notification.objects.count(), 1)

    def test_remove_bookmark_archive_and_delete(self):
        item = self.notice(1, saved=True)
        self.client.post(self.url, {"read": self.cards()[0]["key"]})
        Bookmark.objects.filter(user=self.student).delete()
        self.assertEqual(self.cards(), [])
        self.prefer("Placement")
        self.assertEqual(self.cards()[0]["kind"], "update")
        item.status = "archived"
        item.save()
        self.assertEqual(self.cards(), [])
        item.delete()
        self.assertEqual(self.cards(), [])

    def test_demo_unavailable_in_production(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(self.demo).status_code, 404)
        self.assertEqual(self.client.post(self.demo, {"reset": "1"}).status_code, 404)

    @override_settings(DEBUG=True)
    def test_demo_permissions_and_session_only_reset(self):
        with self.assertLogs("django.request", level="WARNING"):
            for staff in (False, True):
                self.student.is_staff = staff
                self.student.save(update_fields=["is_staff"])
                self.assertEqual(self.client.get(self.demo).status_code, 404)
                self.assertEqual(self.client.post(self.demo, {"reset": "1"}).status_code, 404)
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(self.url), self.demo)
        page = self.client.get(self.demo)
        self.assertContains(page, "3 unread")
        self.assertContains(page, "Python Internship")
        key = page.context["cards"][0]["key"]
        response = self.client.post(self.demo, {"read": key}, follow=True)
        self.assertContains(response, "2 unread")
        self.assertEqual(self.cards(), [])
        self.assertContains(self.client.post(self.demo, {"reset": "1"}, follow=True), "3 unread")
        self.assertFalse(Announcement.objects.exists())
        self.assertFalse(Notification.objects.exists())
        self.assertFalse(Bookmark.objects.exists())
