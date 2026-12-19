from datetime import date
from decimal import Decimal
from pprint import pprint

from src.contradiction_detector import analyze_relationship


original = {
    "title": "TCS Campus Recruitment Drive",
    "description": (
        "TCS is hiring 2027 engineering graduates. "
        "The application deadline is 20 December 2026."
    ),
    "event_id": "TCS-2027-001",
    "company": "TCS",
    "job_role": "Software Developer",
    "graduation_batch": 2027,
    "minimum_cgpa": Decimal("7.5"),
    "eligible_branches": ["CSE", "IT"],
    "application_deadline": date(2026, 12, 20),
    "published_date": date(2026, 12, 10)
}


updated = {
    **original,
    "description": (
        "TCS is hiring 2027 engineering graduates. "
        "The application deadline is 28 December 2026."
    ),
    "application_deadline": date(2026, 12, 28),
    "published_date": date(2026, 12, 18)
}


cgpa_changed = {
    **original,
    "description": (
        "TCS is hiring 2027 engineering graduates. "
        "Minimum CGPA required is 8.0."
    ),
    "minimum_cgpa": Decimal("8.0")
}


different_event = {
    **original,
    "event_id": "TCS-2027-002"
}


print("=" * 60)
print("CAMPUSMIND AI - CONTRADICTION DETECTION TEST")
print("=" * 60)

test_cases = [
    ("Deadline changed", updated),
    ("CGPA changed", cgpa_changed),
    ("Identical announcement", original),
    ("Different event", different_event)
]


for test_name, announcement in test_cases:

    print("\nTEST:", test_name)

    result = analyze_relationship(
        original,
        announcement
    )

    pprint(result)

    print("-" * 60)