from datetime import date
from decimal import Decimal

import numpy as np

from .semantic_detector import generate_embeddings


OPPORTUNITY_CATEGORIES = {
    "Placement",
    "Internship",
    "Hackathon",
    "Scholarship",
    "Workshop"
}


def check_eligibility(profile, announcement):

    mismatches = []
    missing = []

    # CGPA eligibility
    minimum_cgpa = announcement.get("minimum_cgpa")
    student_cgpa = profile.get("cgpa")

    if minimum_cgpa is None or student_cgpa is None:
        missing.append("CGPA")

    elif Decimal(str(student_cgpa)) < Decimal(str(minimum_cgpa)):
        mismatches.append("CGPA requirement not met")

    # Branch eligibility
    branches = announcement.get("eligible_branches") or []
    student_branch = profile.get("branch")

    if not branches or not student_branch:
        missing.append("Branch")

    elif student_branch.casefold() not in [
        branch.casefold() for branch in branches
    ]:
        mismatches.append("Branch requirement not met")

    # Graduation batch eligibility
    required_batch = announcement.get("graduation_batch")
    student_batch = profile.get("graduation_batch")

    if required_batch is None or student_batch is None:
        missing.append("Graduation batch")

    elif int(required_batch) != int(student_batch):
        mismatches.append("Graduation batch requirement not met")

    if mismatches:
        return "Ineligible", mismatches

    if missing:
        return "Verification required", missing

    return "Meets extracted criteria", []


def build_profile_text(profile):

    skills = ", ".join(profile.get("skills") or [])
    interests = ", ".join(profile.get("interests") or [])
    categories = ", ".join(
        profile.get("preferred_categories") or []
    )

    return (
        f"Branch: {profile.get('branch', '')}. "
        f"Skills: {skills}. "
        f"Interests: {interests}. "
        f"Preferred opportunities: {categories}."
    )


def recommend_opportunities(
    profile,
    announcements,
    limit=10,
    as_of=None
):

    today = as_of or date.today()

    candidates = []
    texts = [build_profile_text(profile)]

    preferred_categories = (
        profile.get("preferred_categories") or []
    )

    for announcement in announcements:

        # Recommend only published opportunities
        if announcement.get("status") != "published":
            continue

        if announcement.get("category") not in OPPORTUNITY_CATEGORIES:
            continue

        deadline = announcement.get("application_deadline")

        # Exclude expired applications
        if deadline and deadline < today:
            continue

        eligibility, reasons = check_eligibility(
            profile,
            announcement
        )

        if eligibility == "Ineligible":
            continue

        candidates.append({
            "announcement": announcement,
            "eligibility": eligibility,
            "verification_fields": reasons
        })

        texts.append(
            f"{announcement['title']} "
            f"{announcement['description']}"
        )

    if not candidates:
        return []

    embeddings = generate_embeddings(texts)

    similarities = embeddings[1:] @ embeddings[0]

    recommendations = []

    for candidate, similarity in zip(candidates, similarities):

        announcement = candidate["announcement"]

        semantic_score = float(
            np.clip(similarity, 0, 1)
        )

        category_score = (
            1.0
            if announcement["category"] in preferred_categories
            else 0.0
        )

        final_score = (
            0.80 * semantic_score
            + 0.20 * category_score
        ) * 100

        recommendations.append({
            "announcement_id": announcement["id"],
            "title": announcement["title"],
            "category": announcement["category"],
            "recommendation_score": round(final_score, 2),
            "eligibility": candidate["eligibility"],
            "verification_fields": candidate["verification_fields"],
            "application_deadline": announcement.get(
                "application_deadline"
            ),
            "deadline_status": (
                "Not expired"
                if announcement.get("application_deadline")
                else "Deadline unknown"
            )
        })

    recommendations.sort(
        key=lambda item: (
            item["eligibility"] == "Meets extracted criteria",
            item["recommendation_score"]
        ),
        reverse=True
    )

    return recommendations[:max(0, limit)]


def get_student_recommendations(user, limit=10):

    from django.utils import timezone
    from accounts.models import StudentProfile
    from announcements.models import Announcement

    profile = StudentProfile.objects.filter(
        user=user
    ).values(
        "branch",
        "cgpa",
        "graduation_batch",
        "skills",
        "interests",
        "preferred_categories"
    ).first()

    if not profile:
        return []

    announcements = Announcement.objects.filter(
        status="published"
    ).values(
        "id",
        "title",
        "description",
        "category",
        "status",
        "minimum_cgpa",
        "eligible_branches",
        "graduation_batch",
        "application_deadline"
    )

    return recommend_opportunities(
        profile,
        announcements,
        limit=limit,
        as_of=timezone.localdate()
    )