"""In-memory CampusMind examples. Uses the project's local models, no database."""
from decimal import Decimal
from unittest import TestCase

from src.rag_assistant import answer_question, detect_question_intent


NOTICE = {
    "id": 9001, "title": "Python Internship", "status": "published",
    "description": "Applications are invited for Python interns.",
    "data_origin": "synthetic", "company": "CampusMind Demo Lab",
    "minimum_cgpa": Decimal("7.50"), "eligible_branches": ["CSE", "IT"],
    "duration": "6 months", "stipend": "Rs. 15000 per month", "location": "Hyderabad",
}


class StructuredAnswerTests(TestCase):
    def test_facts_and_sources(self):
        cases = {
            "What is the minimum CGPA for the Python internship?": "Minimum CGPA: 7.50",
            "Which branches are eligible for the Python internship?": "Eligible branches: CSE, IT",
            "What is the duration of the Python internship?": "Duration: 6 months",
            "What is the monthly stipend for the Python internship?": "Stipend: Rs. 15000 per month",
            "Where is the Python internship located?": "Location: Hyderabad",
            "Which company is offering the Python internship?": "Company: CampusMind Demo Lab",
            "What is the stipend and duration of the Python internship?":
                "Stipend: Rs. 15000 per month\nDuration: 6 months",
        }
        for question, expected in cases.items():
            with self.subTest(question=question):
                result = answer_question(question, [NOTICE])
                self.assertEqual(result["answer_status"], "structured_match")
                self.assertEqual(result["answer"], expected)
                self.assertEqual([s["announcement_id"] for s in result["sources"]], [9001])

    def test_missing_deadline(self):
        result = answer_question("What is the application deadline for the Python internship?", [NOTICE])
        self.assertEqual(result["answer_status"], "needs_review")
        self.assertEqual(result["answer"], "Application deadline: Not listed")

    def test_ambiguous_or_excluded_notice(self):
        conflict = dict(NOTICE, id=9002, title="Conflicting Internship",
                        description="Duration: 6 months", duration="3 months")
        draft = dict(NOTICE, id=9003, title="Private Internship", status="draft")
        duplicate = dict(NOTICE, id=9004, duration="4 months")
        for title, other in [("Conflicting Internship", conflict), ("Private Internship", draft),
                             ("Python Internship", duplicate), ("internship", draft),
                             ("Advanced Python Internship", draft), ("Python Internship 2028", draft)]:
            with self.subTest(title=title):
                result = answer_question(f"What is the duration of the {title}?", [NOTICE, other])
                self.assertEqual(result["answer_status"], "needs_review")
                self.assertEqual(result["sources"], [])
                self.assertNotIn("6 months", result["answer"])

    def test_wording(self):
        self.assertEqual(detect_question_intent("Which branch is eligible?"), ["eligible_branches"])
        self.assertNotIn("location", detect_question_intent("Where can I apply?"))
