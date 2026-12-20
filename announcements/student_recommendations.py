"""Connect the existing CampusMind ranker to the board's visibility rules."""
import logging
import math
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from accounts.models import StudentProfile

from .models import AnnouncementRelationship
from .student_board import (
    _marked_notices, _query_url, _routes, _sample_state, may_preview, visible_notices,
)


logger = logging.getLogger(__name__)
LIMIT = 10
CATEGORIES = ("Placement", "Internship", "Workshop", "Scholarship", "Hackathon")
PROFILE_FIELDS = ("branch", "cgpa", "graduation_batch", "skills", "interests", "preferred_categories")
NOTICE_FIELDS = (
    "id", "title", "description", "category", "status", "minimum_cgpa",
    "eligible_branches", "graduation_batch", "application_deadline",
)


def _terms(value):
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, (list, tuple)):
        return []
    return [term.strip() for term in value if isinstance(term, str) and term.strip()]


def _profile(user):
    data = StudentProfile.objects.filter(user=user).values(*PROFILE_FIELDS).first()
    if not data:
        return None
    data["branch"] = (data["branch"] or "").strip()
    for field in ("skills", "interests", "preferred_categories"):
        data[field] = _terms(data[field])
    return data


def _demo_profile(state):
    # Only for the separately authorized synthetic preview. No profile is saved.
    return {
        "branch": "IT", "cgpa": Decimal("9.00" if state else "8.00"),
        "graduation_batch": 2027, "skills": ["Python", "Django", "SQL"],
        "interests": ["Software development", "Machine learning"],
        "preferred_categories": ["Placement", "Internship"],
    }


def _open_opportunities(notices, today):
    return notices.filter(
        Q(application_deadline__isnull=True) | Q(application_deadline__gte=today),
        category__in=CATEGORIES,
    )


def _rank(profile, candidates, today):
    # Defer the model import. Empty lists, unrelated pages and checks stay light.
    from src.recommender import recommend_opportunities
    return recommend_opportunities(profile, candidates, limit=LIMIT, as_of=today)


def _valid_results(rows, allowed):
    """Take only the score and eligibility information for known candidate IDs."""
    selected = {}
    for result in rows:
        if not isinstance(result, dict) or result.get("eligibility") == "Ineligible":
            continue
        try:
            key = int(result["announcement_id"])
            score = float(result["recommendation_score"])
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
        if key not in allowed or key in selected or not math.isfinite(score) or not 0 <= score <= 100:
            continue
        selected[key] = (score, result)
        if len(selected) >= LIMIT:
            break
    return selected


def _flags(notices, keys):
    # A test notice may conflict with another sample even if that sample was
    # excluded by the profile. Don't reveal IDs or text from any other scope.
    visible_ids = notices.order_by().values("pk")
    pairs = AnnouncementRelationship.objects.filter(
        Q(first_announcement_id__in=keys) | Q(second_announcement_id__in=keys),
        first_announcement_id__in=visible_ids, second_announcement_id__in=visible_ids,
    ).exclude(review_status="dismissed").values_list(
        "first_announcement_id", "second_announcement_id"
    )
    return {pk for pair in pairs for pk in pair}


def _reasons(profile, item):
    reasons = []
    if item.category in profile["preferred_categories"]:
        reasons.append("Preferred category")
    if profile["branch"] and profile["branch"].casefold() in {
        branch.casefold() for branch in _terms(item.eligible_branches)
    }:
        reasons.append(f'{profile["branch"]} listed')
    if item.graduation_batch and profile["graduation_batch"] == item.graduation_batch:
        reasons.append(f"{item.graduation_batch} batch")
    if item.minimum_cgpa is not None and profile["cgpa"] is not None and profile["cgpa"] >= item.minimum_cgpa:
        reasons.append(f"Minimum CGPA {item.minimum_cgpa:.2f}")
    return reasons


def _verification(profile, item, result):
    labels = _terms(result.get("verification_fields"))
    for label, value, required in (
        ("CGPA", profile["cgpa"], item.minimum_cgpa),
        ("Branch", profile["branch"], item.eligible_branches),
        ("Graduation batch", profile["graduation_batch"], item.graduation_batch),
    ):
        if value in (None, "") or required in (None, "", []):
            if not any(label.casefold() in s.casefold() or s.casefold() in label.casefold() for s in labels):
                labels.append(label)
    if not labels and result.get("eligibility") != "Meets extracted criteria":
        labels.append("Eligibility criteria")
    return labels


def _recommendations(request, *, preview=False, limit=LIMIT):
    today = timezone.localdate()
    # This call checks staff permission and DEBUG even when there are no samples.
    notices = visible_notices(request.user, today, preview=preview)
    routes = _routes(preview, saved=False)
    state = _sample_state(preview, request.GET)
    profile = _demo_profile(state) if preview else _profile(request.user)
    context = {
        **routes, "recommended": True, "can_preview": may_preview(request.user),
        "today": today, "cards": [], "profile": profile, "higher_sample": bool(state),
        "bookmark_query": _query_url("", state), "outcome": "empty",
    }
    if not profile or not any(profile[key] for key in ("skills", "interests", "preferred_categories")):
        context["outcome"] = "profile"
        return context

    candidates = list(_open_opportunities(notices, today).order_by("-published_date", "-pk")
                      .values(*NOTICE_FIELDS))
    if not candidates:
        return context
    allowed = {row["id"] for row in candidates}
    if preview:
        # The pure ranker accepts published dictionaries only. Simulate this in
        # memory AFTER checking the preview scope. Never update a model or DB row.
        candidates = [dict(row, status="published") for row in candidates]
    try:
        ranked = _valid_results(_rank(profile, candidates, today), allowed)
    except Exception:
        # Keep the normal board accessible when a model or dependency is unavailable.
        logger.exception("CampusMind could not generate recommendations")
        context["outcome"] = "unavailable"
        return context
    if not ranked:
        context["outcome"] = "no_matches"
        return context

    # A slow embedding run may overlap an archive or unpublish action. Recheck
    # visible rows and resolve titles, links, deadlines and bookmarks from Django.
    current = _open_opportunities(_marked_notices(request, today, preview), today)
    by_id = current.filter(pk__in=list(ranked)).in_bulk()
    flagged = _flags(notices, list(by_id)) if preview and by_id else set()
    for pk, (score, result) in ranked.items():
        item = by_id.get(pk)
        if not item:
            continue
        detail = reverse(routes["detail_route"], args=[pk])
        context["cards"].append({
            "item": item, "score": score, "reasons": _reasons(profile, item),
            "verify": _verification(profile, item, result), "flagged": pk in flagged,
            "detail_url": _query_url(detail, {"from": "recommendations", **state}),
        })
        if len(context["cards"]) == limit:
            break
    if context["cards"]:
        context["outcome"] = "ready"
    return context


@never_cache
@login_required
@require_safe
def for_you(request, preview=False):
    return render(request, "announcements/board/recommendations.html",
                  _recommendations(request, preview=preview))


@never_cache
@login_required
@require_safe
def summary(request):
    from .templatetags.wonderland_stats import summary_data
    # The dashboard endpoint always uses the signed-in student's real profile.
    return render(request, "announcements/board/recommendation_summary.html",
                  summary_data(_recommendations(request, preview=False)))
