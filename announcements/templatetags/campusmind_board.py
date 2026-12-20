"""Use the same visibility rules for the student dashboard summary."""
from django import template
from django.utils import timezone

from ..student_board import may_preview, visible_notices
from ..student_notifications import alerts


register = template.Library()


@register.inclusion_tag("announcements/board/dashboard.html", takes_context=True)
def campusmind_board(context):
    request = context.get("request") or getattr(context, "request", None)
    if not request or not request.user.is_authenticated or not request.user.is_active:
        return {}
    today = timezone.localdate()
    items = visible_notices(request.user, today)
    from datetime import timedelta
    from ..student_board import _filter_and_sort
    week = _filter_and_sort(items, {"q": "", "deadline": "week", "sort": "deadline"}, today)
    return {
        "show_board": True, "can_preview": may_preview(request.user),
        "unread_notifications": sum(not c["read"] for c in alerts(request, today)),
        "wl_today": today, "wl_tomorrow": today + timedelta(days=1),
        "wl_deadlines": week[:3],
        "latest_notices": items.order_by("-published_date", "-created_at", "-pk")[:3],
    }
