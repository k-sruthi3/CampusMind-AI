"""PDF validation and read-only field comparison for the Django admin."""
import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import PurePosixPath
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile


logger = logging.getLogger(__name__)
MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 100
MAX_CHARS = 200_000
EDITABLE_STATES = ("draft", "review")
COMPARE_FIELDS = (
    ("company", "Company"), ("job_role", "Job role"),
    ("graduation_batch", "Graduation batch"), ("eligible_branches", "Eligible branches"),
    ("minimum_cgpa", "Minimum CGPA"), ("application_deadline", "Application deadline"),
    ("location", "Location"), ("duration", "Duration"), ("stipend", "Stipend"),
)


@dataclass(frozen=True)
class Extraction:
    text: str
    pages: int


def original_name(name):
    leaf = PurePosixPath(str(name).replace("\\", "/")).name
    leaf = re.sub(r"[\x00-\x1f\x7f]", "", leaf).strip()
    if not leaf.lower().endswith(".pdf") or len(leaf) < 5:
        raise ValidationError("Select a file with a .pdf extension.")
    return leaf[:-4][:251] + leaf[-4:]


def read_pdf(handle):
    if getattr(handle, "size", 0) and handle.size > MAX_BYTES:
        raise ValidationError("Choose a PDF of 10 MB or less.")
    handle.seek(0)
    data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValidationError("Choose a PDF of 10 MB or less.")
    if not data or not data.startswith(b"%PDF-"):
        raise ValidationError("This file does not have a PDF header. Choose a valid PDF.")
    return data


def extract(data):
    """Retain only complete digital text. Blank pages require manual review."""
    try:
        from src.pdf_processor import extract_pdf_text
        report = extract_pdf_text(data)
    except ImportError as exc:
        raise ValidationError("PDF extraction is unavailable. Check src/pdf_processor.py and PyMuPDF.") from exc
    except (ValueError, RuntimeError, OSError) as exc:
        detail = str(exc).casefold()
        if "password" in detail or "encrypt" in detail:
            message = "Choose a PDF without password protection."
        elif "page" in detail and any(k in detail for k in ("limit", "100", "exceed", "too many")):
            message = "Choose a PDF with at most 100 pages."
        elif "character" in detail or "text length" in detail:
            message = "Choose a PDF containing at most 200,000 characters."
        else:
            message = "This PDF could not be read. Check that it is valid and unencrypted."
        raise ValidationError(message) from exc
    except Exception as exc:
        logger.exception("PDF extraction failed")
        raise ValidationError("PDF extraction failed. Check the development server log.") from exc

    if not isinstance(report, dict) or not isinstance(report.get("extracted_text"), str):
        raise ValidationError("The PDF processor returned an unexpected result. Check src/pdf_processor.py.")
    text = report["extracted_text"].replace("\x00", "").strip()
    count = report.get("page_count")
    if type(count) is not int or not 1 <= count <= MAX_PAGES:
        raise ValidationError("Choose a PDF with 1 to 100 pages.")
    if len(text) > MAX_CHARS:
        raise ValidationError("Choose a PDF containing at most 200,000 characters.")
    if not text or report.get("empty_pages") or report.get("needs_ocr_or_review"):
        raise ValidationError(
            "Some pages have no extractable text. Use OCR for scans or remove blank pages, "
            "then upload a text-based PDF. No partial text was accepted."
        )
    return Extraction(text=text, pages=count)


def upload_copy(data):
    # The digest prefix lets a repeated upload be detected even after a rename.
    # The random suffix separates independent records and avoids path collisions.
    prefix = hashlib.sha256(data).hexdigest()[:32] + "-"
    return prefix, ContentFile(data, name=prefix + uuid4().hex + ".pdf")


def _display(value):
    if value is None or value == "" or value == []:
        return ""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, (tuple, list, set)):
        return ", ".join(sorted(str(v).strip() for v in value))
    return str(value).strip()


def compare_fields(document):
    from src.information_extractor import extract_information

    proposed = extract_information(document.announcement.title, document.extracted_text)
    if not isinstance(proposed, dict):
        raise ValueError("Expected a dictionary from extract_information")
    rows = []
    for key, label in COMPARE_FIELDS:
        original = _display(getattr(document.announcement, key, None))
        candidate = _display(proposed.get(key))
        if not candidate:
            state = "No suggestion"
        elif not original:
            state = "New suggestion"
        elif original.casefold() == candidate.casefold():
            state = "Matches"
        else:
            state = "Check difference"
        rows.append(dict(label=label, original=original, candidate=candidate, state=state))
    return rows
