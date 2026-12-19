"""Use the same visibility rules for the student dashboard summary."""
from django import template
from django.utils import timezone

from ..student_board import may_preview, visible_notices


register = template.Library()


@register.inclusion_tag("announcements/board/dashboard.html", takes_context=True)
def campusmind_board(context):
    request = context.get("request") or getattr(context, "request", None)
    if not request or not request.user.is_authenticated or not request.user.is_active:
        return {}
    items = visible_notices(request.user, timezone.localdate())
    return {
        "show_board": True, "can_preview": may_preview(request.user),
        "latest_notices": items.order_by("-published_date", "-created_at", "-pk")[:3],
    }
