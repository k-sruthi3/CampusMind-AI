import pymupdf

from pathlib import Path
from tempfile import TemporaryDirectory
from pprint import pprint

from src.pdf_processor import (
    extract_pdf_text,
    PDFProcessingError
)

from src.information_extractor import extract_information


sample_text = """
Campus Recruitment Announcement

Company: Infosys
Job Role: Systems Engineer
Graduation Batch: 2027
Eligible Branches: CSE, IT, ECE
Minimum CGPA: 7.5
Application Deadline: 20 January 2027
Location: Bangalore
"""


with TemporaryDirectory() as temp_dir:

    pdf_path = Path(temp_dir) / "sample_announcement.pdf"

    with pymupdf.open() as document:

        page = document.new_page()

        page.insert_text(
            (50, 50),
            sample_text,
            fontsize=12
        )

        # Add a blank page for testing
        document.new_page()

        document.save(str(pdf_path))

    result = extract_pdf_text(pdf_path)

    print("=" * 60)
    print("CAMPUSMIND AI - PDF PROCESSING TEST")
    print("=" * 60)

    print("Total pages:", result["page_count"])

    print("Extracted characters:",
          result["total_characters"])

    print("Empty pages:", result["empty_pages"])

    print("OCR or review required:",
          result["needs_ocr_or_review"])

    print("\nEXTRACTED TEXT:")
    print(result["extracted_text"])

    information = extract_information(
        "Campus Recruitment Announcement",
        result["extracted_text"]
    )

    print("\nSTRUCTURED INFORMATION:")
    pprint(information)

    assert result["page_count"] == 2
    assert result["empty_pages"] == [2]
    assert information["company"] == "Infosys"
    assert information["graduation_batch"] == 2027

    try:

        extract_pdf_text(b"invalid file")

    except PDFProcessingError:
        print("\nInvalid PDF correctly rejected.")

    else:
        raise AssertionError("Invalid PDF was accepted.")

    print("\nAll PDF processing checks passed!")

    print("=" * 60)