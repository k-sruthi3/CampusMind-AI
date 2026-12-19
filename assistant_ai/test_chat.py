"""Django integration checks. The RAG call is replaced so these tests need no model weights."""
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from announcements.models import Announcement
from .models import ChatMessage


class ChatTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.student = users.create(username="chat-student")
        cls.peer = users.create(username="chat-peer")
        cls.staff = users.create(username="chat-reviewer", is_staff=True, is_superuser=True)

    def setUp(self):
        self.client.force_login(self.student)
        self.url = reverse("student_announcements:chat")
        self.demo = reverse("student_announcements:chat_demo")
        self.today = timezone.localdate()
        self.q = "What is the minimum CGPA for the Python Internship?"

    def notice(self, **changes):
        data = dict(title="Python Internship", category="Internship", source="Test office",
                    description="Temporary test record", status="published",
                    data_origin="real", published_date=self.today, minimum_cgpa="7.50")
        return Announcement.objects.create(**{**data, **changes})

    def result(self, pk):
        return {"answer": "Minimum CGPA: 7.50", "answer_status": "structured_match",
                "sources": [{"announcement_id": pk, "text": "private model payload"}]}

    def test_login_required(self):
        self.client.logout()
        for url in (self.url, self.demo):
            self.assertEqual(self.client.get(url).status_code, 302)
            self.assertEqual(self.client.post(url, {"question": self.q}).status_code, 302)

    def test_post_needs_csrf_and_get_does_not_write(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.student)
        page = client.get(self.url, {"question": self.q})
        self.assertContains(page, "csrfmiddlewaretoken")
        self.assertIn("no-store", page["Cache-Control"])
        self.assertEqual(client.post(self.url, {"question": self.q}).status_code, 403)
        self.assertFalse(ChatMessage.objects.exists())

    @patch("assistant_ai.chat._ask")
    def test_invalid_questions_do_not_start_models(self, ask):
        self.notice()
        for text in ("  ", "x" * 501):
            response = self.client.post(self.url, {"question": text})
            self.assertTrue(response.context["form"].errors)
        ask.assert_not_called()
        self.assertFalse(ChatMessage.objects.exists())

    @patch("assistant_ai.chat._ask")
    def test_empty_board(self, ask):
        self.notice(data_origin="synthetic", status="review")
        response = self.client.post(self.url, {"question": self.q})
        self.assertContains(response, "no published announcements")
        ask.assert_not_called()
        self.assertFalse(ChatMessage.objects.exists())

    @patch("assistant_ai.chat._ask")
    def test_only_student_visible_rows_reach_rag(self, ask):
        valid = self.notice()
        for status in ("review", "draft", "archived"):
            self.notice(status=status)
        self.notice(data_origin="synthetic")
        self.notice(data_origin="unknown")
        self.notice(published_date=self.today + timedelta(days=1))
        self.notice(published_date=None)
        ask.return_value = self.result(valid.pk)
        response = self.client.post(self.url + "?preview=1", {"question": self.q}, follow=True)
        self.assertEqual([row["id"] for row in ask.call_args.args[1]], [valid.pk])
        self.assertContains(response, "Minimum CGPA: 7.50")
        self.assertContains(response, reverse("student_announcements:detail", args=[valid.pk]))
        saved = ChatMessage.objects.get()
        self.assertEqual(saved.user, self.student)
        self.assertNotIn("text", saved.sources[0])
        self.client.get(self.url)
        self.assertEqual(ChatMessage.objects.count(), 1)

    @patch("assistant_ai.chat._ask")
    def test_history_is_private_and_rechecks_sources(self, ask):
        item = self.notice()
        ask.return_value = self.result(item.pk)
        self.client.post(self.url, {"question": self.q})
        self.client.force_login(self.peer)
        self.assertNotContains(self.client.get(self.url), self.q)
        self.client.force_login(self.student)
        self.assertContains(self.client.get(self.url), self.q)
        Announcement.objects.filter(pk=item.pk).update(status="archived")
        self.assertNotContains(self.client.get(self.url), self.q)
        Announcement.objects.filter(pk=item.pk).update(
            status="published", updated_at=timezone.now() + timedelta(minutes=1))
        self.assertNotContains(self.client.get(self.url), "Minimum CGPA: 7.50")

    @patch("assistant_ai.chat._ask")
    def test_unverified_source_cannot_be_saved(self, ask):
        self.notice()
        hidden = self.notice(status="draft")
        ask.return_value = self.result(hidden.pk)
        response = self.client.post(self.url, {"question": self.q})
        self.assertNotContains(response, "Minimum CGPA: 7.50")
        self.assertFalse(ChatMessage.objects.exists())

    @patch("assistant_ai.chat._ask")
    def test_missing_field_is_displayed_without_history(self, ask):
        self.notice()
        ask.return_value = {"answer": "Application deadline: Not listed",
                            "answer_status": "needs_review", "sources": []}
        response = self.client.post(self.url, {"question": "<script>alert(1)</script>"})
        self.assertContains(response, "Application deadline: Not listed")
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertFalse(ChatMessage.objects.exists())

    @override_settings(DEBUG=True)
    @patch("assistant_ai.chat._ask")
    def test_sample_is_local_staff_only_and_never_saved(self, ask):
        with self.assertLogs("django.request", level="WARNING"):
            self.assertEqual(self.client.get(self.demo).status_code, 404)
            self.assertEqual(self.client.post(self.demo, {"question": self.q}).status_code, 404)
            self.student.is_staff = True
            self.student.save(update_fields=["is_staff"])
            self.assertEqual(self.client.get(self.demo).status_code, 404)
        ask.assert_not_called()
        self.client.force_login(self.staff)
        ask.return_value = self.result(9001)
        page = self.client.post(self.demo, {"question": self.q})
        self.assertContains(page, "Staff demo")
        self.assertContains(page, "Minimum CGPA: 7.50")
        self.assertEqual([row["data_origin"] for row in ask.call_args.args[1]], ["synthetic"])
        self.assertFalse(ChatMessage.objects.exists())
        self.assertFalse(Announcement.objects.exists())
        with self.settings(DEBUG=False):
            self.assertEqual(self.client.get(self.demo).status_code, 404)

    @patch("assistant_ai.chat._ask", side_effect=FileNotFoundError("internal/path/model"))
    def test_missing_model_error(self, ask):
        self.notice()
        with self.assertLogs("assistant_ai.chat", level="WARNING"):
            response = self.client.post(self.url, {"question": self.q})
        self.assertContains(response, "assistant is unavailable", status_code=503)
        self.assertNotContains(response, "internal/path/model", status_code=503)
        self.assertFalse(ChatMessage.objects.exists())
