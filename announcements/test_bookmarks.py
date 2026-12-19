"""Run with --settings=config.relationship_test_settings for temporary SQLite data."""
from datetime import timedelta
from urllib.parse import parse_qs, urlencode, urlsplit

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Announcement, Bookmark


def url(name, item=None):
    args = [item.pk] if item is not None else []
    return reverse("student_announcements:" + name, args=args)


@override_settings(DEBUG=False)
class BookmarkTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.first = users.create(username="cm-bookmark-student-a")
        cls.second = users.create(username="cm-bookmark-student-b")
        cls.staff = users.create(username="cm-bookmark-staff", is_superuser=True, is_staff=True)
        cls.restricted = users.create(username="cm-bookmark-restricted", is_staff=True)
        cls.today = timezone.localdate()
        cls.live = cls.notice()
        cls.sample = cls.notice(title="Sample drive", data_origin="synthetic", status="review")

    @classmethod
    def notice(cls, **overrides):
        values = dict(
            title="Campus drive", description="A placement session", category="Placement",
            data_origin="real", status="published", published_date=cls.today,
            source="Career Centre", created_by=cls.staff,
        )
        return Announcement.objects.create(**{**values, **overrides})

    def setUp(self):
        self.client.force_login(self.first)

    def ids(self, response):
        self.assertEqual(response.status_code, 200)
        return [item.pk for item, link in response.context["links"]]

    def test_login_required_for_lists_and_actions(self):
        self.client.logout()
        for name in ("saved", "preview_saved"):
            self.assertIn("next=", self.client.get(url(name)).url)
        for name in ("save", "remove", "preview_save", "preview_remove"):
            response = self.client.post(url(name, self.live))
            self.assertEqual(response.status_code, 302)
            self.assertIn("next=", response.url)
        self.assertFalse(Bookmark.objects.exists())

    def test_all_mutations_require_post(self):
        for name in ("save", "remove", "preview_save", "preview_remove"):
            self.assertEqual(self.client.get(url(name, self.live)).status_code, 405)
        self.assertEqual(self.client.post(url("saved")).status_code, 405)
        self.assertFalse(Bookmark.objects.exists())

    def test_real_csrf_token_required_for_add_and_remove(self):
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.first)
        for name, count in (("save", 1), ("remove", 0)):
            page = browser.get(url("detail", self.live))
            path = url(name, self.live)
            self.assertContains(page, f'action="{path}"')
            self.assertEqual(browser.post(path).status_code, 403)
            self.assertEqual(Bookmark.objects.count(), 1-count)
            response = browser.post(path, {"csrfmiddlewaretoken": str(page.context["csrf_token"])})
            self.assertEqual(response.status_code, 302)
            self.assertEqual(Bookmark.objects.count(), count)

    def test_dashboard_and_empty_saved_page(self):
        self.assertContains(self.client.get(reverse("accounts:dashboard")), url("saved"))
        page = self.client.get(url("saved"))
        self.assertContains(page, "No saved announcements yet")
        self.assertIn("no-store", page["Cache-Control"])
        self.assertNotContains(page, url("preview_saved"))
        self.assertNotContains(page, self.live.title)

    def test_save_repeatedly_creates_one_row_and_updates_both_buttons(self):
        for _ in range(2):
            result = self.client.post(url("save", self.live), {"user": self.second.pk})
            self.assertRedirects(result, url("list"), fetch_redirect_response=False)
        row = Bookmark.objects.get()
        self.assertEqual((row.user, row.announcement), (self.first, self.live))
        self.assertEqual(self.ids(self.client.get(url("saved"))), [self.live.pk])
        for path in (url("list"), url("detail", self.live), url("saved")):
            self.assertContains(self.client.get(path), f'action="{url("remove", self.live)}"')

    def test_real_bookmark_survives_logout(self):
        self.client.post(url("save", self.live))
        self.client.logout()
        self.client.force_login(self.first)
        self.assertEqual(self.ids(self.client.get(url("saved"))), [self.live.pk])

    def test_each_account_sees_and_removes_only_its_own_bookmarks(self):
        self.client.post(url("save", self.live))
        self.client.force_login(self.second)
        self.assertEqual(self.ids(self.client.get(url("saved"), {"user": self.first.pk})), [])
        self.assertContains(self.client.get(url("list")), f'action="{url("save", self.live)}"')
        self.client.post(url("save", self.live))
        self.assertEqual(Bookmark.objects.count(), 2)
        for _ in range(2):
            self.client.post(url("remove", self.live), {"user": self.first.pk})
        self.assertEqual(Bookmark.objects.get().user, self.first)
        self.assertEqual(self.ids(self.client.get(url("saved"))), [])
        self.assertTrue(Announcement.objects.filter(pk=self.live.pk).exists())

    def test_cannot_save_or_probe_hidden_notices(self):
        hidden = [
            self.sample, self.notice(status="draft"), self.notice(status="review"),
            self.notice(status="archived"), self.notice(published_date=None),
            self.notice(published_date=self.today + timedelta(days=2)),
            self.notice(data_origin="unknown"), self.notice(data_origin="synthetic"),
        ]
        for item in hidden:
            for name in ("save", "remove"):
                self.assertEqual(self.client.post(url(name, item) + "?preview=1").status_code, 404)
        self.assertFalse(Bookmark.objects.exists())

    def test_saved_view_rechecks_visibility_and_counts(self):
        for changes in (
            {"status": "archived"}, {"data_origin": "synthetic"}, {"status": "review"},
            {"published_date": self.today + timedelta(days=1)}, {"published_date": None},
        ):
            item = self.notice(title="Withdrawn notice")
            self.client.post(url("save", item))
            Announcement.objects.filter(pk=item.pk).update(**changes)
            response = self.client.get(url("saved"))
            self.assertEqual(self.ids(response), [])
            self.assertEqual(response.context["categories"][0]["count"], 0)
            self.assertNotContains(response, item.title)
            self.assertEqual(self.client.get(url("detail", item) + "?from=saved").status_code, 404)

    def test_search_category_counts_and_deadlines_are_personal(self):
        item = self.notice(title="Python workshop", category="Workshop",
                           application_deadline=self.today)
        old = self.notice(title="Python internship", category="Internship",
                          application_deadline=self.today - timedelta(days=1))
        self.notice(title="Python project", category="Academic", application_deadline=self.today)
        for notice in (self.live, item, old):
            self.client.post(url("save", notice))
        response = self.client.get(url("saved"), {"q": "Python", "category": "Workshop"})
        self.assertEqual(self.ids(response), [item.pk])
        counts = {entry["label"]: entry["count"] for entry in response.context["categories"]}
        self.assertEqual((counts["All categories"], counts["Academic"]), (2, 0))
        self.assertEqual(self.ids(self.client.get(url("saved"), {"deadline": "week"})), [item.pk])
        self.assertEqual(self.ids(self.client.get(url("saved"), {"deadline": "past"})), [old.pk])

    def test_saved_page_two_and_back_preserve_filters_then_clamp_after_removal(self):
        for number in range(7):
            self.client.post(url("save", self.notice(title=f"R&D {number}")))
        params = {"q": "R&D", "category": "Placement", "page": "2", "sort": "oldest"}
        page = self.client.get(url("saved"), params)
        self.assertEqual(len(self.ids(page)), 1)
        item, link = page.context["links"][0]
        detail = self.client.get(link)
        self.assertContains(detail, "Back to saved announcements")
        back = urlsplit(detail.context["back_url"])
        self.assertEqual(back.path, url("saved"))
        self.assertEqual(parse_qs(back.query), {k: [v] for k, v in params.items()})
        result = self.client.post(url("remove", item) + "?" + urlencode(params),
                                  {"view": "detail", "origin": "saved"}, follow=True)
        self.assertEqual(result.request["PATH_INFO"], url("saved"))
        self.assertEqual(result.context["page"].number, 1)
        self.assertEqual(len(self.ids(result)), 6)

    def test_detail_action_keeps_filters_and_rejects_external_destinations(self):
        target = "https://example.org/outside/"
        for name in ("save", "remove"):
            response = self.client.post(url(name, self.live) + "?q=drive&next=//example.org/",
                                        {"view": "detail", "next": target, "origin": target})
            self.assertEqual(response.url, url("detail", self.live) + "?q=drive")
        response = self.client.post(url("save", self.live) + "?q=" + "x"*125,
                                    {"next": target, "view": target})
        self.assertEqual(response.url, url("list"))

    def test_preview_disabled_outside_debug(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(url("preview_saved")).status_code, 404)
        for name in ("preview_save", "preview_remove"):
            self.assertEqual(self.client.post(url(name, self.sample)).status_code, 404)

    @override_settings(DEBUG=True)
    def test_student_and_staff_without_permission_cannot_use_preview(self):
        for account in (self.first, self.restricted):
            self.client.force_login(account)
            with self.assertLogs("django.request", level="WARNING"):
                self.assertEqual(self.client.get(url("preview_saved")).status_code, 404)
                for name in ("preview_save", "preview_remove"):
                    self.assertEqual(self.client.post(url(name, self.sample)).status_code, 404)
        self.assertFalse(Bookmark.objects.exists())

    @override_settings(DEBUG=True)
    def test_preview_is_separate_and_session_only(self):
        self.client.force_login(self.staff)
        self.client.post(url("save", self.live))
        self.assertEqual(self.ids(self.client.get(url("preview_saved"))), [])
        for _ in range(2):
            result = self.client.post(url("preview_save", self.sample), {"view": "detail"})
            self.assertEqual(result.url, url("preview_detail", self.sample))
        self.assertEqual(self.ids(self.client.get(url("preview_saved"))), [self.sample.pk])
        self.assertEqual(self.ids(self.client.get(url("saved"))), [self.live.pk])
        self.assertEqual(Bookmark.objects.get().announcement, self.live)
        other_session = Client()
        other_session.force_login(self.staff)
        self.assertEqual(self.ids(other_session.get(url("preview_saved"))), [])
        self.client.logout()
        self.client.force_login(self.staff)
        self.assertEqual(self.ids(self.client.get(url("preview_saved"))), [])
        self.assertEqual(self.ids(self.client.get(url("saved"))), [self.live.pk])

    @override_settings(DEBUG=True)
    def test_preview_remove_keeps_original_notice(self):
        self.client.force_login(self.staff)
        self.client.post(url("preview_save", self.sample))
        for _ in range(2):
            result = self.client.post(url("preview_remove", self.sample), {"origin": "saved"})
            self.assertEqual(result.url, url("preview_saved"))
        self.assertEqual(self.ids(self.client.get(url("preview_saved"))), [])
        self.assertEqual(self.ids(self.client.get(url("preview"))), [self.sample.pk])
        self.sample.refresh_from_db()
        self.assertEqual((self.sample.status, self.sample.data_origin), ("review", "synthetic"))
        self.assertFalse(Bookmark.objects.exists())

    @override_settings(DEBUG=True)
    def test_preview_cross_scope_and_archival(self):
        self.client.force_login(self.staff)
        with self.assertLogs("django.request", level="WARNING"):
            self.assertEqual(self.client.post(url("preview_save", self.live)).status_code, 404)
            self.assertEqual(self.client.post(url("save", self.sample)).status_code, 404)
        self.client.post(url("preview_save", self.sample))
        Announcement.objects.filter(pk=self.sample.pk).update(status="archived")
        self.assertEqual(self.ids(self.client.get(url("preview_saved"))), [])
        self.assertFalse(Bookmark.objects.exists())
