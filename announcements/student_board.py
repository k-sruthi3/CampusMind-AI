"""CampusMind's announcement feed, details and per-user saved notices."""
from datetime import timedelta
from urllib.parse import urlencode

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.core.validators import URLValidator
from django.db import transaction
from django.db.models import Case, Count, Exists, OuterRef, Q, When
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST, require_safe

from .models import Announcement, Bookmark


PER_PAGE = 6
CATEGORIES = tuple(Announcement.CATEGORY_CHOICES)
SEARCH_FIELDS = ("title", "description", "company", "job_role", "source", "location", "category")
validate_source_url = URLValidator(schemes=["http", "https"])


class BoardFilters(forms.Form):
    q = forms.CharField(
        required=False, max_length=120, label="Search",
        widget=forms.TextInput(attrs={
            "type": "search",
            "placeholder": "Search titles, companies or keywords",
            "autocomplete": "off",
        }),
    )
    category = forms.ChoiceField(
        required=False, choices=(("", "All categories"), *CATEGORIES),
    )
    deadline = forms.ChoiceField(required=False, choices=(
        ("", "Any deadline"),
        ("upcoming", "Today or later"),
        ("week", "Next 7 days"),
        ("past", "Deadline passed"),
        ("unknown", "No deadline listed"),
    ))
    sort = forms.ChoiceField(required=False, label="Sort by", choices=(
        ("", "Newest first"),
        ("oldest", "Oldest first"),
        ("deadline", "Upcoming first"),
    ))


def may_preview(user):
    """Only development staff with announcement access can inspect test data."""
    return bool(
        settings.DEBUG and user.is_authenticated and user.is_active and user.is_staff
        and (user.has_perm("announcements.view_announcement")
             or user.has_perm("announcements.change_announcement"))
    )


def visible_notices(user, today, *, preview=False):
    # The same visibility check protects dashboard, search, totals and direct URLs.
    if not user.is_authenticated or not user.is_active:
        return Announcement.objects.none()
    if preview:
        if not may_preview(user):
            raise Http404
        return Announcement.objects.filter(
            data_origin="synthetic", status__in=["draft", "review"]
        )
    return Announcement.objects.filter(
        data_origin="real", status="published", published_date__lte=today
    )


def _query_url(path, filters):
    query = urlencode({name: value for name, value in filters.items() if value})
    return f"{path}?{query}" if query else path


def _routes(preview, saved):
    prefix = "student_announcements:"
    scope = prefix + ("preview_" if preview else "")
    board_url = reverse(prefix + ("preview" if preview else "list"))
    saved_url = reverse(scope + "saved")
    return {
        "preview": preview, "saved": saved, "board_url": board_url,
        "saved_url": saved_url, "list_url": saved_url if saved else board_url,
        "recommendations_url": reverse(scope + "recommendations"),
        "detail_route": scope + "detail",
        "save_route": scope + "save", "remove_route": scope + "remove",
    }


def _sample_state(preview, params):
    # Only the two fixed sample profiles are selectable, on staff routes only.
    return {"sample": "9"} if preview and params.get("sample") == "9" else {}


def _preview_key(request):
    return f"campusmind_preview_saves_{request.user.pk}"


def _marked_notices(request, today, preview):
    # Apply the visibility rule before looking up any personal state.
    notices = visible_notices(request.user, today, preview=preview)
    if preview:
        saved = Q(pk__in=request.session.get(_preview_key(request), []))
    else:
        saved = Exists(Bookmark.objects.filter(
            user=request.user, announcement_id=OuterRef("pk"),
        ))
    return notices.annotate(is_saved=saved)


def _filter_and_sort(notices, data, today):
    # Each search term may occur in a different public field.
    for term in data["q"].split():
        match = Q()
        for field in SEARCH_FIELDS:
            match |= Q(**{field + "__icontains": term})
        notices = notices.filter(match)

    deadline = data["deadline"]
    if deadline == "upcoming":
        notices = notices.filter(application_deadline__gte=today)
    elif deadline == "week":
        notices = notices.filter(application_deadline__range=(today, today + timedelta(days=6)))
    elif deadline == "past":
        notices = notices.filter(application_deadline__lt=today)
    elif deadline == "unknown":
        notices = notices.filter(application_deadline__isnull=True)

    if data["sort"] == "deadline":
        notices = notices.annotate(
            deadline_group=Case(
                When(application_deadline__gte=today, then=0),
                When(application_deadline__isnull=True, then=1),
                default=2,
            )
        ).order_by("deadline_group", "application_deadline", "-published_date", "-pk")
    elif data["sort"] == "oldest":
        notices = notices.order_by("published_date", "created_at", "pk")
    else:
        notices = notices.order_by("-published_date", "-created_at", "-pk")
    return notices


def _page_number(raw):
    # Do not pass arbitrary query strings or oversized offsets to the database.
    if raw and len(raw) <= 9 and raw.isascii() and raw.isdigit():
        return max(1, int(raw))
    return 1


def _return_state(request):
    # Rebuild local URLs from validated filters. Never accept a destination URL.
    filters = BoardFilters(request.GET)
    state = dict(filters.cleaned_data) if filters.is_valid() else {}
    page = _page_number(request.GET.get("page"))
    if page > 1:
        state["page"] = page
    return state


@never_cache
@login_required
@require_safe
def notice_list(request, preview=False, saved=False):
    today = timezone.localdate()
    notices = _marked_notices(request, today, preview)
    if saved:
        notices = notices.filter(is_saved=True)
    routes = _routes(preview, saved)
    list_url = routes["list_url"]
    filters = BoardFilters(request.GET)
    valid = filters.is_valid()
    data = {key: filters.cleaned_data.get(key, "") for key in filters.fields}

    if valid:
        notices = _filter_and_sort(notices, data, today)
    else:
        notices = notices.none()

    # Category counts describe this search and deadline window across categories.
    counts = dict(notices.order_by().values("category").annotate(
        total=Count("pk")
    ).values_list("category", "total"))
    categories = [
        {
            "label": label,
            "count": counts.get(value, 0) if value else sum(counts.values()),
            "url": _query_url(list_url, {**data, "category": value}),
            "active": value == data["category"],
        }
        for value, label in filters.fields["category"].choices
    ]
    if data["category"]:
        notices = notices.filter(category=data["category"])

    pager = Paginator(notices, PER_PAGE)
    page = pager.get_page(_page_number(request.GET.get("page")))
    state = {**data, "page": page.number if page.number > 1 else ""}
    detail_state = {**state, "from": "saved" if saved else ""}
    links = []
    for item in page.object_list:
        # Keep separate lines readable in a compact result, e.g. "Role · CGPA".
        item.summary_line = " · ".join(
            line.strip() for line in item.description[:500].splitlines() if line.strip()
        )
        detail_url = reverse(routes["detail_route"], args=[item.pk])
        links.append((item, _query_url(detail_url, detail_state)))
    prev_url = _query_url(list_url, {**data, "page": page.number - 1}) if page.has_previous() else ""
    next_url = _query_url(list_url, {**data, "page": page.number + 1}) if page.has_next() else ""

    return render(request, "announcements/board/list.html", {
        **routes, "can_preview": may_preview(request.user),
        "bookmark_query": _query_url("", state),
        "today": today, "filters": filters,
        "categories": categories, "filtered": any(data.values()) or not valid,
        "links": links, "page": page, "prev_url": prev_url, "next_url": next_url,
    })


@never_cache
@login_required
@require_safe
def notice_detail(request, pk, preview=False):
    today = timezone.localdate()
    item = get_object_or_404(_marked_notices(request, today, preview), pk=pk)
    routes = _routes(preview, request.GET.get("from") == "saved")
    suggested = request.GET.get("from") == "recommendations"
    state = _sample_state(preview, request.GET) if suggested else _return_state(request)
    back = routes["recommendations_url"] if suggested else routes["list_url"]
    source_url = (item.source_url or "").strip()
    try:
        validate_source_url(source_url)
    except ValidationError:
        source_url = ""
    return render(request, "announcements/board/detail.html", {
        **routes, "can_preview": may_preview(request.user),
        "recommended": suggested, "back_url": _query_url(back, state),
        "bookmark_query": _query_url("", state), "on_detail": True,
        "today": today, "item": item, "source_url": source_url,
    })


@never_cache
@login_required
@require_POST
@csrf_protect
def change_bookmark(request, pk, *, save, preview=False):
    """Use explicit actions so repeating a request never toggles the result."""
    notices = visible_notices(request.user, timezone.localdate(), preview=preview)
    if preview:
        item = get_object_or_404(notices, pk=pk)
        key = _preview_key(request)
        selected = set(request.session.get(key, []))
        if save:
            selected.add(item.pk)
        else:
            selected.discard(item.pk)
        request.session[key] = sorted(selected)
        note = "Saved in this preview." if save else "Removed from preview saves."
    else:
        with transaction.atomic():
            # Serialize with publication or archiving on databases with row locks.
            item = get_object_or_404(notices.select_for_update(), pk=pk)
            if save:
                Bookmark.objects.get_or_create(user=request.user, announcement=item)
            else:
                Bookmark.objects.filter(user=request.user, announcement=item).delete()
        note = "Announcement saved." if save else "Bookmark removed."

    messages.success(request, note)
    saved = request.POST.get("origin") == "saved"
    routes = _routes(preview, saved)
    suggested = request.POST.get("origin") == "recommendations"
    state = _sample_state(preview, request.GET) if suggested else _return_state(request)
    destination = routes["recommendations_url"] if suggested else routes["list_url"]
    if request.POST.get("view") == "detail" and (save or not saved):
        destination = reverse(routes["detail_route"], args=[pk])
        if saved or suggested:
            state["from"] = "saved" if saved else "recommendations"
    return redirect(_query_url(destination, state))
