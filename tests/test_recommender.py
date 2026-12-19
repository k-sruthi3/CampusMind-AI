from datetime import date
from pprint import pprint

from src.recommender import recommend_opportunities


profile = {
    "branch": "IT",
    "cgpa": 8.22,
    "graduation_batch": 2027,
    "skills": ["Python", "Django", "SQL", "Machine Learning"],
    "interests": ["Artificial Intelligence", "Data Science"],
    "preferred_categories": ["Placement", "Internship"]
}


base_announcement = {
    "id": 1,
    "title": "Python Developer Internship",
    "description": (
        "Python and Django development internship "
        "for 2027 engineering graduates."
    ),
    "category": "Internship",
    "status": "published",
    "minimum_cgpa": 7.5,
    "eligible_branches": ["CSE", "IT"],
    "graduation_batch": 2027,
    "application_deadline": date(2027, 1, 15)
}


announcements = [
    base_announcement,

    {
        **base_announcement,
        "id": 2,
        "title": "AI Research Internship",
        "description": (
            "Internship in machine learning, "
            "data science and artificial intelligence."
        ),
        "minimum_cgpa": None,
        "eligible_branches": [],
        "application_deadline": None
    },

    {
        **base_announcement,
        "id": 3,
        "title": "High CGPA Placement Drive",
        "category": "Placement",
        "minimum_cgpa": 9.0
    },

    {
        **base_announcement,
        "id": 4,
        "title": "Expired Internship",
        "application_deadline": date(2025, 12, 1)
    },

    {
        **base_announcement,
        "id": 5,
        "title": "Unpublished Internship",
        "status": "draft"
    }
]


results = recommend_opportunities(
    profile,
    announcements,
    as_of=date(2026, 12, 18)
)


print("=" * 60)
print("CAMPUSMIND AI - RECOMMENDATION TEST")
print("=" * 60)

for result in results:

    pprint(result)

    print("-" * 60)


print("Total opportunities:", len(announcements))
print("Recommended:", len(results))
print("Excluded:", len(announcements) - len(results))

assert [item["announcement_id"] for item in results] == [1, 2]

print("All recommendation checks passed!")

print("=" * 60)