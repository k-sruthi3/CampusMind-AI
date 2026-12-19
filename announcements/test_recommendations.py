"""Dashboard and board integration. The final test also runs the local ranker."""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import StudentProfile
from .models import Announcement, AnnouncementRelationship, Bookmark


def route(name, notice=None):
    return reverse("student_announcements:" + name, args=[notice.pk] if notice else [])


def result(notice, **changes):
    return {
        "announcement_id": notice.pk, "recommendation_score": 72.88,
        "eligibility": "Meets extracted criteria", "verification_fields": [], **changes,
    }


@override_settings(DEBUG=False)
class RecommendationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.student = users.create(username="cm-rec-student")
        cls.other = users.create(username="cm-rec-second")
        cls.staff = users.create(username="cm-rec-staff", is_staff=True, is_superuser=True)
        cls.today = timezone.localdate()
        cls.live = cls.notice()
        cls.sample = cls.notice(title="Synthetic placement drive", data_origin="synthetic", status="review")
        cls.student_profile, _ = StudentProfile.objects.update_or_create(
            user=cls.student, defaults=dict(
                branch="IT", cgpa=Decimal("8.22"), graduation_batch=2027, skills=["Python", "SQL"],
                interests=["Data analysis"], preferred_categories=["Internship"],
            ),
        )

    @classmethod
    def notice(cls, **changes):
        values = dict(
            title="Python development internship", description="Six months of software development.",
            source="Campus career centre", category="Internship", status="published",
            data_origin="real", published_date=cls.today, created_by=cls.staff,
            application_deadline=cls.today + timedelta(days=5), eligible_branches=["IT", "CSE"],
            minimum_cgpa=Decimal("7.50"), graduation_batch=2027,
        )
        return Announcement.objects.create(**{**values, **changes})

    def setUp(self):
        self.client.force_login(self.student)
        self.page = route("recommendations")
        self.preview = route("preview_recommendations")
        self.summary = route("recommendation_summary")
        patcher = patch("announcements.student_recommendations._rank")
        self.rank = patcher.start()
        self.addCleanup(patcher.stop)
        self.rank.return_value = [result(self.live)]

    def ids(self, response):
        self.assertEqual(response.status_code, 200)
        return [card["item"].pk for card in response.context["cards"]]

    def test_routes_require_login(self):
        self.client.logout()
        for path in (self.page, self.preview, self.summary):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 302)
            self.assertIn("next=", response.url)
        self.rank.assert_not_called()

    def test_read_only_and_private(self):
        for path in (self.page, self.summary):
            self.assertEqual(self.client.post(path).status_code, 405)
            self.assertIn("no-store", self.client.get(path)["Cache-Control"])

    def test_dashboard_has_lazy_live_summary_and_no_preview_for_students(self):
        response = self.client.get(reverse("accounts:dashboard"))
        self.assertContains(response, self.page)
        self.assertContains(response, self.summary)
        self.assertNotContains(response, self.preview)
        self.rank.assert_not_called()

    def test_profile_required_without_creating_or_modifying_one(self):
        self.client.force_login(self.other)
        StudentProfile.objects.filter(user=self.other).delete()
        self.assertContains(self.client.get(self.page), "Complete your profile")
        self.assertContains(self.client.get(self.summary), reverse("accounts:profile"))
        self.assertFalse(StudentProfile.objects.filter(user=self.other).exists())
        self.rank.assert_not_called()

    def test_missing_personalization_fields_show_profile_prompt(self):
        StudentProfile.objects.filter(user=self.student).update(
            skills=["  "], interests=[], preferred_categories=[])
        self.assertContains(self.client.get(self.page), "Complete your profile")
        self.rank.assert_not_called()

    def test_cannot_use_another_students_profile_or_force_sample(self):
        StudentProfile.objects.update_or_create(user=self.other, defaults=dict(
            branch="ECE", graduation_batch=2030, cgpa=Decimal("9.90"), skills=["Robotics"]))
        for path in (self.page, self.summary):
            response = self.client.get(path, {"user": self.other.pk, "preview": 1, "sample": "9"})
            profile = self.rank.call_args.args[0]
            self.assertEqual((profile["branch"], profile["cgpa"]), ("IT", Decimal("8.22")))
            self.assertEqual(profile["skills"], ["Python", "SQL"])
            self.assertEqual(self.ids(response), [self.live.pk])
            self.assertNotContains(response, "Robotics")
            self.assertNotContains(response, self.sample.title)

    def test_only_published_real_open_opportunities_reach_model(self):
        for changes in (
            {"data_origin": "synthetic"}, {"data_origin": "unknown"}, {"status": "draft"},
            {"status": "review"}, {"status": "archived"}, {"published_date": None},
            {"published_date": self.today + timedelta(days=1)},
            {"application_deadline": self.today - timedelta(days=1)},
            {"category": "Examination"}, {"category": "General Notice"}, {"category": "Academic"},
        ):
            self.notice(**changes)
        due = self.notice(application_deadline=self.today, category="Placement")
        unknown = self.notice(application_deadline=None, category="Hackathon")
        self.rank.return_value = [result(due), result(unknown)]
        page = self.client.get(self.page)
        profile, candidates, today = self.rank.call_args.args
        self.assertEqual(today, self.today)
        self.assertEqual({row["id"] for row in candidates}, {due.pk, unknown.pk, self.live.pk})
        self.assertContains(page, "Due today")
        self.assertContains(page, "Deadline unknown")
        self.assertEqual(self.ids(page), [due.pk, unknown.pk])

    def test_no_current_opportunities_skips_ranking(self):
        Announcement.objects.filter(pk=self.live.pk).update(status="archived")
        self.assertContains(self.client.get(self.page), "No current opportunities")
        self.assertContains(self.client.get(self.summary), "No current opportunities")
        self.rank.assert_not_called()

    def test_ranked_results_obey_limits_and_order(self):
        notices = [self.notice(title=f"Internship {i}") for i in range(12)]
        self.rank.return_value = [result(item, recommendation_score=95-i) for i,item in enumerate(notices)]
        self.assertEqual(self.ids(self.client.get(self.page)), [i.pk for i in notices[:10]])
        self.assertEqual(self.ids(self.client.get(self.summary)), [i.pk for i in notices[:3]])

    def test_unexpected_ids_repeated_rows_or_invalid_scores_are_ignored(self):
        bad = self.notice(title="Invalid model result")
        self.rank.return_value = [
            {}, None, result(self.sample), result(bad, recommendation_score=float("nan")),
            result(bad, recommendation_score=101), result(bad, eligibility="Ineligible"),
            result(self.live, title="Unexpected injected title"), result(self.live),
        ]
        response = self.client.get(self.page)
        self.assertEqual(self.ids(response), [self.live.pk])
        self.assertNotContains(response, "Unexpected injected title")
        self.assertNotContains(response, self.sample.title)
        self.assertContains(response, self.live.title)

    def test_notice_archived_during_ranking_is_hidden(self):
        def rank(*args):
            Announcement.objects.filter(pk=self.live.pk).update(status="archived")
            return [result(self.live)]
        self.rank.side_effect = rank
        self.assertEqual(self.ids(self.client.get(self.page)), [])

    def test_specific_reasons_and_verification_labels(self):
        response = self.client.get(self.page)
        self.assertContains(response, "Preferred category")
        self.assertContains(response, "IT listed")
        self.assertContains(response, "Meets extracted criteria")
        self.rank.return_value = [result(self.live, eligibility="Verification required",
                                        verification_fields=["CGPA", "Branch"])]
        response = self.client.get(self.page)
        self.assertContains(response, "Verify CGPA, Branch")
        self.assertNotContains(response, "Meets extracted criteria")

    def test_missing_criteria_cannot_produce_unqualified_eligibility(self):
        Announcement.objects.filter(pk=self.live.pk).update(minimum_cgpa=None, eligible_branches=[])
        response = self.client.get(self.page)
        self.assertContains(response, "Verify CGPA, Branch")
        self.assertNotContains(response, "Meets extracted criteria")

    def test_no_matches_and_failure_are_distinct(self):
        self.rank.return_value = []
        self.assertContains(self.client.get(self.page), "No matches right now")
        self.rank.side_effect = RuntimeError("private model location")
        with self.assertLogs("announcements.student_recommendations", level="ERROR"):
            for path in (self.page, self.summary):
                response = self.client.get(path)
                self.assertContains(response, "temporarily unavailable")
                self.assertNotContains(response, "private model location")
        self.assertEqual(self.client.get(route("list")).status_code, 200)

    def test_dashboard_fragment_and_page_escape_titles(self):
        Announcement.objects.filter(pk=self.live.pk).update(title="<script>hidden()</script>")
        for path in (self.summary, self.page):
            response = self.client.get(path)
            self.assertNotContains(response, "<script>hidden()</script>")
            self.assertContains(response, "&lt;script&gt;hidden()&lt;/script&gt;")

    def test_bookmark_and_detail_return_to_for_you(self):
        response = self.client.get(self.page)
        self.assertContains(response, 'name="origin" value="recommendations"')
        detail = self.client.get(response.context["cards"][0]["detail_url"])
        self.assertEqual(detail.context["back_url"], self.page)
        self.assertContains(detail, "Back to recommendations")
        response = self.client.post(route("save", self.live), {
            "origin": "recommendations", "next": "https://example.org/outside"})
        self.assertEqual(response.url, self.page)
        self.assertEqual(Bookmark.objects.get().user, self.student)
        self.assertContains(self.client.get(self.page), route("remove", self.live))
        response = self.client.post(route("remove", self.live), {
            "origin": "recommendations", "view": "detail"})
        self.assertEqual(response.url, route("detail", self.live) + "?from=recommendations")
        self.assertFalse(Bookmark.objects.exists())

    def test_staff_cannot_preview_outside_development(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(self.preview).status_code, 404)
        self.rank.assert_not_called()

    @override_settings(DEBUG=True)
    def test_unauthorized_preview_blocked_even_without_samples(self):
        Announcement.objects.filter(pk=self.sample.pk).delete()
        self.other.is_staff = True
        self.other.save(update_fields=["is_staff"])
        for user in (self.student, self.other):
            self.client.force_login(user)
            with self.assertLogs("django.request", level="WARNING"):
                self.assertEqual(self.client.get(self.preview + "?sample=9").status_code, 404)
        self.rank.assert_not_called()

    @override_settings(DEBUG=True)
    def test_preview_scoped_to_samples_and_never_publishes(self):
        self.client.force_login(self.staff)
        extra = self.notice(data_origin="synthetic", status="draft")
        self.notice(data_origin="synthetic", status="archived")
        self.rank.return_value = [result(self.sample), result(self.live)]
        response = self.client.get(self.preview)
        profile, rows, today = self.rank.call_args.args
        self.assertEqual(profile["cgpa"], Decimal("8.00"))
        self.assertEqual({row["id"] for row in rows}, {extra.pk, self.sample.pk})
        self.assertEqual(self.ids(response), [self.sample.pk])
        self.assertContains(response, route("preview_save", self.sample))
        self.sample.refresh_from_db()
        extra.refresh_from_db()
        self.assertEqual((self.sample.status, extra.status), ("review", "draft"))
        self.assertEqual(self.sample.data_origin, "synthetic")

    @override_settings(DEBUG=True)
    def test_second_demo_profile_survives_detail_and_bookmarks_without_db_changes(self):
        self.client.force_login(self.staff)
        before = list(StudentProfile.objects.filter(user=self.staff).values())
        self.rank.return_value = [result(self.sample)]
        response = self.client.get(self.preview + "?sample=9")
        profile = self.rank.call_args.args[0]
        self.assertEqual((profile["branch"], profile["cgpa"], profile["graduation_batch"]),
                         ("IT", Decimal("9.00"), 2027))
        detail = self.client.get(response.context["cards"][0]["detail_url"])
        self.assertEqual(detail.context["back_url"], self.preview + "?sample=9")
        action = route("preview_save", self.sample) + "?sample=9"
        response = self.client.post(action, {"origin": "recommendations"})
        self.assertEqual(response.url, self.preview + "?sample=9")
        self.assertContains(self.client.get(response.url), route("preview_remove", self.sample))
        self.assertFalse(Bookmark.objects.exists())
        self.assertEqual(before, list(StudentProfile.objects.filter(user=self.staff).values()))

    @override_settings(DEBUG=True)
    def test_conflicting_test_notices_prompt_review(self):
        self.client.force_login(self.staff)
        other = self.notice(data_origin="synthetic", status="draft", minimum_cgpa=Decimal("8.50"))
        AnnouncementRelationship.objects.create(
            first_announcement=self.sample, second_announcement=other, similarity_score=0.95,
            relationship_type="Potential contradiction", review_status="confirmed",
            changes=[{"field": "minimum_cgpa", "first_value": "7.50", "second_value": "8.50"}],
        )
        self.rank.return_value = [result(self.sample)]
        response = self.client.get(self.preview)
        self.assertContains(response, "Review related samples")
        self.assertNotContains(response, "Meets extracted criteria")

    def test_ranker_can_use_partially_complete_profile(self):
        StudentProfile.objects.filter(user=self.student).update(cgpa=None, graduation_batch=None)
        response = self.client.get(self.page)
        self.assertContains(response, "Verify CGPA, Graduation batch")
        self.assertNotContains(response, "Meets extracted criteria")


@override_settings(DEBUG=False)
class LocalRankerTest(TestCase):
    def test_real_recommender_skips_known_cgpa_mismatch(self):
        """No patches. Run the project's src.recommender on two temporary rows."""
        user = get_user_model().objects.create(username="cm-rec-model-check")
        StudentProfile.objects.update_or_create(user=user, defaults={
            "branch": "IT", "cgpa": Decimal("8.00"), "graduation_batch": 2027,
            "skills": ["Python", "Django"], "interests": ["Software development"],
            "preferred_categories": ["Internship"],
        })
        today = timezone.localdate()
        rows = []
        for minimum in ("7.50", "8.50"):
            rows.append(Announcement.objects.create(
                title=f"Python Developer Internship {minimum}", category="Internship",
                description="Python and Django software development internship.",
                status="published", data_origin="real", published_date=today, created_by=user,
                application_deadline=today + timedelta(days=4), minimum_cgpa=Decimal(minimum),
                graduation_batch=2027, eligible_branches=["CSE", "IT"], source="Temporary test fixture",
            ))
        self.client.force_login(user)
        response = self.client.get(route("recommendations"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["outcome"], "ready",
                         "Check the server log and python -m tests.test_recommender for model issues.")
        cards = response.context["cards"]
        self.assertEqual([card["item"].pk for card in cards], [rows[0].pk])
        self.assertTrue(0 <= cards[0]["score"] <= 100)
