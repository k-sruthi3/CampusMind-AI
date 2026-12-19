"""Tests for the student feed, dashboard summary and local staff preview."""
from datetime import timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Announcement


@override_settings(DEBUG=False)
class StudentBoardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.student = user_model.objects.create(username="cm-board-student")
        cls.staff = user_model.objects.create(
            username="cm-board-reviewer", is_staff=True, is_superuser=True,
        )

    def setUp(self):
        self.today = timezone.localdate()
        self.client.force_login(self.student)
        self.list_url = reverse("student_announcements:list")
        self.preview_url = reverse("student_announcements:preview")
        self.dashboard = reverse("accounts:dashboard")

    def notice(self, **changes):
        # Disposable fixtures in the test database only.
        data = dict(
            title="Placement orientation", description="An open campus session",
            source="Career Centre", category="Placement", data_origin="real",
            status="published", published_date=self.today, created_by=self.staff,
        )
        return Announcement.objects.create(**{**data, **changes})

    def detail(self, item, preview=False):
        route = "preview_detail" if preview else "detail"
        return reverse("student_announcements:" + route, args=[item.pk])

    def ids(self, response):
        self.assertEqual(response.status_code, 200)
        return [item.pk for item, url in response.context["links"]]

    def test_login_required_for_all_routes(self):
        self.client.logout()
        item = self.notice()
        for url in [self.list_url, self.preview_url, self.detail(item), self.detail(item, True)]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertIn("next=", response.url)

    def test_only_published_real_dated_notices_reach_list_counts_and_detail(self):
        good = self.notice()
        hidden = [
            self.notice(status="draft"), self.notice(status="review"),
            self.notice(status="archived"), self.notice(data_origin="synthetic"),
            self.notice(data_origin="unknown"), self.notice(published_date=None),
            self.notice(published_date=self.today + timedelta(days=1)),
        ]
        result = self.client.get(self.list_url)
        self.assertEqual(self.ids(result), [good.pk])
        self.assertEqual(result.context["categories"][0]["count"], 1)
        self.assertEqual(self.client.get(self.detail(good)).status_code, 200)
        for item in hidden:
            self.assertEqual(self.client.get(self.detail(item)).status_code, 404)

    def test_query_parameters_cannot_switch_to_staff_preview(self):
        sample = self.notice(status="review", data_origin="synthetic", title="Private sample")
        response = self.client.get(self.list_url, {"preview": "1", "status": "review"})
        self.assertEqual(self.ids(response), [])
        self.assertNotContains(response, sample.title)
        self.assertContains(response, "No published announcements yet")
        self.assertEqual(self.client.get(self.detail(sample), {"preview": "true"}).status_code, 404)

    @override_settings(DEBUG=True)
    def test_preview_requires_staff_and_permission(self):
        sample = self.notice(status="draft", data_origin="synthetic")
        restricted = get_user_model().objects.create(username="cm-no-permission", is_staff=True)
        for user in [self.student, restricted]:
            self.client.force_login(user)
            with self.assertLogs("django.request", level="WARNING"):
                self.assertEqual(self.client.get(self.preview_url).status_code, 404)
                self.assertEqual(self.client.get(self.detail(sample, True)).status_code, 404)
        restricted.user_permissions.add(Permission.objects.get(
            content_type__app_label="announcements", codename="view_announcement"
        ))
        self.assertEqual(self.ids(self.client.get(self.preview_url)), [sample.pk])

    def test_preview_disabled_outside_debug_even_for_superuser(self):
        sample = self.notice(status="draft", data_origin="synthetic")
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(self.preview_url).status_code, 404)
        self.assertEqual(self.client.get(self.detail(sample, True)).status_code, 404)
        self.assertNotContains(self.client.get(self.list_url), self.preview_url)

    @override_settings(DEBUG=True)
    def test_preview_reproduces_three_records_and_preserves_their_status(self):
        self.client.force_login(self.staff)
        title = "TCS Software Developer Recruitment Test"
        demo = [
            self.notice(title=title, status=status, data_origin="synthetic",
                        company="TCS", minimum_cgpa=Decimal(cgpa))
            for status, cgpa in [("review", "7.50"), ("draft", "7.50"), ("review", "8.50")]
        ]
        real = self.notice(title=title)
        archived = self.notice(title=title, status="archived", data_origin="synthetic")
        result = self.client.get(self.preview_url, {"q": title})
        self.assertEqual(self.ids(result), [row.pk for row in reversed(demo)])
        self.assertContains(result, "Staff preview")
        self.assertContains(result, "Draft")
        self.assertEqual(self.ids(self.client.get(self.list_url)), [real.pk])
        with self.assertLogs("django.request", level="WARNING"):
            for row in [real, archived]:
                self.assertEqual(self.client.get(self.detail(row, True)).status_code, 404)
        detail = self.client.get(result.context["links"][0][1])
        self.assertContains(detail, "8.50")
        self.assertEqual(list(Announcement.objects.filter(
            pk__in=[i.pk for i in demo]
        ).order_by("pk").values_list("status", flat=True)), ["review", "draft", "review"])

    def test_search_combines_keywords_across_fields_and_category(self):
        item = self.notice(title="Developer opening", company="Orbit", location="Hyderabad",
                           job_role="Python Engineer", category="Internship")
        self.notice(title="Orbit Python", location="Hyderabad")
        self.notice(title="Orbit Java", category="Internship")
        result = self.client.get(self.list_url, {"q": "  orbit PYTHON Hyderabad  ", "category": "Internship"})
        self.assertEqual(self.ids(result), [item.pk])
        self.assertEqual(result.context["categories"][0]["count"], 2)

    def test_category_counts_follow_deadline_and_search_filters(self):
        self.notice(category="Workshop", title="Robotics", application_deadline=self.today)
        self.notice(category="Workshop", title="Robotics", application_deadline=None)
        self.notice(category="Academic", title="Genetics", application_deadline=self.today)
        response = self.client.get(self.list_url, {"q": "robotics", "deadline": "week"})
        counts = {entry["label"]: entry["count"] for entry in response.context["categories"]}
        self.assertEqual(counts["Workshop"], 1)
        self.assertEqual(counts["Academic"], 0)
        self.assertEqual(counts["All categories"], 1)

    def test_deadline_filter_boundaries_and_no_deadline(self):
        cases = {
            n: self.notice(application_deadline=self.today + timedelta(days=n) if n is not None else None)
            for n in (-1, 0, 6, 7, None)
        }
        for name, expected in [
            ("upcoming", [0, 6, 7]), ("week", [0, 6]), ("past", [-1]), ("unknown", [None])
        ]:
            response = self.client.get(self.list_url, {"deadline": name})
            self.assertCountEqual(self.ids(response), [cases[n].pk for n in expected])
        self.assertContains(self.client.get(self.detail(cases[0])), "Due today")
        self.assertContains(self.client.get(self.detail(cases[-1])), "Deadline passed")
        self.assertContains(self.client.get(self.detail(cases[None])), "No deadline listed")

    def test_ordering_by_date_or_upcoming_deadlines(self):
        older = self.notice(published_date=self.today - timedelta(days=4), application_deadline=self.today)
        newer = self.notice(application_deadline=self.today + timedelta(days=2))
        self.assertEqual(self.ids(self.client.get(self.list_url)), [newer.pk, older.pk])
        for sort in ("oldest", "deadline"):
            self.assertEqual(self.ids(self.client.get(self.list_url, {"sort": sort})), [older.pk, newer.pk])

    def test_page_and_search_survive_details_and_back_navigation(self):
        for i in range(8):
            self.notice(title=f"R&D workshop {i}", category="Workshop", application_deadline=self.today)
        params = {"q": "R&D", "category": "Workshop", "sort": "oldest", "deadline": "week"}
        first = self.client.get(self.list_url, params)
        self.assertEqual(len(self.ids(first)), 6)
        second = self.client.get(first.context["next_url"])
        self.assertEqual(len(self.ids(second)), 2)
        detail = self.client.get(second.context["links"][0][1])
        back = detail.context["back_url"]
        self.assertEqual(urlsplit(back).path, self.list_url)
        self.assertEqual(parse_qs(urlsplit(back).query), {k: [v] for k, v in {**params, "page": "2"}.items()})
        self.assertEqual(self.ids(self.client.get(back)), self.ids(second))

    def test_invalid_filters_show_reset_and_malformed_pages_do_not_crash(self):
        self.notice()
        for data in [{"category": "Invalid"}, {"deadline": "x"}, {"q": "x"*121}, {"sort": "status"}]:
            response = self.client.get(self.list_url, data)
            self.assertContains(response, "Clear filters")
            self.assertTrue(response.context["filters"].errors)
        for value in ["-1", "wrong", "0", "3"*150]:
            self.assertEqual(self.client.get(self.list_url, {"page": value}).context["page"].number, 1)
        self.assertContains(self.client.get(self.list_url, {"q":"absent-keyword"}), "No matching announcements")

    def test_detail_escapes_text_and_only_links_http_sources(self):
        item = self.notice(description="<script>test_hidden()</script>", source_url="javascript:alert(1)")
        response = self.client.get(self.detail(item))
        self.assertContains(response, "&lt;script&gt;test_hidden()")
        self.assertNotContains(response, "<script>test_hidden()")
        self.assertNotContains(response, "javascript:alert(1)")
        item.source_url = "https://example.org/notice"
        item.save()
        self.assertContains(self.client.get(self.detail(item)), 'href="https://example.org/notice"')

    def test_dashboard_shows_three_latest_only(self):
        items = [self.notice(title=f"Public item {i}") for i in range(4)]
        sample = self.notice(title="Draft to hide", data_origin="synthetic", status="draft")
        response = self.client.get(self.dashboard)
        self.assertContains(response, "View all announcements")
        for item in items[1:]:
            self.assertContains(response, item.title)
        self.assertNotContains(response, items[0].title)
        self.assertNotContains(response, sample.title)
        self.assertNotContains(response, self.preview_url)

    def test_archive_immediately_removes_list_detail_and_dashboard_access(self):
        item = self.notice(title="Temporary public notice")
        self.assertContains(self.client.get(self.dashboard), item.title)
        link = self.detail(item)
        self.assertEqual(self.client.get(link).status_code, 200)
        item.status = "archived"
        item.save()
        self.assertEqual(self.client.get(link).status_code, 404)
        self.assertNotContains(self.client.get(self.dashboard), item.title)
        self.assertNotContains(self.client.get(self.list_url), item.title)

    def test_read_only_methods_and_private_cache_headers(self):
        item = self.notice()
        for url in (self.list_url, self.detail(item)):
            self.assertEqual(self.client.post(url).status_code, 405)
            self.assertIn("no-store", self.client.get(url)["Cache-Control"])
