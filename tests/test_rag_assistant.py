from pprint import pprint

from src.rag_assistant import answer_question


announcements = [
    {
        "id": 1,
        "title": "Infosys Campus Recruitment Drive",
        "description": (
            "Infosys is hiring 2027 engineering graduates. "
            "The application deadline is 20 January 2027. "
            "The minimum CGPA required is 7.5. "
            "Eligible branches are CSE, IT and ECE."
        ),
        "status": "published",
        "source": "Synthetic test notice",
        "data_origin": "synthetic"
    },
    {
        "id": 2,
        "title": "Python Developer Internship",
        "description": (
            "A six-month Python development internship "
            "is available with a monthly stipend of Rs. 15000."
        ),
        "status": "published",
        "source": "Synthetic test notice",
        "data_origin": "synthetic"
    },
    {
        "id": 3,
        "title": "Unpublished Recruitment Notice",
        "description": (
            "The confidential draft deadline is "
            "10 February 2027."
        ),
        "status": "draft",
        "source": "Draft test notice",
        "data_origin": "synthetic"
    }
]


questions = [
    "What is the application deadline for Infosys?",
    "What is the minimum CGPA required for Infosys?",
    "What is the Python internship stipend?"
]


print("=" * 60)
print("CAMPUSMIND AI - RAG ASSISTANT TEST")
print("=" * 60)


for question in questions:

    print("\nQUESTION:", question)

    result = answer_question(
        question,
        announcements
    )

    print("ANSWER:", result["answer"])
    print("STATUS:", result["answer_status"])

    print("SOURCES:")
    pprint(result["sources"])

    assert all(
        source["announcement_id"] != 3
        for source in result["sources"]
    )

    print("-" * 60)


empty_result = answer_question(
    "What is the deadline?",
    []
)

assert empty_result["sources"] == []

print("Draft exclusion check passed.")
print("Empty knowledge base check passed.")

print("=" * 60)