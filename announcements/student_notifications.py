"""Build the inbox from the student's current board. Only marking an alert read writes a row."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from accounts.models import StudentProfile
from .models import Announcement, Notification
from .student_board import _marked_notices, _routes, may_preview
from .student_recommendations import _terms

# Today and the next six dates, matching the board's seven-day filter.
SPAN = timedelta(days=6)


def _candidates(request, today):
    prefs = StudentProfile.objects.filter(user=request.user).values_list(
        "preferred_categories", flat=True
    ).first()
    due = Q(is_saved=True, application_deadline__range=(today, today + SPAN))
    recent = Q(category__in=_terms(prefs), published_date__gte=today - SPAN)
    open_date = Q(application_deadline__isnull=True) | Q(application_deadline__gte=today)
    return _marked_notices(request, today, False).filter(
        due | recent, open_date
    ).only("pk", "title", "category", "application_deadline", "published_date")


def _examples(today):
    # Unsaved objects for the development demo. Their IDs never become detail links.
    for number, (title, category, days) in enumerate([
        ("Campus Coding Challenge", "Hackathon", 0),
        ("Python Internship", "Internship", 1),
        ("Graduate Hiring Drive", "Placement", None),
    ], 1):
        item = Announcement(pk=-number, title=title, category=category,
                            data_origin="synthetic", published_date=today)
        item.is_saved = days is not None
        if item.is_saved:
            item.application_deadline = today + timedelta(days=days)
        yield item


def _alert(item, today):
    deadline = item.application_deadline
    if item.is_saved and deadline and today <= deadline <= today + SPAN:
        days = (deadline - today).days
        # One reminder for days 2–6, then a fresh one tomorrow and on the due date.
        stage = min(days, 2)
        title = ("Due today", "Due tomorrow", "Due soon")[stage]
        kind = "deadline"
        day = deadline
        message = f"Saved application deadline on {day.isoformat()}."
        order = (0, days, item.pk)
    else:
        title, kind, day = "New notice", "update", item.published_date
        message = f"New in {item.category} on {day.isoformat()}."
        order = (1, -day.toordinal(), -item.pk)
    return {
        "item": item, "kind": kind, "label": title, "day": day, "order": order,
        "message": message, "key": f"{item.pk}|{title}|{message}",
        "due_today": kind == "deadline" and day == today,
    }


def alerts(request, today, demo=False):
    if demo and not may_preview(request.user):
        raise Http404
    items = _examples(today) if demo else _candidates(request, today)
    cards = [_alert(item, today) for item in items]
    if demo:
        seen = set(request.session.get(f"cm_demo_read_{request.user.pk}", []))
    else:
        # Only read receipts for this user's currently visible notices can count.
        receipts = Notification.objects.filter(
            user=request.user, is_read=True,
            announcement_id__in=[c["item"].pk for c in cards],
            notification_type__in=("deadline", "update"),
        ).values_list("announcement_id", "title", "message")
        seen = {f"{pk}|{title}|{message}" for pk, title, message in receipts}
    for card in cards:
        card["read"] = card["key"] in seen
    return sorted(cards, key=lambda card: card["order"])


def _mark_read(request, cards, demo):
    key = request.POST.get("read")
    card = next((c for c in cards if c["key"] == key), None)
    if card is None:
        # Recheck the exact date and stage so an old page cannot clear a new alert.
        raise Http404
    if card["read"]:
        return
    if demo:
        request.session[f"cm_demo_read_{request.user.pk}"] = [
            c["key"] for c in cards if c["read"] or c is card
        ]
    else:
        Notification.objects.create(
            user=request.user, announcement=card["item"], notification_type=card["kind"],
            title=card["label"], message=card["message"], is_read=True,
        )


@never_cache
@login_required
@require_http_methods(["GET", "HEAD", "POST"])
@csrf_protect
def inbox(request, demo=False):
    if not request.user.is_active or (demo and not may_preview(request.user)):
        raise Http404
    if request.method == "POST":
        if demo:
            if request.POST.get("reset") == "1":
                request.session.pop(f"cm_demo_read_{request.user.pk}", None)
            else:
                _mark_read(request, alerts(request, timezone.localdate(), True), True)
            return redirect("student_announcements:notifications_demo")
        with transaction.atomic():
            # Serialize repeat clicks for one account without a schema change.
            get_user_model().objects.select_for_update().only("pk").get(pk=request.user.pk)
            _mark_read(request, alerts(request, timezone.localdate()), False)
        return redirect("student_announcements:notifications")

    cards = alerts(request, timezone.localdate(), demo)
    return render(request, "announcements/board/notifications.html", {
        **_routes(False, False), "cards": cards, "demo": demo,
        "can_demo": may_preview(request.user), "unread": sum(not c["read"] for c in cards),
    })
