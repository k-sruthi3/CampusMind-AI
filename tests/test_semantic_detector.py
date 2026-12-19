from src.semantic_detector import (
    compare_with_existing,
    SIMILARITY_THRESHOLD
)


title = "TCS Campus Recruitment Drive"

description = (
    "TCS is hiring 2027 engineering graduates "
    "for software developer positions."
)


existing_announcements = [
    {
        "id": 1,
        "title": "TCS Campus Recruitment Drive",
        "description": description
    },
    {
        "id": 2,
        "title": "TCS Hiring 2027 Graduates",
        "description": (
            "TCS invites applications from the 2027 "
            "engineering batch for software development roles."
        )
    },
    {
        "id": 3,
        "title": "Semester Examination Schedule",
        "description": (
            "Students must download their hall tickets "
            "for upcoming semester examinations."
        )
    }
]


results = compare_with_existing(
    title,
    description,
    existing_announcements
)


duplicates = [
    result for result in results
    if result["similarity_score"] >= SIMILARITY_THRESHOLD
]


print("=" * 60)
print("CAMPUSMIND AI - SEMANTIC DETECTION TEST")
print("=" * 60)

for result in results:

    print("Announcement:", result["title"])

    print(
        "Similarity:",
        round(result["similarity_score"], 4)
    )

    status = (
        "Potential Duplicate"
        if result["similarity_score"] >= SIMILARITY_THRESHOLD
        else "Below Threshold"
    )

    print("Status:", status)
    print("-" * 60)

print("Total compared:", len(results))
print("Potential duplicates:", len(duplicates))
print("Threshold:", SIMILARITY_THRESHOLD)

print("=" * 60)