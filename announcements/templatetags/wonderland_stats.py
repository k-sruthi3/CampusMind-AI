"""Live dashboard totals. Staff samples stay on preview routes."""
from django import template
from django.utils import timezone
from announcements.student_board import _filter_and_sort, _marked_notices

register = template.Library()


@register.simple_tag(takes_context=True)
def wonderland_stats(context):
    request = context.get("request") or getattr(context, "request", None)
    if not request or not request.user.is_authenticated or not request.user.is_active:
        return None
    today = timezone.localdate()
    notices = _marked_notices(request, today, preview=False)
    week = _filter_and_sort(notices, {"q": "", "deadline": "week", "sort": "deadline"}, today)
    return {
        "total": notices.count(),
        "saved": notices.filter(is_saved=True).count(),
        "week": week.count(),
    }


def summary_data(result):
    """Keep the three-card summary and use the full live page count."""
    cards = result["cards"]
    state = result["outcome"]
    label = {"profile": "Set up profile", "unavailable": "Unavailable"}.get(state)
    return {**result, "cards": cards[:3], "wl_total": label or str(len(cards))}
