from datetime import date
from decimal import Decimal
from unittest import TestCase

from src.information_extractor import extract_cgpa, extract_deadline


class FreeTextExtractionTests(TestCase):
    def test_prose(self):
        text = ("Python Internship\nPlease apply by 25 January 2027.\n"
                "Students with a CGPA of at least 7.5 can apply.")
        self.assertEqual(extract_deadline(text), date(2027, 1, 25))
        self.assertEqual(extract_cgpa(text), Decimal("7.50"))

    def test_valid_variants(self):
        self.assertEqual(extract_deadline("Candidates must apply by 29 FEBRUARY 2028!"),
                         date(2028, 2, 29))
        self.assertEqual(extract_cgpa("CGPA at least 10.00"), Decimal("10"))

    def test_deadline_abstention(self):
        for text in ["Apply by 31 February 2027", "Apply by 5 June",
                     "Apply by 03/04/2027", "Do not apply by 10 May 2027.",
                     "Apply by 1 May 2027 or 2 May 2027.",
                     "Apply by 1 May 2027\nApply by 3 May 2027",
                     "Deadline: 5 May 2027\nPlease apply by 6 May 2027.",
                     "Deadline: 5 May 2027\nLast Date: 6 May 2027\nApply by 5 May 2027"]:
            with self.subTest(text=text):
                self.assertIsNone(extract_deadline(text))

    def test_cgpa_abstention(self):
        for text in ["CGPA of at least 10.01", "CGPA at least -1",
                     "CGPA at least 7.555", "CGPA of at least 8 or 7",
                     "Students with a CGPA of at least 7.5 cannot apply.",
                     "CGPA at least 7.5\nCGPA at least 8",
                     "Minimum CGPA: 8\nCGPA of at least 7.5"]:
            with self.subTest(text=text):
                self.assertIsNone(extract_cgpa(text))

    def test_labels_preserved(self):
        text = "Application Deadline: 25 January 2027\nMin CGPA: 7.50"
        self.assertEqual(extract_deadline(text), date(2027, 1, 25))
        self.assertEqual(extract_cgpa(text), Decimal("7.5"))

    def test_matching_labels_and_prose(self):
        self.assertEqual(extract_deadline("Deadline: 5 May 2027\nApply by 5 May 2027"),
                         date(2027, 5, 5))
        self.assertEqual(extract_cgpa("Minimum CGPA: 8\nCGPA at least 8.0"), Decimal("8"))
