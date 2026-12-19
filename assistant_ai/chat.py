"""Questions about public student notices and a separate local staff example."""
import logging

from django import forms
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from announcements.student_board import _routes, may_preview, visible_notices
from .models import ChatMessage

logger = logging.getLogger(__name__)
FIELDS = (
    "id", "title", "description", "category", "status", "data_origin", "source",
    "source_url", "company", "job_role", "minimum_cgpa", "eligible_branches",
    "graduation_batch", "duration", "location", "stipend", "published_date",
    "application_deadline", "updated_at",
)
# This fixture is never written to the announcement table or sent to the live chat.
SAMPLE = {
    "id": 9001, "title": "Python Internship", "data_origin": "synthetic",
    "status": "published", "description": "Applications are invited for Python interns.",
    "company": "CampusMind Demo Lab", "eligible_branches": ["CSE", "IT"],
    "minimum_cgpa": "7.50", "duration": "6 months",
    "stipend": "Rs. 15000 per month", "location": "Hyderabad",
}


class QuestionForm(forms.Form):
    question = forms.CharField(max_length=500, strip=True, error_messages={
        "required": "Enter a question first.",
        "max_length": "Keep your question to 500 characters or fewer.",
    })


def _ask(question, rows):
    # Loading the AI libraries is unnecessary on GET or when the board is empty.
    from src.rag_assistant import answer_question
    return answer_question(question, rows)


def _history(user, notices):
    messages = list(ChatMessage.objects.filter(user=user).order_by("-created_at", "-pk")[:10])
    ids = {ref["announcement_id"] for msg in messages for ref in msg.sources
           if isinstance(ref, dict) and type(ref.get("announcement_id")) is int}
    current = notices.only("id", "title", "updated_at").in_bulk(ids)
    history = []
    for msg in messages:
        # Hide old answers when any source changes, is withdrawn or disappears.
        links = []
        for ref in msg.sources:
            if not isinstance(ref, dict) or type(ref.get("announcement_id")) is not int:
                break
            notice = current.get(ref["announcement_id"])
            if not notice or ref.get("version") != notice.updated_at.isoformat():
                break
            links.append(notice)
        if links and len(links) == len(msg.sources):
            history.append((msg, links))
    return history


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
@csrf_protect
def chat(request, demo=False):
    user = request.user
    if not user.is_active or (demo and not may_preview(user)):
        raise Http404

    notices = visible_notices(user, timezone.localdate())
    form = QuestionForm(request.POST if request.method == "POST" else None)
    answer = ""
    status = 200

    if request.method == "POST" and form.is_valid():
        question = form.cleaned_data["question"]
        rows = [SAMPLE.copy()] if demo else list(notices.values(*FIELDS))
        if not rows:
            answer = "There are no published announcements to search yet."
        else:
            try:
                result = _ask(question, rows)
            except (ImportError, OSError, RuntimeError, ValueError) as exc:
                logger.warning("CampusMind chat unavailable (%s)", type(exc).__name__)
                form.add_error(None, "The assistant is unavailable. Please try again later.")
                status = 503
            else:
                answer = result["answer"]
                if not demo and result["answer_status"] in ("structured_match", "excerpt_match"):
                    versions = {row["id"]: row["updated_at"].isoformat() for row in rows}
                    ids = list(dict.fromkeys(s["announcement_id"] for s in result["sources"]))
                    if ids and all(pk in versions for pk in ids):
                        # Store references only. Resolve titles and access again on display.
                        refs = [{"announcement_id": pk, "version": versions[pk]} for pk in ids]
                        ChatMessage.objects.create(user=user, question=question, answer=answer, sources=refs)
                        return redirect("student_announcements:chat")
                    answer = "I couldn't verify the source. Please check the announcement board."

    recent = [] if demo else list(notices.order_by("-published_date", "-pk").only("title")[:4])
    return render(request, "assistant_ai/chat.html", {
        **_routes(False, False),
        "form": form, "reply": answer, "demo": demo, "can_demo": may_preview(user),
        "recent": recent, "history": [] if demo else _history(user, notices),
    }, status=status)
